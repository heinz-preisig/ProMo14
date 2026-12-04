#!/usr/bin/env python3
"""aa_01 values — the lumped AA alkaline cell, real extracted data.

Data provenance (docs/lumped-aa-model.md, docs/aa-cell-data.md):

  - Zn inventory 56.7 mmol (3.71 g), MnO2 96.5 mmol (8.39 g) —
    cathode capacity-limiting at 2.59 Ah
  - initial utilization f0 = 0.00631 -> MnOOH = f0 * 96.5 mmol,
    MnO2 the balance
  - KOH inventory 18.33 mmol total (0.007 mol/cm3 x 2.619 cm3 void)
  - initial KOH concentration ~7 M

Scoping decisions (v0, documented in docs/lumped-aa-model.md):
  - zincate bypassed: NET anode reaction Zn + 2OH- -> ZnO + 2e-
    with ZnO a pure phase — its constant chemical potential is
    ABSORBED into the effective formation data (not a species)
  - water likewise absorbed (solvent, ~constant mu)
  - MnO2/MnOOH solid-solution mixing is the real insertion
    physics and stays — the Nernst SOC slide emerges there
  - formation data: Zn/MnO2 real (0 / -465 kJ/mol); MnOOH
    calibrated so the standard-state EMF is ~1.5 V — absorbs the
    ZnO/H2O constants and the EMD non-stoichiometry offset
  - L_aff/lamp/transport coefficients: charge_07 starting points,
    calibration against the Part VIII reference curves is the
    follow-up

Idempotent.  Node numbering inherited from the charge_07 clone.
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
MODEL = "https://w3id.org/promo/model-aa-01"
M = MODEL

EPS = 1e-12   # union-row epsilon trace (charge_07 tripwire)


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

    # variable IRIs by label
    st, ctx = req("GET", f"/api/equation/context?graph="
                         f"{urllib.parse.quote(LIB, safe='')}")
    labels = {v.get("label"): v["iri"] for v in ctx.get("variables", [])}

    def put(var, cells, label):
        st, out = req("PUT", f"/api/instantiate/values?graph={g}",
                      {"variable": var, "values": cells})
        if st != 200:
            fail(label, st, out)
        print(f"{label}: {len(out.get('values', {}))} cell(s)")

    # ---- conduction legs — near-ideal (charge_07 inheritance) ----
    LEGS = [1, 2, 3, 4, 11, 12, 13, 14]
    put(f"{LIB}#V_135",
        {f"{M}/Arc_{a}": 1e5 for a in LEGS}, "kEl legs")
    put(f"{LIB}#V_136",
        {f"{M}/Arc_{a}": 1e-3 for a in LEGS}, "Rel legs")

    # ---- the lamp — target ~1 A draw at ~1.4 V -------------------
    put(f"{LIB}#V_160", {node(18): 0.7}, "Gel lamp (S) ~1.4 ohm")

    # ---- ionic transport — sealed feed ---------------------------
    put(f"{LIB}#V_42", {
        f"{node(n)}|{s}": (0.0 if n == 16 else 3e-6)
        for n in [12, 14, 16] for s in [OH, K]},
        "kDiffX — feed leg sealed")
    put(f"{LIB}#V_54", {**over_nodes([12, 14, 16], 1e-4),
                        node(20): 1e-5}, "Ayz")

    # ---- inventories — REAL AA data ------------------------------
    # ions: 18.33 mmol KOH total — bulk reservoir + DL traces
    INV_DL = {f"{node(n)}|{s}": 1.65e-4
              for n in [11, 15] for s in [OH, K]}
    INV_BULK = {f"{node(13)}|{s}": 0.018 for s in [OH, K]}
    put(f"{LIB}#V_6", {**INV_DL, **INV_BULK}, "n IC ions")

    # solids: zinc 56.7 mmol; MnO2 96.5 mmol total with f0 = 0.00631
    NZN, NMN_TOT, F0 = 0.0567, 0.0965, 0.00631
    ic_solids = {
        f"{node(5)}|{ZN}": NZN,
        f"{node(6)}|{MNO2}": NMN_TOT * (1 - F0),
        f"{node(6)}|{MNOOH}": NMN_TOT * F0,
        # union-row epsilon traces (charge_07 tripwire: ln chi NaN)
        f"{node(5)}|{MNO2}": EPS,
        f"{node(5)}|{MNOOH}": EPS,
        f"{node(6)}|{ZN}": EPS,
    }
    put(f"{LIB}#V_94", {
        **INV_DL, **INV_BULK, **ic_solids,
    }, "dndt state IC — ions + solids")

    put(f"{LIB}#V_130", {node(n): 0.0 for n in [5, 6, 3, 8]}, "qel IC")
    put(f"{LIB}#V_131", {node(n): 0.0 for n in [5, 6, 3, 8, 10]},
        "dqeldt state IC")
    put(f"{LIB}#V_137", {OH: -1.0, K: 1.0,
                         ZN: 0.0, MNO2: 0.0, MNOOH: 0.0}, "z_el")
    put(f"{LIB}#V_138", {"": 96485.0}, "const_F")

    # ---- double-layer capacitance --------------------------------
    put(f"{LIB}#V_134", {
        node(11): 2e-3, node(15): 2e-3,
        node(5): 2e-3, node(6): 2e-3,
        node(3): 1e-9, node(8): 1e-9,
        node(10): 1e-9, node(13): 1e-9}, "Cel")

    # ---- stoichiometry — signed, discharge forward ---------------
    # anode: Zn + 2 OH- -> (ZnO absorbed) + 2 e-     z_e = +2
    # cathode: MnO2 + e- -> MnOOH + OH-              z_e = -1
    put(labels["nu"], {
        f"{node(5)}|{ZN}": -1.0,      # anode: Zn consumed
        f"{node(11)}|{OH}": -2.0,     # anode: 2 OH- consumed
        f"{node(6)}|{MNO2}": -1.0,    # cathode: MnO2 consumed
        f"{node(6)}|{MNOOH}": +1.0,   # cathode: MnOOH formed
        f"{node(15)}|{OH}": +1.0,     # cathode: OH- released
        # explicit zero rows — full union coverage required
        # (charge_07 pattern: absent participants carry nu = 0,
        # the table must have no holes)
        f"{node(11)}|{K}": 0.0,
        f"{node(15)}|{K}": 0.0,
        f"{node(5)}|{MNO2}": 0.0,
        f"{node(5)}|{MNOOH}": 0.0,
        f"{node(6)}|{ZN}": 0.0,
    }, "nu tables")
    put(labels["z_e"], {node(22): +2.0, node(23): -1.0}, "z_e")

    # ---- kinetics — charge_07 stiffness as starting point --------
    put(labels["L_aff"], {node(22): 5e-9, node(23): 5e-9}, "L_aff")

    # ---- formation chemical potentials — THE EMF SOURCE ----------
    # Effective values with pure-phase absorption bookkeeping
    # (the absorbed species' formation energies fold into their own
    # interface's effective values — zeroing them makes the net
    # reaction endothermic and the cell runs BACKWARDS):
    #
    #   anode:  Zn + 2OH- -> ZnO + H2O + 2e- ; ZnO/H2O absorbed:
    #     nu_Zn.mu'_Zn = nu_Zn.mu_Zn + mu_ZnO + mu_H2O
    #     mu'_Zn = 0 - (-318300) - (-237130) = +555430
    #   cathode: MnO2 + H2O + e- -> MnOOH + OH- ; H2O absorbed:
    #     mu'_MnOOH = mu_MnOOH - mu_H2O = mu_MnOOH + 237130
    #     real manganite (-557700) gives EMF 1.38 V; EMD is
    #     non-stoichiometric and sits higher — calibrated -16266
    #     deeper so the interface-equilibrium EMF is 1.55 V:
    #     mu'_MnOOH = -557700 + 237130 - 16266 = -336836
    #   check: phi_ca - phi_an = -1.207 - (-2.757) = +1.55 V
    put(labels["chemPot0"], {
        f"{node(5)}|{ZN}": 555430.0,
        f"{node(6)}|{MNO2}": -465000.0,
        f"{node(6)}|{MNOOH}": -336836.0,
        # absorbed-phase epsilons must not contribute — reference 0
        f"{node(5)}|{MNO2}": 0.0,
        f"{node(5)}|{MNOOH}": 0.0,
        f"{node(6)}|{ZN}": 0.0,
        # ions — uniform reference, cancel in the full cell
        **{f"{node(n)}|{OH}": -10000.0 for n in [11, 15, 13]},
        **{f"{node(n)}|{K}": 0.0 for n in [11, 15, 13]},
    }, "chemPot0 formation")
    put(f"{LIB}#V_84", {"": 8.314}, "R (J/mol/K)")

    # ---- temperature — isothermal datum incl. metal nodes --------
    put(f"{ONT}#V_9", {
        node(11): 298.15, node(15): 298.15, node(13): 298.15,
        node(5): 298.15, node(6): 298.15,
        node(22): 298.15, node(23): 298.15}, "T (K)")

    # ---- time markers — ~1 h discharge ---------------------------
    put(f"{ONT}#V_11", {"": 0.0}, "t")
    put(f"{ONT}#V_21", {"": 0.0}, "to")
    put(f"{ONT}#V_22", {"": 4200.0}, "te")

    # ---- environment pins ----------------------------------------
    put(f"{LIB}#V_133", over_nodes([1, 17], 0.0), "Ue env")
    put(f"{LIB}#V_139", {
        f"{node(n)}|{s}": 0.0
        for n in [1, 17] for s in [OH, K]}, "chemPot_el env")
    put(f"{ONT}#V_34", over_nodes([1, 17], 1e5), "p_mech")
    put(f"{LIB}#V_144", over_nodes([3, 8, 10], 0.0), "apel")
    put(f"{LIB}#V_93", {
        f"{node(13)}|{s}": 0.0 for s in [OH, K]}, "r init zeros")

    # ---- thermal chain (charge_07 inheritance, isothermal) --------
    put(f"{LIB}#V_50", {node(20): 30.0}, "kQX")
    put(f"{LIB}#V_48", {node(19): 1e-3, node(21): 5.0e4}, "Cp")
    put(f"{LIB}#V_103", {
        node(19): 1e-3 * 298.0, node(21): 5.0e4 * 298.0},
        "dHdt state IC")

    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st}")
    print("=== aa_01 values authored ===")


if __name__ == "__main__":
    main()
