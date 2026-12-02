#!/usr/bin/env python3
"""Author charge_07 species-line additions into the species artefact.

Additive, idempotent: solid electrode species M (anode metal), X
(cathode host), MX (inserted product); solids allocations for the two
electrodes; interfacial reactions R_an/R_ca.  The artefact reactions
are presence-propagation rules only (no coefficients — nu lives in
Ko value cells at instantiation).  PUT is whole-document, so the
existing A/B/C content is preserved verbatim.
"""
import json
import urllib.request

BASE = "http://localhost:8000"
SP = "https://w3id.org/promo/species"
GRAPH = f"?graph={SP.replace(':', '%3A').replace('/', '%2F')}"


def get(path):
    return json.load(urllib.request.urlopen(f"{BASE}{path}"))


def put(path, body):
    req = urllib.request.Request(
        f"{BASE}{path}", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="PUT")
    return json.load(urllib.request.urlopen(req))


doc = get(f"/api/species/species{GRAPH}")
have = {c["label"]: c["iri"] for c in doc["components"]}
print("existing components:", sorted(have))

def comp(label):
    if label in have:
        return have[label]
    iri = f"{SP}/Component_{label.lower()}"
    doc["components"].append({"iri": iri, "label": label})
    have[label] = iri
    return iri

# Solid electrode species — immobile inventory, never transported.
m = comp("M")    # anode metal
x = comp("X")    # cathode host
mx = comp("MX")  # inserted product
a = have["A"]    # shuttle cation (existing)

# Allocations: per-electrode solids inventory.
allocs = {al["label"] for al in doc["allocations"]}
for label, members in (("anode-solids", [m]),
                       ("cathode-solids", [x, mx])):
    if label not in allocs:
        suffix = label.replace("-", "_")
        doc["allocations"].append({
            "iri": f"{SP}/Allocation_{suffix}",
            "label": label, "members": members})

# Interfacial reactions (presence rules; nu coefficients are value
# cells).  Direction: discharge-forward.
rxns = {r["label"] for r in doc["reactions"]}
if "R_an" not in rxns:
    doc["reactions"].append({
        "iri": f"{SP}/Reaction_R_an", "label": "R_an",
        "reactants": [m], "products": [a]})
if "R_ca" not in rxns:
    doc["reactions"].append({
        "iri": f"{SP}/Reaction_R_ca", "label": "R_ca",
        "reactants": [x, a], "products": [mx]})

put(f"/api/species/species{GRAPH}", doc)
print("authored:", sorted(have), "| reactions:",
      [r["label"] for r in doc["reactions"]])
