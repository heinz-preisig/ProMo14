#!/usr/bin/env python3
"""Rebind the value-cell table for model-charge-5 — POCKET-LIGHT rescale.

The heating-wire parameter set inherited from charge_03 was never
physically sized.  Static analysis of the emitted equations:

    EMF        = mu/(zF)            = 5e3/96485     ~ 52 mV
    R_ct       = 1/(zF*k_ct)        = 1/(96485e-5)  ~ 1 ohm per interface
    R_ion      = 1/((zF)^2*kDiffX*Ayz)              ~ 1075 ohm  (!!)
    inventory  = 1e-4 mol           ~ 9.6 C = 2.7 mAh
    heat loss  = kQX*Ayz            = 10*1e-2 = 0.1 W/K
    wire Cp    = 22.5 J/K           (~60 g metal)

so the cell was shorted internally by a kilo-ohm electrolyte, drove a
load 1000x smaller than its internal resistance, stored half a joule,
and any heat it made was instantly wicked away.  The quench the first
run showed is exactly that regime.

This script re-sizes to a torch/penlight demonstration:

  BATTERY — a 1.5 V-class cell
    mu      +/-1.45e5 J/mol   OCV = 1.5 V  (real couple: 150 kJ/mol-range)
    k_ct    2e-4 mol/(s V)    R_ct ~ 52 mOhm per interface (good electrode)
    kDiffX  3e-6              reads as D/L_eff for a ~0.3 mm separator
                              with aqueous D ~ 1e-9 m2/s — the model
                              folds the thickness into the coefficient
                              (no length variable exists).  R_ion ~ 0.36 ohm.
    Cel     2e-3 F            porous-electrode double layer (x100 flat)
    no      bulk 1e-2 mol     ~965 C ~ 270 mAh — AAA/coin scale
              DL   1e-5 mol   surface inventory x10 (resupply buffer)

  LAMP — filament, not heating wire
    Gel     0.33 S            R_lamp = 3 ohm — torch-bulb scale; with
                              internal ~0.5 ohm the cell runs near the
                              power point: I ~ 0.43 A, P_lamp ~ 0.55 W
    Cp      1e-3 J/K          ~mg-scale filament (deliberately heavy for
                              a watchable heat-up transient of seconds)
    loss    kQX*Ayz = 30*1e-5 = 3e-4 W/K   equilibrium dT ~ 1800 K at
                              0.55 W — bright-filament temperature
    Ayz     1e-5 m2           filament surface (mm2-scale coil)
    kQX     30 W/m2K          lumped loss coefficient (gas + radiation)

Expected circuit: R_total ~ 3.5 ohm, I ~ 0.43 A, terminal ~1.3 V,
P_lamp ~ 0.55 W, filament heats toward ~2000 K equilibrium, battery
depletes over ~2000+ s.  Whether the concentration-overpotential
feedback (electroneutral charge bookkeeping — mu is a constant datum,
there is no Nernst term) lets the plateau sustain is exactly what the
numeric run answers; surface inventory and kDiffX are the knobs.

Idempotent: PUT /values has replace semantics.  Values only — topology
and assignments are author_charge_05_load.py's business.
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "http://localhost:8000"
MODEL = "https://w3id.org/promo/model-charge-5"
LIB = "https://w3id.org/promo/library"
ONT = "https://w3id.org/promo/ontology"
M = MODEL
SPA = "https://w3id.org/promo/species/Component_mufi5olv"   # cation z=+1
SPB = "https://w3id.org/promo/species/Component_mufi5qax"   # anion z=-1


def req(method, path, body=None):
    r = urllib.request.Request(
        API + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def node(n):
    return f"{M}/Node_{n}"


def put(var, cells, label):
    g = urllib.parse.quote(MODEL, safe="")
    st, out = req("PUT", f"/api/instantiate/values?graph={g}",
                  {"variable": var, "values": cells})
    if st != 200:
        print(f"FAIL {label}: {st} {str(out)[:300]}", file=sys.stderr)
        sys.exit(1)
    print(f"{label}: {len(out.get('values', {}))} cell(s)")


def over_nodes(nodes, value, species=None):
    if species is None:
        return {node(n): value for n in nodes}
    return {f"{node(n)}|{s}": value for n in nodes for s in species}


def main():
    # ---- conduction legs — unchanged, near-ideal ---------------------
    LEGS = [1, 2, 3, 4, 11, 12, 13, 14]
    put(f"{LIB}#V_135",
        {f"{M}/Arc_{a}": 1e5 for a in LEGS}, "kEl legs")
    put(f"{LIB}#V_136",
        {f"{M}/Arc_{a}": 1e-3 for a in LEGS}, "Rel legs")

    # ---- THE LAMP ----------------------------------------------------
    put(f"{LIB}#V_160", {node(18): 0.33},
        "Gel lamp (S) — 3 ohm filament, torch-bulb scale")

    # ---- ionic transport — THE kilo-ohm fix --------------------------
    put(f"{LIB}#V_42", {
        f"{node(n)}|{s}": 3e-6
        for n in [12, 14, 16] for s in [SPA, SPB]},
        "kDiffX (m2/s-e ff = D/L) — thin separator, R_ion ~0.36 ohm")
    put(f"{LIB}#V_54", {**over_nodes([12, 14, 16], 1e-4),
                        node(20): 1e-5},
        "Ayz (m2) — electrodes 1 cm2, filament surface 1e-5")

    # ---- inventory — AAA/coin-cell scale ------------------------------
    INV_DL = {f"{node(n)}|{s}": 1e-5
              for n in [11, 15] for s in [SPA, SPB]}
    INV_BULK = {f"{node(13)}|{s}": 1e-2 for s in [SPA, SPB]}
    put(f"{LIB}#V_95", {**INV_DL, **INV_BULK}, "no (mol)")
    put(f"{LIB}#V_6", {**INV_DL, **INV_BULK}, "n IC (mol)")
    put(f"{LIB}#V_94", {**INV_DL, **INV_BULK}, "dndt state IC (mol)")

    put(f"{LIB}#V_130", {
        node(5): 0.0, node(6): 0.0,
        node(3): 0.0, node(8): 0.0}, "qel IC (C)")
    put(f"{LIB}#V_131", {node(n): 0.0
                         for n in [5, 6, 3, 8, 10]},
        "dqeldt state IC (C)")
    put(f"{LIB}#V_137", {SPA: 1.0, SPB: -1.0}, "z_el")
    put(f"{LIB}#V_138", {"": 96485.0}, "const_F (C/mol)")

    # ---- double-layer capacitance — porous-electrode scale ------------
    put(f"{LIB}#V_134", {
        node(11): 2e-3, node(15): 2e-3,
        node(5): 2e-3, node(6): 2e-3,
        node(3): 1e-9, node(8): 1e-9,
        node(10): 1e-9, node(13): 1e-9}, "Cel (F)")

    # ---- the EMF — 1.5 V-class cell -----------------------------------
    put(f"{LIB}#V_35", {
        f"{node(11)}|{SPA}": 1.45e5, f"{node(11)}|{SPB}": -1.45e5,
        f"{node(15)}|{SPA}": 0.0, f"{node(15)}|{SPB}": 0.0,
        f"{node(13)}|{SPA}": 0.0, f"{node(13)}|{SPB}": 0.0},
        "mu (J/mol) — OCV ~1.5V, antisymmetric datum at node_11")
    put(f"{LIB}#V_149", {SPA: 2e-4, SPB: 0.0},
        "k_ct — R_ct ~52 mOhm/interface, species A transfers only")

    # ---- time markers --------------------------------------------------
    put(f"{ONT}#V_11", {"": 0.0}, "t")
    put(f"{ONT}#V_21", {"": 0.0}, "to")
    put(f"{ONT}#V_22", {"": 600.0}, "te — 10 min pocket-light window")

    # ---- environment pins — unchanged ----------------------------------
    put(f"{LIB}#V_133", over_nodes([1, 17], 0.0), "Ue env (V)")
    put(f"{LIB}#V_139", {
        f"{node(n)}|{s}": 0.0
        for n in [1, 17] for s in [SPA, SPB]}, "mu_el env")
    put(f"{ONT}#V_34", over_nodes([1, 17], 1e5), "p_mech (Pa)")
    put(f"{LIB}#V_144", over_nodes([3, 8, 10], 0.0), "apel")
    put(f"{LIB}#V_93", {
        f"{node(13)}|{s}": 0.0 for s in [SPA, SPB]}, "r")

    # ---- thermal chain — filament physics ------------------------------
    put(f"{LIB}#V_50", {node(20): 30.0},
        "kQX — lumped loss coeff; kQX*Ayz = 3e-4 W/K")
    put(f"{LIB}#V_48", {node(19): 1e-3, node(21): 5.0e4},
        "Cp total (J/K) — mg-scale filament; room sink unchanged")
    put(f"{LIB}#V_103", {
        node(19): 1e-3 * 293.0, node(21): 5.0e4 * 293.0},
        "dHdt state IC = H0 (J) — both lumps start at 293 K")

    # ---- persist ----
    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st} dirty={out.get('dirty', '?')}")
    print("=== charge_05 pocket-light values authored ===")


if __name__ == "__main__":
    main()
