#!/usr/bin/env python3
"""Honest chemical potentials for charge_06 — the mixing-entropy piece.

The charge_06 blocking analysis (2026-12-02, numeric): with constant
mu the electrolyte internal field is a FREE degree of freedom — the
species redistribution that sustains it costs nothing, so the field
absorbs the entire interfacial EMF and the dead state is a true
attractor (verified: even correct pre-charging re-blocks in 5 s).

In reality, sustaining a bulk field requires Boltzmann concentration
gradients costing z*F*dUe — 145 kJ/mol for 1.5 V, a concentration
ratio of e^58, physically impossible with finite inventory.  The EMF
then has nowhere to hide: it must appear at the terminals.

THE MISSING PHYSICS, user-ruled honest path (2026-12-02): the entropy
of mixing in the energy surface.  For the ideal-mixture lump the
chemical potential is the partial molar free energy,

    mu_s = mu0_s + R*T*ln(x_s),     x_s = n_s / sum(n, S)

— the E_5 (mu := ParDiff(U, n)) definition made computable once the
mixing entropy is in U.  This also RESTORES DIFFUSION: the transport
driving force mu_el = mu + z*F*Ue now carries the chemical part, so
concentration gradients drive back-flux — the migration-diffusion
balance that real diffuse layers are made of.

New vocabulary, all additive:

    chi [N,S]  physical, dimensionless — mole fraction (per-node
               mixture composition; the modelled electrolyte is the
               two-ion mixture, no explicit solvent).  Label chi —
               x is the spatial coordinate (label collision)
    mu0 [N,S]  physical, J/mol — reference chemical potential, species
               datum (arbitrary uniform reference for now; becomes the
               species formation data when electrode phases enter)
    E_chi_mix  chi := n * inv(reduceSum(n, S))
    E_mu_ideal alternative on mu: mu := mu0 + (R*T)*ln(chi)

Fork rewiring (library/assignments-halfcell, dl_elyte +
lumped_electrolyte only): E_x_mix + E_mu_ideal inserted before
E_mu_el; mu leaves the instantiated list (now computed); mu0, T, R
enter it.  T is an isothermal datum (293 K) — the electrolyte carries
no thermal states; documented simplification, honest within scope.
R is instantiated directly, same precedent as const_F.

Values: mu0 = 0 uniformly (reference is arbitrary — only differences
drive anything in this model); the species feed leg is SEALED
(kDiffX node_16 = 0) — a battery is a sealed cell, the fill is
represented by the inventory ICs; an open feed would act as a species
bath shorting the concentration dynamics.

Idempotent — safe to re-run.
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
ASG_HC = "https://w3id.org/promo/library/assignments-halfcell"
MODEL = "https://w3id.org/promo/model-charge-6"
M = MODEL

SPA = "https://w3id.org/promo/species/Component_mufi5olv"   # cation z=+1
SPB = "https://w3id.org/promo/species/Component_mufi5qax"   # anion z=-1

V_MU = f"{LIB}#V_35"         # mu   [N,S] physical
V_R_GAS = f"{LIB}#V_84"      # R    [] physical
V_T = f"{ONT}#V_9"           # T    [N] physical (ontology floor)
ET_ELYTE = f"{ONT}#etype_dl_elyte"
ET_LELYTE = f"{ONT}#etype_lumped_electrolyte"

IDX_N = f"{ONT}#idx_node"
IDX_S = f"{ONT}#idx_species"
NS = [IDX_N, IDX_S]
AX_DET = f"{ONT}#axis_determination_physical"
AX_FUN = f"{ONT}#axis_function_physical"
AX_ROLE = f"{ONT}#axis_role_information"
AX_EXT = f"{ONT}#axis_extensity"
T_DET_VAR = f"{ONT}#term_determination_variable"
T_DET_CONST = f"{ONT}#term_determination_constant"
T_FUN_COEFF = f"{ONT}#term_function_coefficient"
T_EXT_INT = f"{ONT}#term_extensity_intensive"
T_ROLE_PAR = f"{ONT}#term_info_role_parameter"
EQ_GENERIC = f"{ONT}#eqclass_generic"

# units: (time, length, amount, mass, temperature, current, light, nil)
U_DIM = [0, 0, 0, 0, 0, 0, 0, 0]          # mole fraction
U_MU = [-2, 2, -1, 1, 0, 0, 0, 0]        # J/mol — same frame as mu


def req(method, path, body=None):
    r = urllib.request.Request(
        BASE + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def fail(tag, st, out):
    print(f"FAIL {tag}: {st} {str(out)[:400]}", file=sys.stderr)
    sys.exit(1)


def node(n):
    return f"{M}/Node_{n}"


def put(var, cells, label):
    g = urllib.parse.quote(MODEL, safe="")
    st, out = req("PUT", f"/api/instantiate/values?graph={g}",
                  {"variable": var, "values": cells})
    if st != 200:
        fail(label, st, out)
    print(f"{label}: {len(out.get('values', {}))} cell(s)")


def mint_or_find(live, label, network):
    """Reuse an existing var of the same network+label; else mint."""
    found = next((v for v in live.values()
                  if v.get("label") == label
                  and v.get("network") == network), None)
    if found:
        return found["internal_id"], found["iri"], True
    used = {v["internal_id"] for v in live.values()}
    nxt = max((int(i[2:]) for i in used
               if i.startswith("V_") and i[2:].isdigit()), default=0) + 1
    while f"V_{nxt}" in used:
        nxt += 1
    return f"V_{nxt}", f"{LIB}#V_{nxt}", False


def var_rec(iid, iri, label, doc, *, cls, units, index_structures,
            tokens=None, token_vector=None, equations=None,
            latex=None, network="physical"):
    return {
        "iri": iri, "label": label, "network": network,
        "domain_iri": f"{ONT}#domain_{network}", "type": None,
        "units": units, "index_structures": index_structures,
        "internal_id": iid,
        "aliases": ({"latex": latex, "global_ID": iri}
                    if latex else {"global_ID": iri}),
        "doc": doc, "port_variable": False, "frozen": False,
        "tokens": tokens or [], "token_vector": token_vector,
        "value": None, "equations": equations or {},
        "classifications": cls,
    }


def main():
    gl = urllib.parse.quote(LIB, safe="")

    st, ctx = req("GET", f"/api/equation/context?graph={gl}")
    if st != 200:
        fail("library context", st, ctx)
    live = {v["iri"]: v for v in ctx.get("variables", [])}

    # ================== 1. chi — mole fraction =========================
    iid, iri, exists = mint_or_find(live, "chi", "physical")
    chi_rec = var_rec(
        iid, iri, "chi",
        "Mole fraction — per-node mixture composition "
        "chi_s = n_s/sum(n, S); the ideal-mixture composition coordinate "
        "in the mixing-entropy chemical potential (user-ruled honest "
        "path, 2026-12-02).  The modelled electrolyte is the two-ion "
        "mixture — no explicit solvent.  Label chi: x is the spatial "
        "coordinate (label namespaces are flat per network).",
        cls={AX_DET: T_DET_VAR, AX_EXT: T_EXT_INT},
        units=U_DIM, index_structures=NS, latex="{\\chi}",
        equations={
            "E_chi_mix": {
                "iri": f"{LIB}#E_chi_mix", "internal_id": "E_chi_mix",
                "lhs": iri,
                "rhs": "( n * inv( reduceSum( n, S ) ) )",
                "equation_class": EQ_GENERIC, "network": "physical",
                "doc": "mole fraction = species amount over total "
                       "amount in the node",
            },
        })
    st, out = req(("PUT" if exists else "POST"),
                  (f"/api/equation/variables/{urllib.parse.quote(iri, safe='')}?graph={gl}"
                   if exists else f"/api/equation/variables?graph={gl}"),
                  chi_rec)
    if st not in (200, 201):
        fail("chi", st, out)
    print(f"{iid} chi: {'PUT' if exists else 'POST'} {st}")
    V_CHI = iri
    live[V_CHI] = chi_rec     # id is spent — next mint must see it

    # ================== 2. mu0 — reference chemical potential ==========
    iid, iri, exists = mint_or_find(live, "mu0", "physical")
    mu0_rec = var_rec(
        iid, iri, "mu0",
        "Reference chemical potential — species datum mu0_s in the "
        "ideal-mixture law mu = mu0 + R*T*ln(x).  Uniformly zero in "
        "charge_06 (reference arbitrary — only differences drive "
        "transport); becomes the species formation data when electrode "
        "phases enter the scheme (charge_07 direction).",
        cls={AX_DET: T_DET_CONST, AX_FUN: T_FUN_COEFF,
             AX_ROLE: T_ROLE_PAR},
        units=U_MU, index_structures=NS, latex="{\\mu}^{0}",
        tokens=[f"{ONT}#token_component_mass"],
        token_vector={f"{ONT}#token_energy": 1,
                      f"{ONT}#token_component_mass": -1})
    st, out = req(("PUT" if exists else "POST"),
                  (f"/api/equation/variables/{urllib.parse.quote(iri, safe='')}?graph={gl}"
                   if exists else f"/api/equation/variables?graph={gl}"),
                  mu0_rec)
    if st not in (200, 201):
        fail("mu0", st, out)
    print(f"{iid} mu0: {'PUT' if exists else 'POST'} {st}")
    V_MU0 = iri

    # ================== 3. ideal-mixture alternative on mu =============
    rec_mu = dict(live[V_MU])
    eqs = rec_mu.setdefault("equations", {})
    have = set(eqs) | {e.get("internal_id") for e in eqs.values()
                       if isinstance(e, dict)}
    if "E_mu_ideal" not in have:
        eqs["E_mu_ideal"] = {
            "iri": f"{LIB}#E_mu_ideal", "internal_id": "E_mu_ideal",
            "lhs": V_MU,
            "rhs": "( mu0 + ( ( R * T ) * ln( chi ) ) )",
            "equation_class": EQ_GENERIC, "network": "physical",
            "doc": "ideal-mixture chemical potential — the mixing-"
                   "entropy contribution to the energy surface made "
                   "computable: mu = mu0 + R*T*ln(x), the partial "
                   "molar free energy of the ideal-mixture lump "
                   "(user-ruled honest path, 2026-12-02).  Restores "
                   "diffusion: mu_el = mu + z*F*Ue now carries the "
                   "concentration driving force.",
        }
        st, out = req(
            "PUT", f"/api/equation/variables/"
            f"{urllib.parse.quote(V_MU, safe='')}?graph={gl}", rec_mu)
        if st != 200:
            fail("mu alt-eq", st, out)
        print("V_35 mu: +E_mu_ideal alternative")
    else:
        print("E_mu_ideal: exists")

    # ================== 4. fork rewiring ===============================
    ghc = urllib.parse.quote(ASG_HC, safe="")
    st, asgs = req("GET",
                   f"/api/behaviour/assignments?graph={ghc}")
    if st != 200:
        fail("fork assignments GET", st, asgs)

    for a in asgs:
        if a["entity_type"] not in (ET_ELYTE, ET_LELYTE):
            continue
        sel = {k: a[k] for k in
               ("entity_type", "sequence", "base_equation",
                "state_variables", "instantiated", "ports", "outputs")}
        seq = []
        for e in a["sequence"]:
            if e.rsplit("#", 1)[-1] == "E_mu_el":
                seq += [f"{LIB}#E_chi_mix", f"{LIB}#E_mu_ideal"]
            seq.append(e)
        sel["sequence"] = seq
        inst = [v for v in a["instantiated"] if v != V_MU]
        for extra in (V_MU0, V_T, V_R_GAS):
            if extra not in inst:
                inst.append(extra)
        sel["instantiated"] = inst
        st, out = req("PUT", f"/api/behaviour/assignment?graph={ghc}",
                      sel)
        if st != 200:
            fail(f"asg {a['entity_type'].rsplit('#', 1)[-1]}", st, out)
        print(f"asg {a['entity_type'].rsplit('#', 1)[-1]}: "
              f"closed={out.get('closed')} "
              f"problems={len(out.get('problems') or [])}")
        for p in (out.get("problems") or []):
            print(f"   problem: {str(p)[:400]}")

    # ================== 5. values ======================================
    # mu0 reference — uniform zero; differences are all that matter here
    put(V_MU0, {
        f"{node(n)}|{s}": 0.0
        for n in [11, 15, 13] for s in [SPA, SPB]},
        "mu0 (J/mol) — uniform reference")
    # isothermal datum on the species-carrying electrolyte nodes
    put(V_T, {node(11): 293.15, node(15): 293.15, node(13): 293.15},
        "T (K) — isothermal electrolyte datum")
    put(V_R_GAS, {"": 8.314}, "R (J/mol/K)")
    # seal the species feed — a battery is a sealed cell
    put(f"{LIB}#V_42", {
        f"{node(n)}|{s}": (0.0 if n == 16 else 3e-6)
        for n in [12, 14, 16] for s in [SPA, SPB]},
        "kDiffX — feed leg SEALED (node 16 = 0)")

    # ---- persist ----
    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st} dirty={out.get('dirty', '?')}")
    print("=== charge_06 honest mu authored ===")


if __name__ == "__main__":
    main()
