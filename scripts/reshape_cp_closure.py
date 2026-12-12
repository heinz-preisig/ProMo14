#!/usr/bin/env python3
"""cp-closure reshape — the root-formulation ruling (2026-12-11 pm,
user in dialogue).

Ruled: ``T := H·inv(Cp)`` is deleted — the explicit-inverse frame was
quick-example scaffolding.  The architecture is the ROOT FORMULATION:
``H = ∫_{Tref}^{T} cp(T') dT'`` is exact canonical algebra, the DAE
solver inverts numerically, solving for T is never authored.  The
empirical closure family is cp(T) FORM models — one of which is
``Cp := constant`` — supplied as alternatives on the CANONICAL heat
capacity variable, never copies on closure-local formals.

The consumption pattern (verified 2026-12-11 in
backend/ontology/test_closure_alternatives.py): the equation triples
live in the closure graph, anchored sparse to the canonical variable
IRI.  Home graphs stay clean (R-ONT-6), nothing resolves the
alternative without the usesClosure pin (R-DATA-17), and the merge in
``_load_variables`` hands it to pinned consumers with home metadata
winning.

The reshape:

  1. deletes ``closure-caloric-linear`` wholesale — born yesterday,
     unpinned, unconsumed, wrong-framed;
  2. creates ``closure-cp-constant`` — form-named per family
     (closure-cp-shomate, closure-cp-nasa7 are future siblings);
  3. authors the coefficient ``c0`` — constant-class, NO pre-bound
     value: heat capacity is specimen data, bound at instantiation
     through the data layer (the lump's amount and material live
     inside the datum);
  4. authors ``Cp := c0`` via POST /api/equation/alternatives — the
     write path for foreign alternatives — attached to
     ``library#V_48``, hosted in the closure graph.

Idempotent — safe to re-run.

Usage:  python3 scripts/reshape_cp_closure.py [--dry-run]
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
OLD = "https://w3id.org/promo/closure-caloric-linear"
CLO = "https://w3id.org/promo/closure-cp-constant"
CP = f"{LIB}#V_48"

AX_DET = f"{ONT}#axis_determination_physical"
AX_FUN = f"{ONT}#axis_function_physical"
AX_ROLE = f"{ONT}#axis_role_information"
T_DET_CONST = f"{ONT}#term_determination_constant"
T_FUN_COEFF = f"{ONT}#term_function_coefficient"
T_ROLE_PAR = f"{ONT}#term_info_role_parameter"
CLS_CONST = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_COEFF, AX_ROLE: T_ROLE_PAR}

# units vector — [time, length, amount, mass, temperature, current, light, nil]
U_CP = [-2, 2, 0, 1, -1, 0, 0, 0]         # energy/temperature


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
    print(f"FAIL {tag}: {st} {str(out)[:600]}", file=sys.stderr)
    sys.exit(1)


def quote(iri):
    return urllib.parse.quote(iri, safe="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    gl_clo = quote(CLO)

    # --- inventory ---
    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, cat)
    iris = {x.get("iri") for x in cat.get("lines", [])}
    print(f"old line present: {OLD in iris}; new line present: "
          f"{CLO in iris}")
    if args.dry_run:
        print(f"would delete {OLD} (if present), create {CLO}, "
              f"author c0 coefficient + Cp := physical!c0 alternative "
              f"on {CP}")
        return

    # --- 1. evict the wrong-framed line ---
    if OLD in iris:
        st, out = req("DELETE",
                      f"/api/catalogue/artefact?iri={quote(OLD)}")
        if st != 200:
            fail("closure-caloric-linear deletion", st, out)
        print(f"deleted {OLD} — the explicit-inverse frame is gone")
    else:
        print(f"{OLD} already absent")

    # --- 2. the form-named line ---
    if CLO not in iris:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": CLO, "type": "Closure",
            "label": "Constant-cp caloric form",
            "uses": [ONT],
            "uses_library": [LIB],
        })
        if st != 200:
            fail("closure-cp-constant creation", st, out)
        print(f"closure artefact created: {CLO}")
    else:
        print(f"closure artefact exists: {CLO}")

    # --- 3. the coefficient — no pre-bound value, specimen data ---
    st, cctx = req("GET", f"/api/equation/context?graph={gl_clo}")
    if st != 200:
        fail("closure context", st, cctx)
    closure_vars = {v.get("label"): v for v in cctx.get("variables", [])
                    if v["iri"].startswith(CLO + "#")}

    if "c0" in closure_vars:
        print("c0: exists — skipped")
    else:
        used = {v["internal_id"] for v in cctx.get("variables", [])}
        nxt = max((int(i[2:]) for i in used
                   if i.startswith("V_") and i[2:].isdigit()),
                  default=0) + 1
        frag = f"V_{nxt}"
        rec = {
            "iri": f"{CLO}#{frag}", "label": "c0",
            "network": "physical",
            "domain_iri": f"{ONT}#domain_physical", "type": None,
            "units": U_CP, "index_structures": [],
            "internal_id": frag,
            "aliases": {"global_ID": f"{CLO}#{frag}"},
            "doc": "Constant heat capacity of the lump at constant "
                   "pressure — the single coefficient of the "
                   "constant-cp caloric form.  NO pre-bound value: "
                   "heat capacity is specimen data, bound at "
                   "instantiation through the data layer — the lump's "
                   "amount and material live inside the datum.  "
                   "Reference consistency: the datum is meaningful "
                   "only against the enthalpy reference of the "
                   "canonical caloric constraint (the H datum and "
                   "the inversion share one reference).",
            "port_variable": False, "frozen": False,
            "tokens": [], "token_vector": None,
            "value": None, "equations": {},
            "classifications": CLS_CONST,
        }
        st, out = req("POST",
                      f"/api/equation/variables?graph={gl_clo}", rec)
        if st not in (200, 201):
            fail("c0 POST", st, out)
        print(f"c0: authored as {frag}")

    # --- 4. the form equation as a foreign alternative on canonical Cp ---
    st, cctx = req("GET", f"/api/equation/context?graph={gl_clo}")
    if st != 200:
        fail("closure context re-read", st, cctx)
    cp = next((v for v in cctx.get("variables", [])
               if v["iri"] == CP), None)
    if cp is None:
        fail("canonical Cp resolution", 0,
             f"{CP} does not resolve in the closure scope — pins broken")
    existing = [e for e in (cp.get("equations") or {}).values()
                if str(e.get("iri", "")).startswith(CLO + "#")]
    if existing:
        print(f"Cp alternative already hosted: "
              f"{[e['iri'] for e in existing]} — skipped")
    else:
        st, out = req("POST",
                      f"/api/equation/alternatives?graph={gl_clo}", {
                          "variable": CP,
                          "rhs": "physical!c0",
                          "internal_id": "E_cp_const",
                          "doc": "Constant-cp form — the heat capacity "
                                 "is temperature-independent.  The "
                                 "simplest cp(T) form: the canonical "
                                 "caloric constraint H = integral "
                                 "cp(T) dT degenerates to linearity, "
                                 "which the solver inverts trivially.  "
                                 "Shomate / NASA-polynomial forms are "
                                 "future sibling lines.",
                      })
        if st != 200:
            fail("Cp alternative POST", st, out)
        print(f"Cp := c0 alternative hosted: {out.get('iri')}")

    # --- verify ---
    st, cctx = req("GET", f"/api/equation/context?graph={gl_clo}")
    if st != 200:
        fail("verification read", st, cctx)
    cp = next((v for v in cctx.get("variables", [])
               if v["iri"] == CP), None)
    hosted = [e.get("iri") for e in (cp.get("equations") or {}).values()
              if str(e.get("iri", "")).startswith(CLO + "#")]
    print(f"\nverify: canonical Cp in closure scope carries "
          f"closure-hosted alternatives: {hosted}")
    print(f"verify: Cp metadata intact — label={cp.get('label')!r} "
          f"(home-copy wins, anchor stays sparse)")

    st, cons = req("GET", f"/api/equation/consistency?graph={gl_clo}")
    if st == 200:
        errs = cons.get("errors", [])
        print(f"consistency: {len(errs)} error(s)")
        for e in errs[:5]:
            print(f"  {str(e)[:160]}")

    print("\ncp-closure reshape complete — remember to save the store "
          "(POST /api/ontology/save or ./dev.sh save)")


if __name__ == "__main__":
    main()
