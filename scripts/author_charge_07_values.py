#!/usr/bin/env python3
"""charge_07 values — the full cell set, mirroring charge_06 with the
affinity adaptations:

    - OBSOLETE and omitted: eta_eq (V_161), k_ct (V_149) — the
      surface affinity machinery replaces them.
    - chemPot0 carries FORMATION data on the electrode solids (the
      EMF source); ions keep a uniform reference.
    - T datum extends to the metal nodes (the honest-mu chain now
      runs there for the solids).
    - feed stays sealed (kDiffX node16 = 0) — a battery is a closed
      cell.
    - solid inventories: anode M = 1e-2 mol, cathode X = 1e-2,
      MX = 1e-4 (charged state).

Node numbering is the charge_06 clone's — nodes 1-21 identical,
22/23 the surfaces.  Idempotent.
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
MODEL = "https://w3id.org/promo/model-charge-7"
M = MODEL

SPA = "https://w3id.org/promo/species/Component_mufi5olv"   # A cation
SPB = "https://w3id.org/promo/species/Component_mufi5qax"   # B anion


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

    # species IRIs for the solids
    st, sp = req("GET", f"/api/species/species?graph="
                        f"{urllib.parse.quote(SPECIES, safe='')}")
    comp = {c.get("label"): c["iri"] for c in sp["components"]}
    SPM, SPX, SPMX = comp["M"], comp["X"], comp["MX"]

    def put(var, cells, label):
        st, out = req("PUT", f"/api/instantiate/values?graph={g}",
                      {"variable": var, "values": cells})
        if st != 200:
            fail(label, st, out)
        print(f"{label}: {len(out.get('values', {}))} cell(s)")

    # ---- conduction legs — near-ideal --------------------------------
    LEGS = [1, 2, 3, 4, 11, 12, 13, 14]
    put(f"{LIB}#V_135",
        {f"{M}/Arc_{a}": 1e5 for a in LEGS}, "kEl legs")
    put(f"{LIB}#V_136",
        {f"{M}/Arc_{a}": 1e-3 for a in LEGS}, "Rel legs")

    # ---- the lamp -----------------------------------------------------
    put(f"{LIB}#V_160", {node(18): 0.33}, "Gel lamp (S)")

    # ---- ionic transport — sealed feed --------------------------------
    put(f"{LIB}#V_42", {
        f"{node(n)}|{s}": (0.0 if n == 16 else 3e-6)
        for n in [12, 14, 16] for s in [SPA, SPB]},
        "kDiffX — feed leg sealed")
    put(f"{LIB}#V_54", {**over_nodes([12, 14, 16], 1e-4),
                        node(20): 1e-5}, "Ayz")

    # ---- ion inventories — AAA/coin-cell scale ------------------------
    INV_DL = {f"{node(n)}|{s}": 1e-5
              for n in [11, 15] for s in [SPA, SPB]}
    INV_BULK = {f"{node(13)}|{s}": 1e-2 for s in [SPA, SPB]}
    put(f"{LIB}#V_6", {**INV_DL, **INV_BULK}, "n IC ions")
    put(f"{LIB}#V_94", {
        **INV_DL, **INV_BULK,
        # solid state-of-charge inventories (charged state)
        f"{node(5)}|{SPM}": 1e-2,
        f"{node(6)}|{SPX}": 1e-2,
        f"{node(6)}|{SPMX}": 1e-4,
    }, "dndt state IC — ions + solids")
    put(f"{LIB}#V_130", {node(n): 0.0 for n in [5, 6, 3, 8]}, "qel IC")
    put(f"{LIB}#V_131", {node(n): 0.0 for n in [5, 6, 3, 8, 10]},
        "dqeldt state IC")
    put(f"{LIB}#V_137", {SPA: 1.0, SPB: -1.0,
                         SPM: 0.0, SPX: 0.0, SPMX: 0.0}, "z_el")
    put(f"{LIB}#V_138", {"": 96485.0}, "const_F")

    # ---- double-layer capacitance -------------------------------------
    put(f"{LIB}#V_134", {
        node(11): 2e-3, node(15): 2e-3,
        node(5): 2e-3, node(6): 2e-3,
        node(3): 1e-9, node(8): 1e-9,
        node(10): 1e-9, node(13): 1e-9}, "Cel")

    # ---- formation chemical potentials — THE EMF SOURCE ---------------
    # solids: mu_X + mu_M - mu_MX = 145 kJ/mol -> ~1.5 V open circuit
    put(f"{LIB}#V_163", {
        f"{node(5)}|{SPM}": 0.0,
        f"{node(6)}|{SPX}": 0.0,
        f"{node(6)}|{SPMX}": -145000.0,
        # ions — uniform reference everywhere they appear
        **{f"{node(n)}|{SPA}": -10000.0 for n in [11, 15, 13]},
        **{f"{node(n)}|{SPB}": 0.0 for n in [11, 15, 13]},
    }, "chemPot0 formation")
    put(f"{LIB}#V_84", {"": 8.314}, "R (J/mol/K)")

    # ---- temperature — isothermal datum incl. METAL nodes -------------
    put(f"{ONT}#V_9", {
        node(11): 293.15, node(15): 293.15, node(13): 293.15,
        node(5): 293.15, node(6): 293.15,
        node(22): 293.15, node(23): 293.15}, "T (K)")

    # ---- time markers ---------------------------------------------------
    put(f"{ONT}#V_11", {"": 0.0}, "t")
    put(f"{ONT}#V_21", {"": 0.0}, "to")
    put(f"{ONT}#V_22", {"": 600.0}, "te")

    # ---- environment pins ----------------------------------------------
    put(f"{LIB}#V_133", over_nodes([1, 17], 0.0), "Ue env")
    put(f"{LIB}#V_139", {
        f"{node(n)}|{s}": 0.0
        for n in [1, 17] for s in [SPA, SPB]}, "chemPot_el env")
    put(f"{ONT}#V_34", over_nodes([1, 17], 1e5), "p_mech")
    put(f"{LIB}#V_144", over_nodes([3, 8, 10], 0.0), "apel")
    put(f"{LIB}#V_93", {
        f"{node(13)}|{s}": 0.0 for s in [SPA, SPB]}, "r init zeros")

    # ---- thermal chain ---------------------------------------------------
    put(f"{LIB}#V_50", {node(20): 30.0}, "kQX")
    put(f"{LIB}#V_48", {node(19): 1e-3, node(21): 5.0e4}, "Cp")
    put(f"{LIB}#V_103", {
        node(19): 1e-3 * 293.0, node(21): 5.0e4 * 293.0},
        "dHdt state IC")

    # ---- persist ---------------------------------------------------------
    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st}")
    print("=== charge_07 values authored ===")


if __name__ == "__main__":
    main()
