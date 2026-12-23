#!/usr/bin/env python3
"""Author the Zhang & Cheh 1999 Part VIII modified OCP closure line —
the suite's first piecewise-construct consumer (R-EQ-18/19).

Form analysis (ruled in dialogue 2026-12-22): both branches of Eq (8)
share ONE functional form — only the coefficients are regime-indexed.
So the piecewise selection is spelled per coefficient, not around
duplicated forms:

    kX_zo := piecewise( ( fp_zo - f_zo ), kXhi_zo, kXlo_zo )   X in 1..4
    Eocp_zo := E0_zo + (2RT/F) * ln((1 - k1*f)/(k2 + k3*f^k4))

Sign semantics: piecewise(cond, below, above) selects ``below`` when
cond < 0, ``above`` otherwise.  cond = fp - f is positive below the
branch point (selecting the lo set in the above slot) and zero exactly
at f = fp — selecting ``above``, so Zhang's "f <= 0.5 uses the first
set" boundary convention round-trips exactly.

Coefficient values live in data-ocp-zhang (R-DATA-20 subject-free
coefficient set, coefficientsFor the closure) — the closure variables
stay symbolic; values enter only at instantiation (R-EQ-1).

The electron-count factor 2 in 2RT/F is universe!two — exact
mathematics, ruled 2026-12-22, never a fitted coefficient.

Idempotent — existing labels are skipped.  Run with the backend live:

    python3 scripts/author_zhang_ocp.py [--dry-run]
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
CLO = "https://w3id.org/promo/closure-ocp-zhang"
SRC = "https://w3id.org/promo/source-zhang-1999-part8"
LOC = f"{SRC}#eq8"
DATA = "https://w3id.org/promo/data-ocp-zhang"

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

U_VOLT = [-3, 2, 0, 1, 0, -1, 0, 0]     # kg·m²·s⁻³·A⁻¹
U_DIMLESS = [0, 0, 0, 0, 0, 0, 0, 0]

CLS_COEFF = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_COEFF, AX_ROLE: T_ROLE_PAR}
CLS_INPUT = {AX_DET: T_DET_VAR, AX_ROLE: T_ROLE_IN}
CLS_OUTPUT = {AX_DET: T_DET_VAR, AX_ROLE: T_ROLE_OUT}
CLS_CHAIN = {AX_DET: T_DET_VAR}

# The fitted coefficient values — Zhang & Cheh Part VIII Eq (8),
# verified glyph-by-glyph 2026-12-04 (docs/aa-cell-data.md).  k4 is an
# EXPONENT on f inside the denominator.  SI-coherent as printed:
# volts + dimensionless.
BRANCH_LO = {"k1": 1.2735, "k2": 0.0173, "k3": 0.7119, "k4": 1.3221}
BRANCH_HI = {"k1": 1.0340, "k2": 0.6540, "k3": 1.7463e3, "k4": 22.679}
E0_VALUE = 1.34       # volts
FP_VALUE = 0.5        # branch point in extent of discharge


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

    # --- the closure line ---
    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, cat)
    if not any(x.get("iri") == CLO for x in cat.get("lines", [])):
        if args.dry_run:
            print(f"would create closure line {CLO}")
        else:
            st, out = req("POST", "/api/catalogue/new", {
                "iri": CLO, "type": "Closure",
                "label": "Zhang modified OCP form",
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

    def link_provenance(record_iri):
        query = urllib.parse.urlencode({"graph": CLO, "record": record_iri})
        st, current = req("GET", f"/api/provenance/links?{query}")
        if st != 200:
            fail(f"provenance read {record_iri}", st, current)
        locations = list(current.get("locations") or [])
        if LOC in locations:
            return
        locations.append(LOC)
        st, out = req("PUT", f"/api/provenance/links?graph={gl_clo}",
                      {"record": record_iri, "locations": locations})
        if st != 200:
            fail(f"provenance link {record_iri}", st, out)

    def post_var(rec):
        label = rec["label"]
        existing = labels.get(label)
        if existing is not None:
            print(f"{label}: exists — skipped")
            return existing["iri"], []
        if args.dry_run:
            print(f"would post {label}")
            return rec["iri"], []
        st, out = req("POST", f"/api/equation/variables?graph={gl_clo}", rec)
        if st not in (200, 201):
            fail(f"{label} POST", st, out)
        print(f"{rec['internal_id']} {label}: POST {st}")
        equation_iris = [
            e.get("iri") for e in (rec.get("equations") or {}).values()
            if e.get("iri")
        ]
        link_provenance(rec["iri"])
        for e in equation_iris:
            link_provenance(e)
        return rec["iri"], equation_iris

    DOC_COEFF = ("Zhang & Cheh Part VIII Eq (8) fitted coefficient — "
                 "symbolic here; value enters at instantiation from "
                 "data-ocp-zhang (R-EQ-1).  ")

    # --- 1. input: extent of discharge ---
    post_var(var_record(
        mint(), "f_zo",
        "Extent of discharge (DOD) — closure INPUT, bound at "
        "behaviour-linking time.  Dimensionless fraction of rated "
        "capacity.", cls=CLS_INPUT, units=U_DIMLESS))

    # --- 2. coefficients: E0, fp, k{1..4}{lo,hi} — symbolic, data-fed ---
    post_var(var_record(
        mint(), "E0_zo",
        DOC_COEFF + "Reference potential offset 1.34 V — the additive "
        "constant of the correlation.", cls=CLS_COEFF, units=U_VOLT))
    post_var(var_record(
        mint(), "fp_zo",
        DOC_COEFF + "Branch point in extent of discharge (fitted value "
        "0.5) — part of the correlation's form, data-fed like every "
        "coefficient.", cls=CLS_COEFF, units=U_DIMLESS))
    for x in (1, 2, 3, 4):
        for branch, vals in (("lo", BRANCH_LO), ("hi", BRANCH_HI)):
            post_var(var_record(
                mint(), f"k{x}{branch}_zo",
                DOC_COEFF + f"k{x} of the {'f <= fp' if branch == 'lo' else 'f > fp'} "
                f"branch (fitted value {vals[f'k{x}']}).  "
                + ("Exponent on f inside the denominator." if x == 4 else
                   "Denominator additive constant." if x == 2 else
                   "Denominator amplitude." if x == 3 else
                   "Numerator slope on f."),
                cls=CLS_COEFF, units=U_DIMLESS))

    # --- 3. chain: per-coefficient regime selection (R-EQ-18) ---
    for x in (1, 2, 3, 4):
        frag = mint()
        eqfrag = f"E_k{x}sel_zo"
        rhs = (f"piecewise( ( fp_zo - f_zo ), k{x}hi_zo, k{x}lo_zo )")
        equations = {eqfrag: eq(eqfrag, frag, rhs,
                                "Regime-indexed coefficient selection — "
                                "sign-keyed piecewise, lo set at and "
                                "below the branch point.")}
        post_var(var_record(
            frag, f"k{x}_zo",
            f"Effective k{x} — piecewise selection between the lo/hi "
            "fitted sets at the fp branch point.  The correlation's "
            "functional form is uniform across regimes; only the "
            "coefficients are regime-indexed.",
            cls=CLS_CHAIN, units=U_DIMLESS, equations=equations))

    # --- 4. output: the modified OCP ---
    rhs_ocp = ("( E0_zo + ( ( ( ( universe!two * R ) * T )"
               " * inv( const_F ) )"
               " * ln( ( ( universe!one - ( k1_zo * f_zo ) )"
               " * inv( ( k2_zo + ( k3_zo * ( f_zo ^ k4_zo ) ) ) ) ) ) ) )")
    frag = mint()
    eqfrag = "E_ocp_zo"
    equations = {eqfrag: eq(eqfrag, frag, rhs_ocp,
                            "Zhang & Cheh Part VIII Eq (8) — modified "
                            "OCP correlation replacing the purely "
                            "theoretical Tye equation (overpredicts at "
                            "high DOD).  Correlated from experimental "
                            "data (their ref 27).")}
    post_var(var_record(
        frag, "Eocp_zo",
        "Modified open-circuit potential — closure OUTPUT.  Small "
        "branch discontinuity at the branch point is literature-"
        "faithful (1.349 vs 1.311 V at f = 0.5, 298 K).",
        cls=CLS_OUTPUT, units=U_VOLT, equations=equations))

    if args.dry_run:
        print("dry-run — stopping before the data artefact")
        return

    # --- 5. data artefact: the fitted coefficient set ---
    if not any(x.get("iri") == DATA for x in cat.get("lines", [])):
        st, out = req("POST", "/api/catalogue/new", {
            "iri": DATA, "type": "Data",
            "label": "Zhang OCP fitted coefficients",
            "uses": [ONT],
            "uses_closure": [CLO],
            "uses_data_source": [SRC],
        })
        if st != 200:
            fail("data artefact creation", st, out)
        print(f"data artefact created: {DATA}")
    else:
        print(f"data artefact exists: {DATA}")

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

    records = [("E0_zo", E0_VALUE, U_VOLT, "reference potential offset"),
               ("fp_zo", FP_VALUE, U_DIMLESS, "branch point")]
    for x in (1, 2, 3, 4):
        records.append((f"k{x}lo_zo", BRANCH_LO[f"k{x}"], U_DIMLESS,
                        f"k{x}, f <= fp branch"))
        records.append((f"k{x}hi_zo", BRANCH_HI[f"k{x}"], U_DIMLESS,
                        f"k{x}, f > fp branch"))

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

    for label, value, units, note in records:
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
    print(f"{len(records)} quantity records written with values + "
          "provenance")
    print("done — save with ./dev.sh save when satisfied")


if __name__ == "__main__":
    main()
