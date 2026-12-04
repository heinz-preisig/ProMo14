#!/usr/bin/env python3
"""aa_01 — clone model-charge-7 topology, swap to AA species.

The charge_07 triple architecture (dl_metal — dl_surface — dl_elyte
per interface, affinity-driven surfaces) is species-agnostic, so
the clone only re-points:

  - surface reactions: R_an_aa / R_ca_aa
  - electrode solids allocations: anode-solids-aa / cathode-solids-aa

The assignments-affinity artefact is reused unchanged — the wiring
(Apart/Afi/xi/i) is generic.  Values land in author_aa_01_values.py.
Idempotent.
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
ASG_AF = "https://w3id.org/promo/library/assignments-affinity"
SPECIES = "https://w3id.org/promo/species"
MODEL_SRC = "https://w3id.org/promo/model-charge-7"
MODEL = "https://w3id.org/promo/model-aa-01"
M = MODEL


def req(method, path, body=None):
    r = urllib.request.Request(
        BASE + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {"raw": "non-json"}


def fail(tag, st, out):
    print(f"FAIL {tag}: {st} {str(out)[:400]}", file=sys.stderr)
    sys.exit(1)


def main():
    # species IRIs
    st, sp = req("GET", f"/api/species/species?graph="
                        f"{urllib.parse.quote(SPECIES, safe='')}")
    if st != 200:
        fail("species GET", st, sp)
    R_AN = next((r["iri"] for r in sp["reactions"]
                 if r.get("label") == "R_an_aa"), None)
    R_CA = next((r["iri"] for r in sp["reactions"]
                 if r.get("label") == "R_ca_aa"), None)
    if not (R_AN and R_CA):
        fail("reactions", 0, "R_an_aa/R_ca_aa missing — run species first")

    # artefact
    st, cat = req("GET", "/api/catalogue")
    existing = {a["iri"] for a in cat.get("lines", [])}
    if MODEL not in existing:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": MODEL, "type": "Model",
            "label": "aa_01 — lumped AA alkaline cell (charge_07 clone)",
            "uses": [ONT], "uses_library": [LIB],
            "uses_assignment": [ASG_AF], "uses_species": [SPECIES]})
        if st not in (200, 201):
            fail("model artefact", st, out)
        print("created", MODEL)

    # clone the charge_07 document
    st, doc = req("GET", f"/api/modeller/model?graph="
                         f"{urllib.parse.quote(MODEL_SRC, safe='')}")
    if st != 200:
        fail("model GET", st, doc)
    doc = json.loads(json.dumps(doc).replace(MODEL_SRC, MODEL))

    ALLOC_AN = f"{SPECIES}/Allocation_anode_solids_aa"
    ALLOC_CA = f"{SPECIES}/Allocation_cathode_solids_aa"

    def nid(suffix):
        for n in doc["nodes"]:
            if n["iri"].endswith(suffix):
                return n
        return None

    m_an = nid("/Node_5")    # DL-metal −  (anode in discharge)
    m_ca = nid("/Node_6")    # DL-metal +
    s_an = nid("/Node_22")   # DL-surface −
    s_ca = nid("/Node_23")   # DL-surface +

    m_an["speciesAllocation"] = ALLOC_AN
    m_ca["speciesAllocation"] = ALLOC_CA
    s_an["reactions"] = [R_AN]
    s_ca["reactions"] = [R_CA]

    gmod = urllib.parse.quote(MODEL, safe="")
    st, out = req("PUT", f"/api/modeller/model?graph={gmod}", doc)
    if st != 200:
        fail("model PUT", st, out)
    print(f"model-aa-01 PUT ({len(doc.get('nodes', []))} nodes, "
          f"{len(doc.get('arcs', []))} arcs)")

    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st}")
    print("=== aa_01 model cloned ===")


if __name__ == "__main__":
    main()
