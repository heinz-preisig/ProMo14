#!/usr/bin/env python3
"""Methane EOS migration — the third promo:value eviction class,
first species-keyed data artefact (ruled 2026-12-18 in dialogue).

Moves the CoolProp methane Helmholtz EOS out of the library into the
ruled artefact shape:

  1. creates ``closure-coolprop-methane`` — the empirical-model line —
     and moves the EOS island there: 78 cpme_* coefficient constants,
     the 3 reducing-state constants (Tc_me/rhoc_me/R_me — R_me is the
     gas constant the correlation was FITTED with, fluid data not the
     universal R) and the 8 chain variables with their equations;
  2. creates ``data-coolprop-methane`` — the first species-keyed data
     artefact: subjectKey ``<fluid-state-iri>|74-82-8`` (methane CAS;
     aggstate_fluid seeded 2026-12-18 with this consumer), pins
     usesClosure -> the closure (scope for feedsVariable validation)
     and usesDataSource -> source-coolprop, stamps coefficientsFor ->
     the closure (R-DATA-23);
  3. per valued constant (81): a DataQuantity record carrying label,
     unitVector, scalar value verbatim, feedsVariable -> the closure
     variable, provenance -> source-coolprop#methane_json;
  4. deletes the whole island from the library — the closure copy is
     symbolic-only (no promo:value anywhere); values enter at
     instantiation through the data layer (R-DATA-11).

Order is values-first: the data artefact is complete before any
library deletion, so interruption never loses a number.  Label-based
RHS resolution makes the move transparent as long as the island moves
as a unit.  Idempotent — safe to re-run.

Usage:  python3 scripts/migrate_methane_eos.py [--dry-run]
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
CLO = "https://w3id.org/promo/closure-coolprop-methane"
SRC = "https://w3id.org/promo/source-coolprop"
LOC = f"{SRC}#methane_json"
DATA = "https://w3id.org/promo/data-coolprop-methane"
FLUID = f"{ONT}#aggstate_fluid"
SUBJECT_KEY = f"{FLUID}|74-82-8"   # methane CAS 74-82-8

CHAIN = {"A_me", "alpha0_me", "alpha_me", "alphar_me", "delta_me",
         "ntot_me", "rho_me", "tau_me"}
REDUCING = {"Tc_me", "rhoc_me", "R_me"}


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
    print(f"FAIL {tag}: {st} {str(out)[:800]}", file=sys.stderr)
    sys.exit(1)


def quote(iri):
    return urllib.parse.quote(iri, safe="")


def is_methane(v):
    if not v["iri"].startswith(LIB + "#"):
        return False
    label = v.get("label", "")
    return (label.startswith("cpme_") or label in CHAIN
            or label in REDUCING)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    gl_lib = quote(LIB)
    gl_clo = quote(CLO)
    gl_data = quote(DATA)

    st, ctx = req("GET", f"/api/equation/context?graph={gl_lib}")
    if st != 200:
        fail("library context", st, ctx)
    island = [v for v in ctx.get("variables", []) if is_methane(v)]
    valued = [v for v in island if v.get("value") is not None]
    chain = [v for v in island if v.get("label") in CHAIN]
    print(f"island: {len(island)} variables "
          f"({len(valued)} valued, {len(chain)} chain)")
    if len(island) != 89 or len(valued) != 81:
        print("WARN: expected 89 island / 81 valued — inventory drift, "
              "proceeding with what was found", file=sys.stderr)
    if args.dry_run:
        for v in sorted(island, key=lambda x: x["label"])[:10]:
            print(f"  {v['label']:12} value={v.get('value')}")
        print("  ...")
        return

    # --- 1. closure artefact + symbolic copy of the island ---
    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, cat)
    lines = {x.get("iri") for x in cat.get("lines", [])}
    if CLO not in lines:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": CLO, "type": "closure",
            "label": "CoolProp methane Helmholtz EOS (Setzmann & "
                     "Wagner 1991) — form equations + symbolic "
                     "coefficient parameters",
            "uses": [ONT],
        })
        if st != 200:
            fail("closure creation", st, out)
        print(f"closure artefact created: {CLO}")
    else:
        print(f"closure artefact exists: {CLO}")

    # Two passes: equations reference sibling chain variables by
    # label, so every variable must exist before any equation lands.
    def build_rec(v, with_equations):
        frag = v["iri"].split("#", 1)[1]
        equations = {}
        if with_equations:
            for key, e in (v.get("equations") or {}).items():
                ef = e["iri"].split("#", 1)[1]
                lhs_f = e["lhs"].split("#", 1)[1]
                equations[key] = {
                    "iri": f"{CLO}#{ef}",
                    "internal_id": e.get("internal_id") or ef,
                    "lhs": f"{CLO}#{lhs_f}",
                    "rhs": e["rhs"],
                    "equation_class": e.get("equation_class"),
                    "network": e.get("network", "physical"),
                    "doc": e.get("doc", ""),
                }
        return {
            "iri": f"{CLO}#{frag}",
            "internal_id": v.get("internal_id") or frag,
            "label": v["label"],
            "doc": v.get("doc", ""),
            "network": v.get("network", "physical"),
            "units": v.get("units"),
            "index_structures": v.get("index_structures") or [],
            "classifications": v.get("classifications") or {},
            "equations": equations,
            # NO value — the closure is symbolic-only; values live in
            # the data artefact now.
        }

    copied = 0
    for v in sorted(island, key=lambda x: x["label"]):
        rec = build_rec(v, with_equations=False)
        st, out = req("POST", f"/api/equation/variables?graph={gl_clo}",
                      rec)
        if st in (200, 201):
            copied += 1
        elif st == 409 or "exists" in str(out).lower():
            pass
        else:
            fail(f"copy {v['label']}", st, out)
    print(f"{copied} variables copied into the closure (symbolic-only)")

    eqs_written = 0
    for v in sorted(island, key=lambda x: x["label"]):
        if not (v.get("equations") or {}):
            continue
        rec = build_rec(v, with_equations=True)
        frag = v["iri"].split("#", 1)[1]
        st, out = req(
            "PUT",
            f"/api/equation/variables/{quote(f'{CLO}#{frag}')}"
            f"?graph={gl_clo}", rec)
        if st == 200:
            eqs_written += len(rec["equations"])
        else:
            fail(f"equations {v['label']}", st, out)
    print(f"{eqs_written} equations written onto the closure chain")

    # --- 2. data artefact: species-keyed, coefficientsFor backlink ---
    if DATA not in lines:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": DATA, "type": "data",
            "label": "CoolProp methane EOS fitted coefficients "
                     "(Setzmann & Wagner 1991, transcribed from "
                     "CoolProp 8.1.0)",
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
                  {"subjectKey": SUBJECT_KEY})
    if st != 200:
        fail("subjectKey stamp", st, out)
    print(f"subjectKey -> {SUBJECT_KEY}")

    st, out = req("PUT", f"/api/data/coefficients-for?graph={gl_data}",
                  {"coefficientsFor": CLO})
    if st != 200:
        fail("coefficientsFor stamp", st, out)
    print(f"coefficientsFor -> {CLO}")

    # --- 3. quantity records: values + feedsVariable + provenance ---
    def link_provenance(record_iri):
        query = urllib.parse.urlencode({"graph": DATA, "record": record_iri})
        st, current = req("GET", f"/api/provenance/links?{query}")
        if st != 200:
            fail(f"provenance read {record_iri}", st, current)
        locations = list(current.get("locations") or [])
        if LOC in locations:
            return
        locations.append(LOC)
        st, out = req("PUT", f"/api/provenance/links?graph={gl_data}",
                      {"record": record_iri, "locations": locations})
        if st != 200:
            fail(f"provenance link {record_iri}", st, out)

    written = 0
    for v in sorted(valued, key=lambda x: x["label"]):
        label = v["label"]
        frag = v["iri"].split("#", 1)[1]
        rec_iri = f"{DATA}#{label}"
        st, out = req("PUT", f"/api/data/quantity?graph={gl_data}", {
            "iri": rec_iri,
            "label": label,
            "unitVector": v.get("units"),
            "feedsVariable": [f"{CLO}#{frag}"],
        })
        if st != 200:
            fail(f"quantity {label}", st, out)
        st, out = req("PUT",
                      f"/api/data/quantity/values?graph={gl_data}",
                      {"iri": rec_iri,
                       "values": {"": float(v["value"])}})
        if st != 200:
            fail(f"values {label}", st, out)
        link_provenance(rec_iri)
        written += 1
    print(f"{written} quantity records written with values + provenance")

    # --- 4. delete the island from the library — fixpoint loop:
    #        chain equations reference the constants (and each other)
    #        by incidence, so dependents must go before their operands;
    #        iterating to a fixpoint avoids encoding the dependency
    #        order by hand ---
    remaining = sorted(island, key=lambda x: x["label"])
    deleted = 0
    while remaining:
        progress = False
        for v in list(remaining):
            st, out = req("DELETE",
                          f"/api/equation/variables/{quote(v['iri'])}"
                          f"?graph={gl_lib}")
            if st in (200, 404):
                remaining.remove(v)
                deleted += 1 if st == 200 else 0
                progress = True
            elif st == 409:
                continue   # still referenced — a later pass gets it
            else:
                fail(f"delete {v.get('label')}", st, out)
        if not progress:
            fail("delete fixpoint", 409,
                 "circular or external references block deletion of: "
                 + ", ".join(v["label"] for v in remaining))
    print(f"{deleted} variables deleted from the library — the island "
          "lives in closure-coolprop-methane now")

    print("\nMigration complete — remember to save the store "
          "(POST /api/ontology/save or ./dev.sh save)")


if __name__ == "__main__":
    main()
