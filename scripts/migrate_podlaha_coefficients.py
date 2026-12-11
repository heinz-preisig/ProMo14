#!/usr/bin/env python3
"""Empirical-coefficient migration — the second promo:value eviction
class (R-EQ-1 amended 2026-12-05; data-artefact binding ruled
2026-12-11, R-DATA-20 amended + R-DATA-23).

Moves the 31 fitted coefficients of the Podlaha Table IV closure line
out of the var/expr layer's pre-bound ``promo:value`` channel into a
species-independent data artefact:

  1. creates ``data-podlaha-tableIV`` (type Data) — pins: ontology,
     usesClosure → the closure line (scope plumbing so feedsVariable
     validates), usesDataSource → source-podlaha-1994 (provenance);
  2. stamps ``promo:coefficientsFor`` → the closure line (R-DATA-23 —
     the semantic backlink; NO subjectKey: species-independence is the
     absence, R-DATA-20 amended);
  3. per coefficient: a ``promo:DataQuantity`` record carrying label,
     unitVector and scalar value verbatim, ``feedsVariable`` → the
     closure variable, provenance → source-podlaha-1994#tableIV;
  4. retires p4c_21: the transcription carried π as a closure-local
     coefficient "pending a seed-floor decision" (see
     transcribe_podlaha_tableIV.py) — the decision landed 2026-12-11
     as seeded ``const_pi``.  The kappa equations rewire to
     ``universe!pi`` and the coefficient variable is deleted.  π is
     exact mathematics — never data, no record;
  5. evicts ``promo:value`` from the remaining 30 coefficient
     variables — they stay symbolic parameters; values enter only at
     instantiation through the data layer (R-DATA-11).

Order is values-first: the data artefact is complete before any
eviction, so interruption never loses a number.  Idempotent — safe to
re-run (existing records are replaced with identical content).

Usage:  python3 scripts/migrate_podlaha_coefficients.py [--dry-run]
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
CLO = "https://w3id.org/promo/closure-podlaha-tableIV"
SRC = "https://w3id.org/promo/source-podlaha-1994"
LOC = f"{SRC}#tableIV"
DATA = "https://w3id.org/promo/data-podlaha-tableIV"

PI_LABEL = "p4c_21"   # π — exact mathematics, retires to universe!pi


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
    gl_data = quote(DATA)

    # --- read the closure context (live) ---
    st, ctx = req("GET", f"/api/equation/context?graph={gl_clo}")
    if st != 200:
        fail("closure context", st, ctx)
    coeffs = [v for v in ctx.get("variables", [])
              if v["iri"].startswith(CLO + "#")
              and v.get("label", "").startswith("p4c_")]
    if not coeffs:
        fail("inventory", 0, "no p4c_* coefficient variables found")
    valued = [v for v in coeffs if v.get("value") is not None]
    print(f"{len(coeffs)} coefficient variables, "
          f"{len(valued)} still carrying promo:value")

    pi = next((v for v in coeffs if v.get("label") == PI_LABEL), None)
    migrants = [v for v in coeffs if v.get("label") != PI_LABEL]
    plan = {
        "artefact": DATA,
        "records": len(migrants),
        "pi_retirement": pi is not None,
        "evictions": sum(1 for v in migrants if v.get("value") is not None),
    }
    print("plan:", json.dumps(plan))
    if args.dry_run:
        for v in sorted(migrants, key=lambda x: x["label"]):
            print(f"  {v['label']:8} value={v.get('value')} "
                  f"units={v.get('units')} -> {DATA}#{v['label']}")
        return

    # --- 1. the data artefact ---
    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, cat)
    if not any(x.get("iri") == DATA for x in cat.get("lines", [])):
        st, out = req("POST", "/api/catalogue/new", {
            "iri": DATA, "type": "Data",
            "label": "Podlaha Table IV fitted coefficients",
            "uses": [ONT],
            "uses_closure": [CLO],
            "uses_data_source": [SRC],
        })
        if st != 200:
            fail("data artefact creation", st, out)
        print(f"data artefact created: {DATA}")
    else:
        print(f"data artefact exists: {DATA}")

    # --- 2. the semantic backlink (R-DATA-23); no subjectKey —
    #        species-independence is the absence (R-DATA-20 amended) ---
    st, out = req("PUT", f"/api/data/coefficients-for?graph={gl_data}",
                  {"coefficientsFor": CLO})
    if st != 200:
        fail("coefficientsFor stamp", st, out)
    print(f"coefficientsFor -> {CLO}")

    # --- 3. quantity records: label + unitVector + feedsVariable,
    #        scalar value verbatim, provenance to Table IV ---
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

    for v in sorted(migrants, key=lambda x: x["label"]):
        label = v["label"]
        rec_iri = f"{DATA}#{label}"
        st, out = req("PUT", f"/api/data/quantity?graph={gl_data}", {
            "iri": rec_iri,
            "label": label,
            "unitVector": v.get("units"),
            "feedsVariable": [v["iri"]],
        })
        if st != 200:
            fail(f"quantity {label}", st, out)
        if v.get("value") is not None:
            st, out = req("PUT",
                          f"/api/data/quantity/values?graph={gl_data}",
                          {"iri": rec_iri,
                           "values": {"": float(v["value"])}})
            if st != 200:
                fail(f"values {label}", st, out)
        link_provenance(rec_iri)
    print(f"{len(migrants)} quantity records written with values + "
          "provenance")

    # --- 4. π retires to the seeded constant (the transcribe script's
    #        documented 'pending a seed-floor decision' case) ---
    if pi is not None:
        rewired = 0
        for v in ctx.get("variables", []):
            if not v["iri"].startswith(CLO + "#"):
                continue
            eqs = v.get("equations") or {}
            touched = False
            for e in eqs.values():
                rhs = e.get("rhs") or ""
                if "p4c_21" in rhs:
                    e["rhs"] = rhs.replace("p4c_21", "universe!pi")
                    touched = True
            if touched:
                st, out = req(
                    "PUT",
                    f"/api/equation/variables/{quote(v['iri'])}"
                    f"?graph={gl_clo}", v)
                if st != 200:
                    fail(f"pi rewire {v.get('label')}", st, out)
                rewired += 1
        print(f"p4c_21 -> universe!pi in {rewired} variable(s)")
        st, out = req("DELETE",
                      f"/api/equation/variables/{quote(pi['iri'])}"
                      f"?graph={gl_clo}")
        if st != 200:
            fail("p4c_21 deletion", st, out)
        print("p4c_21 (closure-local π) deleted — exact mathematics "
              "lives in the ontology now")

    # --- 5. evict promo:value from the coefficient variables ---
    st, ctx2 = req("GET", f"/api/equation/context?graph={gl_clo}")
    if st != 200:
        fail("closure re-read", st, ctx2)
    evicted = 0
    for v in ctx2.get("variables", []):
        if not v["iri"].startswith(CLO + "#"):
            continue
        if not v.get("label", "").startswith("p4c_"):
            continue
        if v.get("value") is None:
            continue
        v["value"] = None
        st, out = req(
            "PUT",
            f"/api/equation/variables/{quote(v['iri'])}?graph={gl_clo}",
            v)
        if st != 200:
            fail(f"evict {v.get('label')}", st, out)
        evicted += 1
    print(f"promo:value evicted from {evicted} coefficient variables — "
          "the closure line is fully symbolic")

    print("\nMigration complete — remember to save the store "
          "(POST /api/ontology/save or ./dev.sh save)")


if __name__ == "__main__":
    main()
