#!/usr/bin/env python3
"""Author the Kriegsmann & Cheh 1999 revised zincate-equilibrium
closure (JPS 84, 52-62, Eq 4) + its mixture-keyed coefficient
artefact, and re-key data-podlaha-tableIV to the same mixture subject.

Ruled in dialogue 2026-12-23: species-specific fitted coefficients
carry the species/mixture key — absence of the key means species-
INDEPENDENT (R-DATA-20 as amended), and a ZnO-in-KOH solubility
polynomial is anything but.  The subject is the aqueous electrolyte
mixture in the salt convention, key derived by the species scheme
(backend/species/keys.py) — never hand-synced.

The correlation is a single polynomial in c2 (no piecewise, no
regimes) — spelled in Horner form so no exponent numerals beyond
universe!two are needed:

    ceqzn_kz := a0 + c2*(a1 + c2*(a2 + c2*(a3 + c2*a4)))

Concentrations in mol/cm3 as printed, scaling baked into the fitted
coefficients (Table IV precedent — see the units caveat in
docs/aa-cell-data.md).

Eq (3), the old Zn(OH)2-solubility expression, is NOT curated — the
paper itself revises it away; it survives in the extraction notes.

Idempotent — existing labels are skipped.  Run with the backend live:

    python3 scripts/author_kriegsmann_ceqzn.py [--dry-run]
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
CLO = "https://w3id.org/promo/closure-ceqzn-kriegsmann"
SRC = "https://w3id.org/promo/source-kriegsmann-1999-zincate"
LOC = f"{SRC}#eq4"
DATA = "https://w3id.org/promo/data-ceqzn-kriegsmann"
T4 = "https://w3id.org/promo/data-podlaha-tableIV"

MIXTURE_KEY = ("https://w3id.org/promo/ontology#aggstate_aqueous"
               "|1310-58-3|7732-18-5"
               "|InChI=1S/2K.4H2O.Zn/h;;4*1H2;/q2*+1;;;;;+2/p-4")

quote = lambda s: urllib.parse.quote(s, safe="")

EQ_GENERIC = f"{ONT}#eqclass_generic"
AX_DET = f"{ONT}#axis_determination_physical"
AX_FUN = f"{ONT}#axis_function_physical"
AX_ROLE = f"{ONT}#axis_role_information"
T_DET_CONST = f"{ONT}#term_determination_constant"
T_DET_VAR = f"{ONT}#term_determination_variable"
T_FUN_COEFF = f"{ONT}#term_function_coefficient"
T_ROLE_PAR = f"{ONT}#term_info_role_parameter"
T_ROLE_IN = f"{ONT}#term_info_role_input"
T_ROLE_OUT = f"{ONT}#term_info_role_output"

U_CONC = [0, -3, 1, 0, 0, 0, 0, 0]        # mol/cm3 as fitted
U_INV_CONC = [0, 3, -1, 0, 0, 0, 0, 0]    # cm3/mol
U_INV_CONC2 = [0, 6, -2, 0, 0, 0, 0, 0]   # (cm3/mol)^2
U_INV_CONC3 = [0, 9, -3, 0, 0, 0, 0, 0]   # (cm3/mol)^3
U_DIMLESS = [0, 0, 0, 0, 0, 0, 0, 0]

CLS_COEFF = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_COEFF, AX_ROLE: T_ROLE_PAR}
CLS_INPUT = {AX_DET: T_DET_VAR, AX_ROLE: T_ROLE_IN}
CLS_OUTPUT = {AX_DET: T_DET_VAR, AX_ROLE: T_ROLE_OUT}

# Kriegsmann Eq (4), coefficients verified glyph-by-glyph 2026-12-04
# (docs/aa-cell-data.md).  Polynomial in c2 [mol/cm3], result mol/cm3.
COEFFS = [
    # (label, value, unit vector, note)
    ("a0_kz", -9.25e-5, U_CONC, "intercept"),
    ("a1_kz", 0.0974, U_DIMLESS, "linear coefficient"),
    ("a2_kz", -3.11, U_INV_CONC, "quadratic coefficient"),
    ("a3_kz", 951.0, U_INV_CONC2, "cubic coefficient"),
    ("a4_kz", -2.86e4, U_INV_CONC3, "quartic coefficient"),
]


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    gl_clo = quote(CLO)
    gl_data = quote(DATA)

    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, cat)
    if not any(x.get("iri") == CLO for x in cat.get("lines", [])):
        if args.dry_run:
            print(f"would create closure line {CLO}")
        else:
            st, out = req("POST", "/api/catalogue/new", {
                "iri": CLO, "type": "Closure",
                "label": "Kriegsmann revised zincate equilibrium form",
                "uses": [ONT],
                "uses_data_source": [SRC],
            })
            if st != 200:
                fail("closure creation", st, out)
            print(f"closure line created: {CLO}")
    else:
        print(f"closure line exists: {CLO}")

    st, ctx = req("GET", f"/api/equation/context?graph={gl_clo}")
    if st != 200:
        fail("closure context", st, ctx)
    labels = {v.get("label"): v for v in ctx.get("variables", [])}

    _minted = set()

    def mint():
        used = {v["internal_id"] for v in ctx.get("variables", [])} | _minted
        nxt = max((int(i[2:]) for i in used
                   if i.startswith("V_") and i[2:].isdigit()),
                  default=0) + 1
        while f"V_{nxt}" in used:
            nxt += 1
        _minted.add(f"V_{nxt}")
        return f"V_{nxt}"

    def eq(frag, lhs_frag, rhs, doc=""):
        return {
            "iri": f"{CLO}#{frag}", "internal_id": frag,
            "lhs": f"{CLO}#{lhs_frag}", "rhs": rhs,
            "equation_class": EQ_GENERIC, "network": "physical",
            "doc": doc,
        }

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

    def link_provenance(record_iri, graph, gl_graph):
        query = urllib.parse.urlencode({"graph": graph, "record": record_iri})
        st, current = req("GET", f"/api/provenance/links?{query}")
        if st != 200:
            fail(f"provenance read {record_iri}", st, current)
        locations = list(current.get("locations") or [])
        if LOC in locations:
            return
        locations.append(LOC)
        st, out = req("PUT", f"/api/provenance/links?graph={gl_graph}",
                      {"record": record_iri, "locations": locations})
        if st != 200:
            fail(f"provenance link {record_iri}", st, out)

    def post_var(rec):
        label = rec["label"]
        existing = labels.get(label)
        if existing is not None:
            print(f"{label}: exists — skipped")
            return
        if args.dry_run:
            print(f"would post {label}")
            return
        st, out = req("POST", f"/api/equation/variables?graph={gl_clo}", rec)
        if st not in (200, 201):
            fail(f"{label} POST", st, out)
        print(f"{rec['internal_id']} {label}: POST {st}")
        link_provenance(rec["iri"], CLO, gl_clo)
        for e in (rec.get("equations") or {}).values():
            if e.get("iri"):
                link_provenance(e["iri"], CLO, gl_clo)

    DOC_COEFF = ("Kriegsmann Eq (4) fitted coefficient — symbolic here; "
                 "value enters at instantiation from "
                 "data-ceqzn-kriegsmann (R-EQ-1).  mol/cm3 scaling "
                 "baked in as printed.  ")

    # --- 1. input: hydroxide concentration ---
    post_var(var_record(
        mint(), "c2_kz",
        "Hydroxide concentration C_OH- — closure INPUT, bound at "
        "behaviour-linking time.  mol/cm3 scaling is baked into the "
        "fitted coefficients.", cls=CLS_INPUT, units=U_CONC))

    # --- 2. coefficients a0..a4 — symbolic, data-fed ---
    for label, _value, units, note in COEFFS:
        post_var(var_record(
            mint(), label, DOC_COEFF + note.capitalize() + ".",
            cls=CLS_COEFF, units=units))

    # --- 3. output: the equilibrium concentration (Horner form) ---
    rhs = ("( a0_kz + ( c2_kz * ( a1_kz + ( c2_kz * ( a2_kz +"
           " ( c2_kz * ( a3_kz + ( c2_kz * a4_kz ) ) ) ) ) ) ) )")
    frag = mint()
    eqfrag = "E_ceqzn_kz"
    equations = {eqfrag: eq(eqfrag, frag, rhs,
                            "Kriegsmann & Cheh 1999 Eq (4) — revised "
                            "zincate equilibrium, curve fit of "
                            "Kordesch's ZnO solubility data.  Single "
                            "polynomial in c2, Horner form.  Replaces "
                            "the old Eq (3) which actually modelled "
                            "Zn(OH)2 solubility.  3-4x lower than the "
                            "old expression in the operating range.")}
    post_var(var_record(
        frag, "ceqzn_kz",
        "Zincate equilibrium concentration with solid ZnO — closure "
        "OUTPUT.  Sanity at c2 = 0.007 mol/cm3: 6.94e-4 mol/cm3 "
        "(vs 2.11e-3 from the retired Eq 3).",
        cls=CLS_OUTPUT, units=U_CONC, equations=equations))

    if args.dry_run:
        print("dry-run — stopping before the data artefacts")
        return

    # --- 4. mixture-keyed data artefact ---
    if not any(x.get("iri") == DATA for x in cat.get("lines", [])):
        st, out = req("POST", "/api/catalogue/new", {
            "iri": DATA, "type": "Data",
            "label": "Kriegsmann revised zincate-equilibrium coefficients",
            "uses": [ONT],
            "uses_closure": [CLO],
            "uses_data_source": [SRC],
        })
        if st != 200:
            fail("data artefact creation", st, out)
        print(f"data artefact created: {DATA}")
    else:
        print(f"data artefact exists: {DATA}")

    st, out = req("PUT", f"/api/data/subject?graph={gl_data}",
                  {"subjectKey": MIXTURE_KEY})
    if st != 200:
        fail("subjectKey stamp", st, out)
    print("subjectKey -> aqueous KOH-zincate electrolyte mixture")

    st, out = req("PUT", f"/api/data/coefficients-for?graph={gl_data}",
                  {"coefficientsFor": CLO})
    if st != 200:
        fail("coefficientsFor stamp", st, out)
    print(f"coefficientsFor -> {CLO}")

    # quantity records keyed to the closure variables they feed
    st, ctx = req("GET", f"/api/equation/context?graph={gl_clo}")
    if st != 200:
        fail("closure re-read", st, ctx)
    by_label = {v.get("label"): v for v in ctx.get("variables", [])}

    def link_data_provenance(record_iri):
        query = urllib.parse.urlencode({"graph": DATA, "record": record_iri})
        st, current = req("GET", f"/api/provenance/links?{query}")
        if st != 200:
            fail(f"data provenance read {record_iri}", st, current)
        locations = list(current.get("locations") or [])
        if LOC in locations:
            return
        locations.append(LOC)
        st, out = req("PUT", f"/api/provenance/links?graph={gl_data}",
                      {"record": record_iri, "locations": locations})
        if st != 200:
            fail(f"data provenance link {record_iri}", st, out)

    for label, value, units, note in COEFFS:
        rec_iri = f"{DATA}#{label}"
        target = by_label.get(label)
        feeds = [target["iri"]] if target else []
        st, out = req("PUT", f"/api/data/quantity?graph={gl_data}", {
            "iri": rec_iri,
            "label": label,
            "unitVector": units,
            "feedsVariable": feeds,
        })
        if st != 200:
            fail(f"quantity {label}", st, out)
        st, out = req("PUT", f"/api/data/quantity/values?graph={gl_data}",
                      {"iri": rec_iri, "values": {"": float(value)}})
        if st != 200:
            fail(f"values {label}", st, out)
        link_data_provenance(rec_iri)
    print(f"{len(COEFFS)} quantity records written with values + "
          "provenance")

    # --- 5. re-key data-podlaha-tableIV to the same mixture subject ---
    gl_t4 = quote(T4)
    st, out = req("PUT", f"/api/data/subject?graph={gl_t4}",
                  {"subjectKey": MIXTURE_KEY})
    if st != 200:
        fail("tableIV subjectKey re-stamp", st, out)
    print("data-podlaha-tableIV re-keyed to the same mixture subject")
    print("done — save with ./dev.sh save when satisfied")


if __name__ == "__main__":
    main()
