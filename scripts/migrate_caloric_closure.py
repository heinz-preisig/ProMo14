#!/usr/bin/env python3
"""Caloric-closure migration — E_T_cap leaves the ontology floor
(ruled 2026-12-11, user in dialogue).

``T := H·inv(Cp)`` is not the definition of temperature — it is the
exact inverse of the constant-Cp linear-caloric idealization, one
empirical form in a family (Shomate, NASA polynomials, cp(T) forms
are future members).  Empirical forms are closure content
(R-DATA-12): they never belong on the ontology floor, where the
pin architecture forbids upward references — floor variables cannot
carry alternatives whose operands live outside the floor.

The migration:

  1. creates ``closure-caloric-linear`` — form-named per family so
     future cp(T) forms get their own lines and coefficientsFor
     backlinks stay form-exact (R-DATA-23);
  2. authors the closure interface: ``H_cl`` input, ``Cp_cl``
     coefficient parameter (NO pre-bound value — Cp is specimen
     data, bound at instantiation; "the air amount lives inside the
     Cp datum"), ``T_cl`` output with
     ``T_cl := ( H_cl * inv( Cp_cl ) )``;
  3. evicts the E_T_cap alternative from ``ontology#V_9`` — the
     definitional ``E_1`` (ParDiff(U,S)) stays, the floor becomes
     self-contained again.  E_T_cap was orphan content: no model
     references it, no assignment sequence in the store carries it.

Idempotent — safe to re-run.

Usage:  python3 scripts/migrate_caloric_closure.py [--dry-run]
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
CLO = "https://w3id.org/promo/closure-caloric-linear"

EQ_GENERIC = f"{ONT}#eqclass_generic"
AX_DET = f"{ONT}#axis_determination_physical"
AX_FUN = f"{ONT}#axis_function_physical"
AX_ROLE = f"{ONT}#axis_role_information"
T_DET_CONST = f"{ONT}#term_determination_constant"
T_DET_VAR = f"{ONT}#term_determination_variable"
T_FUN_COEFF = f"{ONT}#term_function_coefficient"
T_ROLE_PAR = f"{ONT}#term_info_role_parameter"
T_ROLE_OUT = f"{ONT}#term_info_role_output"

CLS_CONST = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_COEFF, AX_ROLE: T_ROLE_PAR}
CLS_VAR = {AX_DET: T_DET_VAR, AX_ROLE: T_ROLE_OUT}

# units vectors — [time, length, amount, mass, temperature, current, light, nil]
U_T = [0, 0, 0, 0, 1, 0, 0, 0]            # temperature
U_H = [-2, 2, 0, 1, 0, 0, 0, 0]           # energy
U_CP = [-2, 2, 0, 1, -1, 0, 0, 0]         # energy/temperature

V_T_ONT = f"{ONT}#V_9"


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


def var_record(frag, label, doc, *, cls, units, equations=None):
    return {
        "iri": f"{CLO}#{frag}", "label": label, "network": "physical",
        "domain_iri": f"{ONT}#domain_physical", "type": None,
        "units": units, "index_structures": [],
        "internal_id": frag,
        "aliases": {"global_ID": f"{CLO}#{frag}"},
        "doc": doc,
        "port_variable": False, "frozen": False,
        "tokens": [], "token_vector": None,
        "value": None, "equations": equations or {},
        "classifications": cls,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    gl_ont = quote(ONT)
    gl_clo = quote(CLO)

    # --- inventory the floor violation ---
    st, ctx = req("GET", f"/api/equation/context?graph={gl_ont}")
    if st != 200:
        fail("ontology context", st, ctx)
    v9 = next((v for v in ctx.get("variables", [])
               if v["iri"] == V_T_ONT), None)
    if v9 is None:
        fail("inventory", 0, "ontology#V_9 not found")
    cap_keys = [k for k, e in (v9.get("equations") or {}).items()
                if str(e.get("iri", "")).endswith("#E_T_cap")]
    print(f"ontology#V_9 equations: "
          f"{sorted((v9.get('equations') or {}).keys())}")
    print(f"E_T_cap entries to evict: {cap_keys or 'none (already clean)'}")
    if args.dry_run:
        print(f"would create {CLO} with H_cl/Cp_cl/T_cl + "
              "T_cl := ( H_cl * inv( Cp_cl ) )")
        return

    # --- 1. the closure line ---
    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, cat)
    if not any(x.get("iri") == CLO for x in cat.get("lines", [])):
        st, out = req("POST", "/api/catalogue/new", {
            "iri": CLO, "type": "Closure",
            "label": "Linear caloric closure (constant heat capacity)",
            "uses": [ONT],
        })
        if st != 200:
            fail("closure artefact creation", st, out)
        print(f"closure artefact created: {CLO}")
    else:
        print(f"closure artefact exists: {CLO}")

    st, cctx = req("GET", f"/api/equation/context?graph={gl_clo}")
    if st != 200:
        fail("closure context", st, cctx)
    labels = {v.get("label"): v for v in cctx.get("variables", [])
              if v["iri"].startswith(CLO + "#")}

    def post_var(rec):
        if rec["label"] in labels:
            print(f"{rec['label']}: exists — skipped")
            return
        st, out = req("POST", f"/api/equation/variables?graph={gl_clo}",
                      rec)
        if st not in (200, 201):
            fail(f"{rec['label']} POST", st, out)
        print(f"{rec['label']}: authored")

    # --- 2. the closure interface ---
    def mint():
        used = {v["internal_id"] for v in cctx.get("variables", [])}
        nxt = max((int(i[2:]) for i in used
                   if i.startswith("V_") and i[2:].isdigit()),
                  default=0) + 1
        while f"V_{nxt}" in used:
            nxt += 1
        return f"V_{nxt}"

    frags = {}
    for label in ("H_cl", "Cp_cl", "T_cl"):
        existing = labels.get(label)
        frags[label] = (existing["internal_id"] if existing
                        else mint())
        if existing is None:
            cctx.setdefault("variables", []).append(
                {"internal_id": frags[label]})

    post_var(var_record(
        frags["H_cl"], "H_cl",
        "Enthalpy of the lump — closure INPUT, bound at behaviour-"
        "linking time (R-DATA-17).  The capacitance state of the "
        "thermal lump in the enthalpy frame: at constant pressure "
        "the heat input goes into H.",
        cls=CLS_VAR, units=U_H))
    post_var(var_record(
        frags["Cp_cl"], "Cp_cl",
        "Total heat capacity of the lump at constant pressure — the "
        "linear-caloric coefficient.  NO pre-bound value: Cp is "
        "specimen data, bound at instantiation through the data "
        "layer (the air amount lives inside the Cp datum).  "
        "Epistemically the inverse capacitance of the lump — the "
        "single fitted coefficient of the linear caloric form.",
        cls=CLS_CONST, units=U_CP))

    eq_rhs = "( H_cl * inv( Cp_cl ) )"
    eq_frag = "E_T_cl"
    equations = {eq_frag: {
        "iri": f"{CLO}#{eq_frag}", "internal_id": eq_frag,
        "lhs": f"{CLO}#{frags['T_cl']}", "rhs": eq_rhs,
        "equation_class": EQ_GENERIC, "network": "physical",
        "doc": "linear caloric inverse — T = H/Cp, the exact inverse "
               "of Cp = ParDiff(H, T) for a temperature-independent "
               "heat capacity.  The simplest member of the caloric "
               "closure family; cp(T) forms (Shomate, NASA "
               "polynomials) are alternative lines.",
    }}
    post_var(var_record(
        frags["T_cl"], "T_cl",
        "Temperature of the lump — closure OUTPUT.  Computed from "
        "the enthalpy state under the constant-Cp idealization; "
        "binds onto the model's thermal effort at linking time.",
        cls=CLS_VAR, units=U_T, equations=equations))

    # --- 3. evict E_T_cap from the floor ---
    if cap_keys:
        v9["equations"] = {k: e for k, e in
                           (v9.get("equations") or {}).items()
                           if k not in cap_keys}
        st, out = req(
            "PUT",
            f"/api/equation/variables/{quote(V_T_ONT)}?graph={gl_ont}",
            v9)
        if st != 200:
            fail("E_T_cap eviction", st, out)
        print(f"E_T_cap evicted from ontology#V_9 — the definitional "
              f"E_1 (ParDiff(U,S)) remains; the floor is self-contained")
    else:
        print("ontology#V_9 already clean")

    print("\nCaloric closure migration complete — remember to save "
          "the store (POST /api/ontology/save or ./dev.sh save)")


if __name__ == "__main__":
    main()
