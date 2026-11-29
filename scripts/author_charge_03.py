#!/usr/bin/env python3
"""Author charge_03 — a full-cell battery (two DL electrode pairs).

Topology, existing entity types only (mirrors charge_02 per side):

    minus(env) — lead — anode(conductor) — lead — DL-metal
                                                    ║ access
    feed(env) — feed diff — electrolyte — ionic diff ═ DL-elyte
                            (centre)     — ionic diff ═ DL-elyte
                                                    ║ access
    plus(env) — lead — cathode(conductor) — lead — DL-metal

Each DL pair is knit by ONE reference arc (metal→elyte): reference
reads are direction-blind for non-carried vars, so the single arc
hosts both binds (phi metal→elyte, i elyte→metal) — the §57
dl_pair precedent.  The species feed env is the electrolyte-fill
operation (user-ruled 2026-11-27: species always enter via env —
a controlled flow that opens at t=0 to fill the container).

Also repairs charge_02: drops Arc_10 — a spurious reference arc
(DL-metal → env) that claims the ``i`` port with no supplier —
restoring the documented one-access-arc design.

Idempotent: artefact creation skips if the graph exists; PUT is a
whole-document replace.
"""

import json
import urllib.request
import urllib.error

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
ASSIGN = "https://w3id.org/promo/library/assignments"
SPECIES = "https://w3id.org/promo/species"
MODEL = "https://w3id.org/promo/model-charge-3"
C2 = "https://w3id.org/promo/model-charge-2"
ALLOC_FEED = "https://w3id.org/promo/species/Allocation_mufi5tl5"

TF = "https://w3id.org/promo#ArcType/token-flow"
REF = "https://w3id.org/promo#ArcType/reference"


def _req(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path} -> {e.code}: {e.read().decode()}")


def _et(name):
    return f"{ONT}#etype_{name}"


def node(iri, etype, label, alloc=None):
    return {
        "iri": f"{MODEL}/{iri}", "entityType": _et(etype),
        "label": label, "speciesAllocation": alloc,
        "reactions": [], "fixes": [], "alignedComponent": None,
    }


def arc(iri, src, tgt, atype):
    a = {
        "iri": f"{MODEL}/{iri}",
        "sourceIri": f"{MODEL}/{src}", "targetIri": f"{MODEL}/{tgt}",
        "arcType": atype, "permeable": None,
    }
    if atype == TF:                      # §15: reference dir = draw dir
        a["referenceFrom"] = a["sourceIri"]
        a["referenceTo"] = a["targetIri"]
    return a


# --- charge_03 document -----------------------------------------------------

NODES = [
    # electron path — anode leg (top row)
    ("Node_1",  "environment",          "minus",        None, (-580, -60)),
    ("Node_2",  "conduction_transport", "lead1",        None, (-470, -60)),
    ("Node_3",  "lumped_conductor",     "anode",        None, (-360, -60)),
    ("Node_4",  "conduction_transport", "lead2",        None, (-250, -60)),
    ("Node_5",  "dl_metal",             "DL-metal −",   None, (-140, -60)),
    # cathode leg (top row continues)
    ("Node_6",  "dl_metal",             "DL-metal +",   None, ( 140, -60)),
    ("Node_7",  "conduction_transport", "lead3",        None, ( 250, -60)),
    ("Node_8",  "lumped_conductor",     "cathode",      None, ( 360, -60)),
    ("Node_9",  "conduction_transport", "lead4",        None, ( 470, -60)),
    ("Node_10", "environment",          "plus",         None, ( 580, -60)),
    # ionic leg (bottom row)
    ("Node_11", "dl_elyte",             "DL-elyte −",   None, (-140, 140)),
    ("Node_12", "diffusion_ionic",      "ionic diff",   None, ( -70, 140)),
    ("Node_13", "lumped_electrolyte",   "electrolyte",  None, (   0, 140)),
    ("Node_14", "diffusion_ionic",      "ionic diff",   None, (  70, 140)),
    ("Node_15", "dl_elyte",             "DL-elyte +",   None, ( 140, 140)),
    # species feed (electrolyte fill)
    ("Node_16", "diffusion_ionic",      "feed diff",    None, ( -60, 270)),
    ("Node_17", "environment",          "species feed", ALLOC_FEED, (-160, 270)),
]

ARCS = [
    ("Arc_1",  "Node_1",  "Node_2",  TF),   # minus → lead1
    ("Arc_2",  "Node_2",  "Node_3",  TF),   # lead1 → anode
    ("Arc_3",  "Node_3",  "Node_4",  TF),   # anode → lead2
    ("Arc_4",  "Node_4",  "Node_5",  TF),   # lead2 → DL-metal −
    ("Arc_5",  "Node_5",  "Node_11", REF),  # access: DL-metal → DL-elyte −
    ("Arc_6",  "Node_11", "Node_12", TF),   # DL-elyte − → ionic diff
    ("Arc_7",  "Node_12", "Node_13", TF),   # ionic diff → electrolyte
    ("Arc_8",  "Node_13", "Node_14", TF),   # electrolyte → ionic diff
    ("Arc_9",  "Node_14", "Node_15", TF),   # ionic diff → DL-elyte +
    ("Arc_10", "Node_6",  "Node_15", REF),  # access: DL-metal → DL-elyte +
    ("Arc_11", "Node_6",  "Node_7",  TF),   # DL-metal + → lead3
    ("Arc_12", "Node_7",  "Node_8",  TF),   # lead3 → cathode
    ("Arc_13", "Node_8",  "Node_9",  TF),   # cathode → lead4
    ("Arc_14", "Node_9",  "Node_10", TF),   # lead4 → plus
    ("Arc_15", "Node_17", "Node_16", TF),   # species feed → feed diff
    ("Arc_16", "Node_16", "Node_13", TF),   # feed diff → electrolyte
]


def main():
    # 1. artefact line (skip if it exists)
    cat = _req("GET", "/api/catalogue")
    existing = {a["iri"] for a in cat.get("lines", [])}
    if MODEL not in existing:
        _req("POST", "/api/catalogue/new", {
            "iri": MODEL, "type": "Model", "label": "charge_03 full cell",
            "uses": [ONT], "uses_library": [LIB],
            "uses_assignment": [ASSIGN], "uses_species": [SPECIES]})
        print("created", MODEL)
    else:
        print("exists", MODEL)

    # 2. model document
    doc = {
        "nodes": [node(i, et, lbl, alloc) for i, et, lbl, alloc, _ in NODES],
        "arcs": [arc(i, s, t, ty) for i, s, t, ty in ARCS],
        "composites": [{
            "treeId": 0, "label": "Root", "parentTreeId": None,
            "children": [{"id": n, "iri": f"{MODEL}/Node_{n}"}
                         for n in range(1, len(NODES) + 1)],
            "layout": {str(n): {"x": x, "y": y}
                       for n, (_i, _e, _l, _a, (x, y)) in enumerate(NODES, 1)},
            "knots": {}, "openArcs": [], "refersTo": None,
            "overrides": {}, "dissolvedFrom": None,
        }],
        "rootTreeId": 0, "nextTreeId": len(NODES) + 1,
        "arcCounter": len(ARCS) + 1,
        "speciesAliases": {}, "usesSpecies": [SPECIES], "usesModel": [],
    }
    _req("PUT", f"/api/modeller/model?graph={MODEL}", doc)
    print("PUT", MODEL, f"({len(NODES)} nodes, {len(ARCS)} arcs)")

    # 3. charge_02 repair — drop the spurious Arc_10 (DL-metal → env
    #    reference arc claiming the i port with no supplier)
    c2 = _req("GET", f"/api/modeller/model?graph={C2}")
    keep = [a for a in c2["arcs"] if not a["iri"].endswith("/Arc_10")]
    if len(keep) != len(c2["arcs"]):
        c2["arcs"] = keep
        for comp in c2["composites"]:
            comp.get("knots", {}).pop(f"{C2}/Arc_10", None)
        _req("PUT", f"/api/modeller/model?graph={C2}", c2)
        print("charge_02: dropped spurious Arc_10")

    # 4. emit reports
    for name, g in (("charge_02", C2), ("charge_03", MODEL)):
        rep = _req("GET", f"/api/instantiate/model?graph={g}")
        probs = rep.get("problems", [])
        print(f"{name}: {len(probs)} problem(s)")
        for p in probs:
            print("   -", p.get("kind"), "|", p.get("message"))


if __name__ == "__main__":
    main()
