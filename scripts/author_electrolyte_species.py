#!/usr/bin/env python3
"""Register the AA-cell electrolyte species in the canonical species
scheme — ruled in dialogue 2026-12-23: ions are species.

Components (registry keys verified against PubChem/EPA 2026-12-23):
  water        CAS 7732-18-5   InChI=1S/H2O/h1H2
  KOH          CAS 1310-58-3   InChI=1S/K.H2O/h;1H2/q+1;/p-1
  OH-          CAS 14280-30-9  InChI=1S/H2O/h1H2/p-1
  Zn(OH)4--    CAS 16408-25-6  InChI=1S/4H2O.Zn/h4*1H2;/q;;;;+2/p-4
               (tetrahydroxozincate, EPA/Comptox DTXSID601336741)
  K2Zn(OH)4    no CAS found — InChI by analogy with the sodium salt
               (Na2Zn(OH)4: InChI=1S/2Na.4H2O.Zn/...; potassium
               substitution).  The battery literature writes all
               zincate concentrations in this salt convention.

The allocation is the aqueous electrolyte mixture in the SALT
convention (water + KOH + K2Zn(OH)4) — the correlations are written
in those concentrations, so the mixture key must derive from them.

Idempotent — PUT is whole-document replace with identical content.
Run with the backend live:

    python3 scripts/author_electrolyte_species.py
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
SPECIES = "https://w3id.org/promo/species"
ONT = "https://w3id.org/promo/ontology"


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
    gl = urllib.parse.quote(SPECIES, safe="")

    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, cat)
    if not any(x.get("iri") == SPECIES for x in cat.get("lines", [])):
        st, out = req("POST", "/api/catalogue/new", {
            "iri": SPECIES, "type": "Species",
            "label": "ProMo species scheme",
            "uses": [ONT],
        })
        if st != 200:
            fail("species artefact creation", st, out)
        print(f"species artefact created: {SPECIES}")
    else:
        print(f"species artefact exists: {SPECIES}")

    def comp(frag, label, cas="", inchi=""):
        return {"iri": f"{SPECIES}/Component_{frag}", "label": label,
                "casNumber": cas, "inChI": inchi}

    components = [
        comp("water", "water", "7732-18-5", "InChI=1S/H2O/h1H2"),
        comp("koh", "potassium hydroxide", "1310-58-3",
             "InChI=1S/K.H2O/h;1H2/q+1;/p-1"),
        comp("ohminus", "hydroxide ion", "14280-30-9",
             "InChI=1S/H2O/h1H2/p-1"),
        comp("zincate", "zincate ion Zn(OH)4--", "16408-25-6",
             "InChI=1S/4H2O.Zn/h4*1H2;/q;;;;+2/p-4"),
        comp("k2zincate", "dipotassium zincate K2Zn(OH)4", "",
             "InChI=1S/2K.4H2O.Zn/h;;4*1H2;/q2*+1;;;;;+2/p-4"),
    ]

    allocation = {
        "iri": f"{SPECIES}/Allocation_electrolyte",
        "label": "aqueous KOH-zincate electrolyte",
        "members": [c["iri"] for c in components
                    if c["iri"].endswith(("water", "koh", "k2zincate"))],
        "aggregationState": f"{ONT}#aggstate_aqueous",
    }

    # merge with any pre-existing content — PUT is whole-document
    st, current = req("GET", f"/api/species/species?graph={gl}")
    if st != 200:
        fail("species read", st, current)
    have_c = {c["iri"] for c in current.get("components", [])}
    have_a = {a["iri"] for a in current.get("allocations", [])}
    doc = {
        "components": (current.get("components") or []) +
                      [c for c in components if c["iri"] not in have_c],
        "allocations": [a for a in (current.get("allocations") or [])
                        if a["iri"] != allocation["iri"]] + [allocation],
        "reactions": current.get("reactions") or [],
    }
    st, out = req("PUT", f"/api/species/species?graph={gl}", doc)
    if st != 200:
        fail("species PUT", st, out)
    print(f"{len(doc['components'])} components, "
          f"{len(doc['allocations'])} allocation(s) in scheme")

    # derive the mixture key with the backend's own machinery
    sys.path.insert(0, ".")
    from backend.species.keys import mixture_key, component_identity_key
    keys = []
    for c in components:
        if c["iri"] in allocation["members"]:
            keys.append(component_identity_key(
                c["casNumber"], c["inChI"], c["iri"]))
    key = mixture_key(allocation["aggregationState"], keys)
    print(f"mixture key:\n  {key}")
    print("done — save with ./dev.sh save when satisfied")


if __name__ == "__main__":
    main()
