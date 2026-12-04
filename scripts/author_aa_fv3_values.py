#!/usr/bin/env python3
"""aa-fv3 values — finite-volume radial cathode chain.

Inherits the aa_01 datum set and re-distributes the cathode over
three radial shells.  Shell volumes (radial thirds of the annulus
r_s=0.45..r_c=0.66, L=4.15):

    shell1 (inner) 0.8853 cm3  frac 0.2913
    shell2 (mid)   1.0130 cm3  frac 0.3334
    shell3 (outer) 1.1408 cm3  frac 0.3754

Distribution rules:
  - MnO2/MnOOH inventories split by shell volume fraction (uniform
    initial utilisation f0 across the cathode — the spatial
    variation is the OUTPUT, not the input)
  - chemPot0/nu per shell identical to aa_01 values
  - z_e = -1 on all three cathode surfaces
  - L_aff per surface scaled by shell volume fraction — the
    shell's interfacial area is proportional to its share of
    cathode volume (first-pass scaling, documented)
  - new electronic matrix legs near-ideal (matrix 19.8 S/cm is
    milliohm-scale — honest); new pore-diffusion legs inherit the
    aa_01 ionic coefficients (calibration follow-up)
  - ion pore inventories and DL capacitance split by volume
    fraction

Anode side identical to aa_01.  Idempotent.
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
SPECIES = "https://w3id.org/promo/species"
MODEL = "https://w3id.org/promo/model-aa-fv3"
M = MODEL

EPS = 1e-12
F0 = 0.00631          # initial cathode utilisation
NMN_TOT = 0.0965      # total MnO2+MnOOH inventory, mol
NZN = 0.0567

# shell roles: (metal node, elyte node, surface node, volume frac)
SHELLS = [(24, 15, 28, 0.2913),   # inner — separator side
          (25, 26, 29, 0.3334),   # mid
          (6, 27, 23, 0.3754)]    # outer — can side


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


def node(n):
    return f"{M}/Node_{n}"


def over_nodes(nodes, value, species=None):
    if species is None:
        return {node(n): value for n in nodes}
    return {f"{node(n)}|{s}": value for n in nodes for s in species}


def main():
    g = urllib.parse.quote(MODEL, safe="")

    st, sp = req("GET", f"/api/species/species?graph="
                        f"{urllib.parse.quote(SPECIES, safe='')}")
    comp = {c.get("label"): c["iri"] for c in sp["components"]}
    OH, K = comp["OH"], comp["K"]
    ZN, MNO2, MNOOH = comp["Zn"], comp["MnO2"], comp["MnOOH"]

    st, ctx = req("GET", f"/api/equation/context?graph="
                         f"{urllib.parse.quote(LIB, safe='')}")
    labels = {v.get("label"): v["iri"] for v in ctx.get("variables", [])}

    def put(var, cells, label):
        st, out = req("PUT", f"/api/instantiate/values?graph={g}",
                      {"variable": var, "values": cells})
        if st != 200:
            fail(label, st, out)
        print(f"{label}: {len(out.get('values', {}))} cell(s)")

    METALS = [5, 24, 25, 6]           # anode + 3 cathode shells
    ELYTES = [11, 15, 26, 27]         # anode DL + 3 shells
    SURF_CA = [28, 29, 23]

    # ---- conduction legs — near-ideal incl. matrix legs ----------
    LEGS = [1, 2, 3, 4, 11, 12, 13, 14, 26, 27, 28, 29]
    put(f"{LIB}#V_135",
        {f"{M}/Arc_{a}": 1e5 for a in LEGS}, "kEl legs")
    put(f"{LIB}#V_136",
        {f"{M}/Arc_{a}": 1e-3 for a in LEGS}, "Rel legs")

    # ---- the lamp — ~1 A draw ------------------------------------
    put(f"{LIB}#V_160", {node(18): 0.7}, "Gel lamp (S)")

    # ---- ionic transport — sealed feed; new pore legs inherit ----
    put(f"{LIB}#V_42", {
        f"{node(n)}|{s}": (0.0 if n == 16 else 3e-6)
        for n in [12, 14, 16, 32, 33] for s in [OH, K]},
        "kDiffX — feed sealed, pore legs")
    put(f"{LIB}#V_54", {**over_nodes([12, 14, 16, 32, 33], 1e-4),
                        node(20): 1e-5}, "Ayz")

    # ---- inventories ----------------------------------------------
    # ions: anode DL as aa_01; cathode pore inventory split by frac
    INV_DL = {f"{node(11)}|{s}": 1.65e-4 for s in [OH, K]}
    for nn, frac in ((15, 0.2913), (26, 0.3334), (27, 0.3754)):
        for s in [OH, K]:
            INV_DL[f"{node(nn)}|{s}"] = 1.65e-4 * frac / 0.3754
    INV_BULK = {f"{node(13)}|{s}": 0.018 for s in [OH, K]}
    put(f"{LIB}#V_6", {**INV_DL, **INV_BULK}, "n IC ions")

    # solids: anode unchanged; cathode shells split by volume
    ic = {
        f"{node(5)}|{ZN}": NZN,
        f"{node(5)}|{MNO2}": EPS,
        f"{node(5)}|{MNOOH}": EPS,
    }
    for mnode, _, _, frac in SHELLS:
        nsh = NMN_TOT * frac
        ic[f"{node(mnode)}|{MNO2}"] = nsh * (1 - F0)
        ic[f"{node(mnode)}|{MNOOH}"] = nsh * F0
        ic[f"{node(mnode)}|{ZN}"] = EPS
    put(f"{LIB}#V_94", {**INV_DL, **INV_BULK, **ic},
        "dndt state IC — ions + solids")

    put(f"{LIB}#V_130",
        {node(n): 0.0 for n in [5, 6, 24, 25, 3, 8]}, "qel IC")
    put(f"{LIB}#V_131",
        {node(n): 0.0 for n in [5, 6, 24, 25, 3, 8, 10]},
        "dqeldt state IC")
    put(f"{LIB}#V_137", {OH: -1.0, K: 1.0,
                         ZN: 0.0, MNO2: 0.0, MNOOH: 0.0}, "z_el")
    put(f"{LIB}#V_138", {"": 96485.0}, "const_F")

    # ---- double-layer capacitance — split by shell -----------------
    cel = {
        node(11): 2e-3,
        node(5): 2e-3,
        node(3): 1e-9, node(8): 1e-9,
        node(10): 1e-9, node(13): 1e-9}
    for mnode, enode, _, frac in SHELLS:
        cel[node(mnode)] = 2e-3 * frac
        cel[node(enode)] = 2e-3 * frac
    put(f"{LIB}#V_134", cel, "Cel")

    # ---- stoichiometry — full union coverage ------------------------
    nu = {
        f"{node(5)}|{ZN}": -1.0,
        f"{node(11)}|{OH}": -2.0,
        f"{node(5)}|{MNO2}": 0.0,
        f"{node(5)}|{MNOOH}": 0.0,
        f"{node(11)}|{K}": 0.0,
    }
    for mnode, enode, _, _ in SHELLS:
        nu[f"{node(mnode)}|{MNO2}"] = -1.0
        nu[f"{node(mnode)}|{MNOOH}"] = +1.0
        nu[f"{node(mnode)}|{ZN}"] = 0.0
        nu[f"{node(enode)}|{OH}"] = +1.0
        nu[f"{node(enode)}|{K}"] = 0.0
    put(labels["nu"], nu, "nu tables")
    put(labels["z_e"], {node(22): +2.0,
                        **{node(s): -1.0 for s in SURF_CA}}, "z_e")

    # ---- kinetics — per-shell scaling by interfacial share ---------
    put(labels["L_aff"], {
        node(22): 5e-9,
        **{node(s): 5e-9 * frac for _, _, s, frac in SHELLS}}, "L_aff")

    # ---- formation chemical potentials — as aa_01 -------------------
    cp0 = {
        f"{node(5)}|{ZN}": 555430.0,
        f"{node(5)}|{MNO2}": 0.0,
        f"{node(5)}|{MNOOH}": 0.0,
    }
    for mnode, _, _, _ in SHELLS:
        cp0[f"{node(mnode)}|{MNO2}"] = -465000.0
        cp0[f"{node(mnode)}|{MNOOH}"] = -336836.0
        cp0[f"{node(mnode)}|{ZN}"] = 0.0
    cp0.update({f"{node(n)}|{OH}": -10000.0 for n in ELYTES + [13]})
    cp0.update({f"{node(n)}|{K}": 0.0 for n in ELYTES + [13]})
    put(labels["chemPot0"], cp0, "chemPot0 formation")
    put(f"{LIB}#V_84", {"": 8.314}, "R (J/mol/K)")

    # ---- temperature -------------------------------------------------
    put(f"{ONT}#V_9", {
        **over_nodes([11, 15, 26, 27, 13, 5, 6, 24, 25, 22, 23, 28, 29],
                     298.15)}, "T (K)")

    # ---- time markers --------------------------------------------------
    put(f"{ONT}#V_11", {"": 0.0}, "t")
    put(f"{ONT}#V_21", {"": 0.0}, "to")
    put(f"{ONT}#V_22", {"": 4200.0}, "te")

    # ---- environment pins ----------------------------------------------
    put(f"{LIB}#V_133", over_nodes([1, 17], 0.0), "Ue env")
    put(f"{LIB}#V_139", {
        f"{node(n)}|{s}": 0.0
        for n in [1, 17] for s in [OH, K]}, "chemPot_el env")
    put(f"{ONT}#V_34", over_nodes([1, 17], 1e5), "p_mech")
    put(f"{LIB}#V_144", over_nodes([3, 8, 10], 0.0), "apel")
    put(f"{LIB}#V_93", {
        f"{node(13)}|{s}": 0.0 for s in [OH, K]}, "r init zeros")

    # ---- thermal chain ---------------------------------------------------
    put(f"{LIB}#V_50", {node(20): 30.0}, "kQX")
    put(f"{LIB}#V_48", {node(19): 1e-3, node(21): 5.0e4}, "Cp")
    put(f"{LIB}#V_103", {
        node(19): 1e-3 * 298.0, node(21): 5.0e4 * 298.0},
        "dHdt state IC")

    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st}")
    print("=== aa-fv3 values authored ===")


if __name__ == "__main__":
    main()
