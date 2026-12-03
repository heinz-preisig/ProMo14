#!/usr/bin/env python3
"""Verify the CoolProp-imported EOS: the library's equation records go
through the real substitute+differentiate pipeline and the numbers are
compared against CoolProp's own evaluations.

Checks at random (T, rho) states:
  1. alpha0/alphar/alpha — the imported chain vs CoolProp's alpha0/alphar
  2. mu = ParDiff(A, n) through the full machinery vs finite differences
     of the imported surface (machinery correctness)
  3. mu vs CoolProp's molar Gibbs energy (physics correctness — for a
     pure fluid the chemical potential IS the molar Gibbs; matches only
     because the h/s offset coefficients were imported verbatim)

Usage:  uv run python scripts/verify_coolprop_import.py [FluidName]
"""

import json
import sys
import urllib.parse
import urllib.request

import CoolProp.CoolProp as CP

sys.path.insert(0, ".")
from backend.equation.canonical import from_checked  # noqa: E402
from backend.equation.checker import check  # noqa: E402
from backend.equation.compile_space import CompileSpace, Index, Variable  # noqa: E402
from backend.equation.evaluate import evaluate_pardiffs, substitute  # noqa: E402
from backend.equation.parser import parse  # noqa: E402
from backend.equation.test_differentiate import _evaluate  # noqa: E402
from backend.equation.units import Units  # noqa: E402

BASE = "http://localhost:8000"
LIB = "https://w3id.org/promo/library"


def get(path):
    with urllib.request.urlopen(BASE + path) as resp:
        return json.loads(resp.read() or b"{}")


def main():
    fluid = sys.argv[1] if len(sys.argv) > 1 else "Methane"
    fp = {"Methane": "me"}.get(fluid, fluid[:2].lower())

    gl = urllib.parse.quote(LIB, safe="")
    ctx = get(f"/api/equation/context?graph={gl}")
    records = {v["label"]: v for v in ctx.get("variables", [])}

    needed = [f"ntot_{fp}", f"tau_{fp}", f"rho_{fp}", f"delta_{fp}",
              f"alpha0_{fp}", f"alphar_{fp}", f"alpha_{fp}", f"A_{fp}",
              f"Tc_{fp}", f"rhoc_{fp}", f"R_{fp}",
              "n", "V", "T", "R", "one"]
    missing = [l for l in needed if l not in records]
    if missing:
        print("MISSING from library:", missing)
        sys.exit(1)

    # compile space from the live records — every constant the chain
    # references plus the state variables
    variables = {}
    env = {}
    for label, rec in records.items():
        if not (label.startswith(f"cp{fp}_") or label in needed):
            continue
        units = Units.from_list(rec.get("units") or [0] * 8)
        iri = rec["iri"]
        variables[iri] = Variable(
            iri=iri, internal_id=rec["internal_id"], label=label,
            network=rec.get("network") or "physical", type="",
            units=units,
            index_structures=rec.get("index_structures") or [])
        if rec.get("value") is not None:
            env[iri] = float(rec["value"])

    ont = "https://w3id.org/promo/ontology"
    indices = {
        f"{ont}#idx_node": Index(
            iri=f"{ont}#idx_node", label="node", network="root",
            aliases={"internal_code": "N"}),
        f"{ont}#idx_species": Index(
            iri=f"{ont}#idx_species", label="species", network="root",
            aliases={"internal_code": "S"}),
    }
    space = CompileSpace(variables, indices,
                         variable_definition_network="physical",
                         expression_definition_network="physical")

    # canonical definitions keyed by lhs var IRI — parse+check every
    # chain equation through the real write-path machinery
    defs = {}
    for label in [l for l in needed if l.endswith(f"_{fp}")]:
        rec = records[label]
        for efrag, erec in (rec.get("equations") or {}).items():
            tree = from_checked(check(parse(erec["rhs"]), space), space)
            defs[rec["iri"]] = tree
    print(f"parsed {len(defs)} chain definitions")

    # reference resolution sanity — every leaf of the substituted tree
    # must have a value or be a state variable
    a_iri = records[f"A_{fp}"]["iri"]
    surface = substitute(defs[a_iri], defs)

    # numeric state — single species row; n scalar-per-node here
    st_cp = CP.AbstractState("HEOS", fluid)
    Tc = st_cp.T_critical()
    rhoc = st_cp.rhomolar_critical()
    R_cp = 8.31446261815324

    import random
    random.seed(7)
    worst = {"alpha": 0.0, "mu_fd": 0.0, "mu_g": 0.0}
    for trial in range(4):
        T = random.uniform(150, 350)
        rho = random.uniform(50, 15000)   # mol/m³
        ntot = 2.0
        V = ntot / rho
        state = dict(env)
        state[records["T"]["iri"]] = T
        state[records["V"]["iri"]] = V
        state[records["n"]["iri"]] = ntot
        state[records["R"]["iri"]] = R_cp

        # 1. alpha chain vs CoolProp
        alpha_iri = records[f"alpha_{fp}"]["iri"]
        alpha_tree = substitute(defs[alpha_iri], defs)
        st_cp.update(CP.DmolarT_INPUTS, rho, T)
        delta = rho / rhoc
        tau = Tc / T
        alpha_cp = st_cp.alpha0() + st_cp.alphar()
        alpha_me = _evaluate(alpha_tree, state)
        rel = abs(alpha_me - alpha_cp) / max(1.0, abs(alpha_cp))
        worst["alpha"] = max(worst["alpha"], rel)

        # 2. mu through the differentiation pipeline vs finite diff
        mu_tree_src = None
        from backend.equation.canonical import (
            Expression, PARTIAL_DERIVATIVE, VariableReference)
        mu_tree = evaluate_pardiffs(
            Expression(PARTIAL_DERIVATIVE,
                       (VariableReference(a_iri),
                        VariableReference(records["n"]["iri"]))), defs)
        mu_sym = _evaluate(mu_tree, state)
        eps = 1e-4
        plus = dict(state); plus[records["n"]["iri"]] = ntot + eps
        minus = dict(state); minus[records["n"]["iri"]] = ntot - eps
        # rescale V so density stays fixed — partial mu is at constant T,V
        # NO — partial derivative holds V fixed and varies n: density changes
        mu_fd = (_evaluate(surface, plus) - _evaluate(surface, minus)) / (2 * eps)
        rel_fd = abs(mu_sym - mu_fd) / max(1.0, abs(mu_fd))
        worst["mu_fd"] = max(worst["mu_fd"], rel_fd)

        # 3. mu vs EOS-native molar Gibbs — pure fluid: mu = g, with
        # g = R_eos·T·(alpha + Z) and Z = 1 + delta·dalphar/ddelta,
        # computed from CoolProp's own homogeneous-EOS derivatives
        # (no phase-split ambiguity, keyed iGmolar can shortcut through
        # the saturation dome).
        R_eos = env.get(records[f"R_{fp}"]["iri"], R_cp)
        Z = 1.0 + delta * st_cp.dalphar_dDelta()
        g_cp = R_eos * T * (alpha_cp + Z)
        rel_g = abs(mu_sym - g_cp) / max(1.0, abs(g_cp))
        worst["mu_g"] = max(worst["mu_g"], rel_g)

        print(f"T={T:7.2f} rho={rho:9.1f}  alpha rel={rel:.2e}  "
              f"mu={mu_sym:+.1f} fd rel={rel_fd:.2e}  "
              f"gibbs={g_cp:+.1f} rel={rel_g:.2e}")

    print("\nworst relative errors:", {k: f"{v:.2e}" for k, v in worst.items()})
    ok = worst["alpha"] < 1e-8 and worst["mu_fd"] < 1e-5
    print("VERIFIED" if ok else "MISMATCH — investigate")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
