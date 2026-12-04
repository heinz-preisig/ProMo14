#!/usr/bin/env python3
"""Author aa_01 species-line additions into the species artefact.

Additive, idempotent.  AA alkaline-cell v0 chemistry (docs/
lumped-aa-model.md scoping):

  - electrolyte: OH (hydroxyl, the charge shuttle, z = -1),
    K (potassium, spectator cation, z = +1)
  - anode solids: Zn, ZnO
  - cathode solids: MnO2, MnOOH
  - reactions (discharge-forward, NET form — zincate bypassed,
    water absorbed into effective formation data):
      R_an_aa: Zn + 2 OH- -> ZnO + (H2O) + 2 e-      z_e = +2
      R_ca_aa: MnO2 + (H2O) + e- -> MnOOH + OH-      z_e = -1
    full cell: Zn + 2 MnO2 + H2O -> ZnO + 2 MnOOH   (correct
    alkaline-cell stoichiometry; OH- conserved)

PUT is whole-document, so existing content is preserved verbatim.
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


oh = comp("OH")        # hydroxyl — shuttle anion
k = comp("K")          # potassium — spectator cation
zn = comp("Zn")        # anode metal
zno = comp("ZnO")      # anode oxidation product
mno2 = comp("MnO2")    # cathode host
mnooh = comp("MnOOH")  # cathode inserted product

# Allocations: per-electrode solids inventory (aa-specific IRIs —
# the charge_07 allocations keep their own members).
allocs = {al["label"] for al in doc["allocations"]}
for label, members in (("anode-solids-aa", [zn, zno]),
                       ("cathode-solids-aa", [mno2, mnooh])):
    if label not in allocs:
        suffix = label.replace("-", "_")
        doc["allocations"].append({
            "iri": f"{SP}/Allocation_{suffix}",
            "label": label, "members": members})

# Interfacial reactions (presence rules; nu coefficients are value
# cells at instantiation).  Direction: discharge-forward.
rxns = {r["label"] for r in doc["reactions"]}
if "R_an_aa" not in rxns:
    doc["reactions"].append({
        "iri": f"{SP}/Reaction_R_an_aa", "label": "R_an_aa",
        "reactants": [zn, oh], "products": [zno]})
if "R_ca_aa" not in rxns:
    doc["reactions"].append({
        "iri": f"{SP}/Reaction_R_ca_aa", "label": "R_ca_aa",
        "reactants": [mno2], "products": [mnooh, oh]})

put(f"/api/species/species{GRAPH}", doc)
print("authored:", sorted(have), "| reactions:",
      [r["label"] for r in doc["reactions"]])
