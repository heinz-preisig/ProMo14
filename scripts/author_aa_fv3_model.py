#!/usr/bin/env python3
"""aa-fv3 — finite-volume radial cathode chain, 3 shells.

Forks model-aa-01 and subdivides the cathode into three radial
shells (inner=separator side .. outer=can side), each a full
metal/surface/elyte triple with the charge_07 affinity wiring:

    shell1 (inner):  M1=Node_24, E1=Node_15 (keeps bulk leg), S1=Node_28
    shell2 (mid):    M2=Node_25, E2=Node_26,                  S2=Node_29
    shell3 (outer):  M3=Node_6  (keeps rail lead), E3=Node_27, S3=Node_23

Electronic chain (token-flow through conduction legs, near-ideal —
the matrix at 19.8 S/cm is milliohm-scale):
    rail..M3 — Node_30 — M2 — Node_31 — M1
Ionic chain (through diffusion legs):
    bulk..E1 — Node_32 — E2 — Node_33 — E3
Reference arcs pair each surface with its LOCAL metal+elyte.

The anode side is untouched (round-1 refinement is cathode-only —
the zinc side stays comparatively uniform until late discharge).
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
MODEL_SRC = "https://w3id.org/promo/model-aa-01"
MODEL = "https://w3id.org/promo/model-aa-fv3"
M = MODEL

ET_METAL = f"{ONT}#etype_dl_metal"
ET_ELYTE = f"{ONT}#etype_dl_elyte"
ET_SURF = f"{ONT}#etype_dl_surface"
ET_COND = f"{ONT}#etype_conduction_transport"
ET_DIFF = f"{ONT}#etype_diffusion_ionic"
ARC_TF = "https://w3id.org/promo#ArcType/token-flow"
ARC_REF = "https://w3id.org/promo#ArcType/reference"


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
    st, sp = req("GET", f"/api/species/species?graph="
                        f"{urllib.parse.quote(SPECIES, safe='')}")
    R_CA = next((r["iri"] for r in sp["reactions"]
                 if r.get("label") == "R_ca_aa"), None)
    if not R_CA:
        fail("reaction", 0, "R_ca_aa missing — run aa_01 species first")
    ALLOC_CA = f"{SPECIES}/Allocation_cathode_solids_aa"

    # artefact
    st, cat = req("GET", "/api/catalogue")
    existing = {a["iri"] for a in cat.get("lines", [])}
    if MODEL not in existing:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": MODEL, "type": "Model",
            "label": "aa-fv3 — finite-volume radial cathode chain (3 shells)",
            "uses": [ONT], "uses_library": [LIB],
            "uses_assignment": [ASG_AF], "uses_species": [SPECIES]})
        if st not in (200, 201):
            fail("model artefact", st, out)
        print("created", MODEL)

    # clone aa_01
    st, doc = req("GET", f"/api/modeller/model?graph="
                         f"{urllib.parse.quote(MODEL_SRC, safe='')}")
    if st != 200:
        fail("model GET", st, doc)
    doc = json.loads(json.dumps(doc).replace(MODEL_SRC, MODEL))

    def nid(suffix):
        for n in doc["nodes"]:
            if n["iri"].endswith(suffix):
                return n
        return None

    def add_node(num, etype, label, alloc=None, reactions=None):
        if nid(f"/Node_{num}"):
            return
        doc["nodes"].append({
            "iri": f"{M}/Node_{num}", "entityType": etype,
            "label": label, "speciesAllocation": alloc,
            "reactions": reactions or [], "fixes": [],
            "alignedComponent": None})

    # --- new shell nodes -------------------------------------------
    add_node(24, ET_METAL, "cath-metal shell1 (inner)", ALLOC_CA)
    add_node(25, ET_METAL, "cath-metal shell2 (mid)", ALLOC_CA)
    add_node(26, ET_ELYTE, "cath-elyte shell2 (mid)")
    add_node(27, ET_ELYTE, "cath-elyte shell3 (outer)")
    add_node(28, ET_SURF, "cath-surface shell1", None, [R_CA])
    add_node(29, ET_SURF, "cath-surface shell2", None, [R_CA])
    add_node(30, ET_COND, "matrix leg M3-M2")
    add_node(31, ET_COND, "matrix leg M2-M1")
    add_node(32, ET_DIFF, "pore-elyte leg E1-E2")
    add_node(33, ET_DIFF, "pore-elyte leg E2-E3")

    # relabel the inherited nodes to their shell roles
    nid("/Node_6")["label"] = "cath-metal shell3 (outer)"
    nid("/Node_15")["label"] = "cath-elyte shell1 (inner)"
    nid("/Node_23")["label"] = "cath-surface shell3"

    # --- arcs -------------------------------------------------------
    arcs_by_iri = {a["iri"]: a for a in doc["arcs"]}

    def add_arc(num, src, tgt, atype=ARC_TF):
        iri = f"{M}/Arc_{num}"
        if iri in arcs_by_iri:
            return
        is_tok = "token" in atype
        doc["arcs"].append({
            "iri": iri, "sourceIri": src, "targetIri": tgt,
            "arcType": atype,
            "referenceFrom": src if is_tok else None,
            "referenceTo": tgt if is_tok else None,
            "permeable": None})

    def N(num):
        return f"{M}/Node_{num}"

    # electronic chain: M3(6) — leg30 — M2(25) — leg31 — M1(24)
    add_arc(26, N(6), N(30))
    add_arc(27, N(30), N(25))
    add_arc(28, N(25), N(31))
    add_arc(29, N(31), N(24))
    # ionic chain: E1(15) — leg32 — E2(26) — leg33 — E3(27)
    add_arc(30, N(15), N(32))
    add_arc(31, N(32), N(26))
    add_arc(32, N(26), N(33))
    add_arc(33, N(33), N(27))
    # surface reference pairs
    add_arc(34, N(24), N(28), ARC_REF)   # M1 — S1
    add_arc(35, N(15), N(28), ARC_REF)   # E1 — S1
    add_arc(36, N(25), N(29), ARC_REF)   # M2 — S2
    add_arc(37, N(26), N(29), ARC_REF)   # E2 — S2

    # S3 = Node_23: Arc_24 already pairs M3(6) — correct.
    # Arc_25 currently pairs Node_15 (now E1 — wrong shell):
    # re-point it to E3 (Node_27).
    a25 = arcs_by_iri.get(f"{M}/Arc_25")
    if a25 and a25["sourceIri"].endswith("/Node_15"):
        a25["sourceIri"] = N(27)
        print("Arc_25 re-pointed to E3 (Node_27)")

    gmod = urllib.parse.quote(MODEL, safe="")
    st, out = req("PUT", f"/api/modeller/model?graph={gmod}", doc)
    if st != 200:
        fail("model PUT", st, out)
    print(f"model-aa-fv3 PUT ({len(doc.get('nodes', []))} nodes, "
          f"{len(doc.get('arcs', []))} arcs)")

    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st}")
    print("=== aa-fv3 model built ===")


if __name__ == "__main__":
    main()
