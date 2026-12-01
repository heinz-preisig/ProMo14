#!/usr/bin/env python3
"""Bind the value-cell table for model-charge-3 (charge_03 full cell).

Physical story: a 1 M 1:1 aqueous electrochemical cell, 1 cm^2
electrode/electrolyte cross-section, driven galvanostatically
(dqeldt pinned on the charge-transport legs; Ue pinned on the
environment nodes).  Run 1 uses CURRENT = 0 — a guaranteed-
consistent equilibrium that validates the _t0 residual machinery
before any drive is applied.  Re-run with CURRENT to energise.

Coordinate keys follow docs/value-cells.md: '|'-joined index-element
IRIs in the variable's indexStructure order (report's `indices`).
Same var IRI shared across entity types is fine — coordinate keys
never collide because the element sets differ; scalar (indexless)
params collapse to one "" cell shared by every occurrence.

Idempotent: PUT /values has replace semantics.

Usage:  uv run python scripts/author_charge_03_values.py [current]
        current defaults to 0.0 (equilibrium run).
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "http://localhost:8000"
MODEL = "https://w3id.org/promo/model-charge-3"
LIB = "https://w3id.org/promo/library"
ONT = "https://w3id.org/promo/ontology"
M = "https://w3id.org/promo/model-charge-3"
SPA = "https://w3id.org/promo/species/Component_mufi5olv"   # "A" cation z=+1
SPB = "https://w3id.org/promo/species/Component_mufi5qax"   # "B" anion z=-1

CURRENT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0


def req(method: str, path: str, body=None):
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


def put(var: str, cells: dict, label: str):
    g = urllib.parse.quote(MODEL, safe="")
    st, out = req("PUT", f"/api/instantiate/values?graph={g}",
                  {"variable": var, "values": cells})
    if st != 200:
        print(f"FAIL {label} ({var}): {st} {str(out)[:300]}",
              file=sys.stderr)
        sys.exit(1)
    print(f"{label}: {len(out.get('values', {}))} cell(s)")


def over_nodes(nodes, value, species=None):
    """Uniform value over a node (x species) coordinate set."""
    if species is None:
        return {node(n): value for n in nodes}
    return {f"{node(n)}|{s}": value for n in nodes for s in species}


def main():
    # ---- conduction_transport (electron legs; dqeldt = drive) ----
    # wipe stray cells written to the wrong namespace in an earlier run
    put(f"{LIB}#V_21", {}, "cleanup library#V_21")
    put(f"{LIB}#V_22", {}, "cleanup library#V_22")
    put(f"{LIB}#V_135",
        {f"{M}/Arc_{a}": 1e5 for a in
         [1, 2, 3, 4, 11, 12, 13, 14]},            # kEl ~ ideal conductor
        "kEl legs (S/m-eff)")
    put(f"{LIB}#V_136",
        {f"{M}/Arc_{a}": 1e-3 for a in
         [1, 2, 3, 4, 11, 12, 13, 14]},            # Rel lead resistance
        "Rel legs (ohm)")

    # ---- diffusion_ionic ----
    put(f"{LIB}#V_42", {                            # kDiffX ionic diffusivity
        f"{node(n)}|{s}": 1e-9
        for n in [12, 14, 16] for s in [SPA, SPB]}, "kDiffX (m2/s)")
    put(f"{LIB}#V_54", over_nodes(                # Ayz cross-section
        [12, 14, 16], 1e-4), "Ayz (m2)")

    # ---- dl_elyte (electrolyte side of the DL pair) ----
    put(f"{LIB}#V_95", {                            # no — initial moles
        **{f"{node(n)}|{s}": 1e-6
           for n in [11, 15] for s in [SPA, SPB]},
        # lumped_electrolyte node 13: bulk electrolyte ~0.1 mL @1M
        **{f"{node(13)}|{s}": 1e-4 for s in [SPA, SPB]}},
        "no all (mol)")
    put(f"{LIB}#V_6", {                             # n — IC = no (consistent)
        **{f"{node(n)}|{s}": 1e-6
           for n in [11, 15] for s in [SPA, SPB]},
        **{f"{node(13)}|{s}": 1e-4 for s in [SPA, SPB]}},
        "n IC (mol)")
    put(f"{LIB}#V_130", {                           # qel — IC, electroneutral
        node(5): 0.0, node(6): 0.0,
        node(3): 0.0, node(8): 0.0}, "qel IC (C)")
    # ODE state ICs — the declared state vars are the accumulators
    # (rate-named: 'dndt'/'dqeldt' are the extensive state slots, cf
    # test_01's dPdt/dmdt states).  V_131's table must carry BOTH the
    # conduction-leg drive cells and the state ICs — same var IRI.
    put(f"{LIB}#V_94", {                             # dndt state IC = amount
        **{f"{node(n)}|{s}": 1e-6
           for n in [11, 15] for s in [SPA, SPB]},
        **{f"{node(13)}|{s}": 1e-4 for s in [SPA, SPB]}},
        "dndt state IC (mol)")
    put(f"{LIB}#V_131", {**{node(n): CURRENT          # drive on legs
                           for n in [2, 4, 7, 9]},
                         **{node(n): 0.0              # charge state IC
                            for n in [5, 6, 3, 8]}},
        "dqeldt drive+IC (A/C)")
    put(f"{LIB}#V_137", {SPA: 1.0, SPB: -1.0},      # z_el charge numbers
        "z_el")
    put(f"{LIB}#V_138", {"": 96485.0},              # const_F (scalar cell)
        "const_F (C/mol)")
    put(f"{LIB}#V_134", {                           # Cel double-layer cap
        node(11): 2e-5, node(15): 2e-5,             # dl_elyte 0.2 F/m2 x 1cm2
        node(5): 2e-5, node(6): 2e-5,               # dl_metal
        node(3): 1e-9, node(8): 1e-9,               # conductor bulk ~0
        node(13): 1e-9},                            # electrolyte bulk ~0
        "Cel (F)")
    put(f"{LIB}#V_35", {                            # mu chemical-pot. datum —
        # ASYMMETRIC: the two half-cells share the electrode material
        # (same etypes/laws) but differ in interfacial chemistry —
        # the concentration-cell channel that makes it a battery.
        # ANTISYMMETRIC on z (mu_A = -mu_B): the r := k_ct*(eta -
        # mu/(z*F)) law needs every species' equilibrium to agree —
        # same-sign mu sets contradictory equilibria per species and
        # the interface ramps forever.
        f"{node(11)}|{SPA}": 5e3, f"{node(11)}|{SPB}": -5e3,
        f"{node(15)}|{SPA}": 0.0, f"{node(15)}|{SPB}": 0.0,
        f"{node(13)}|{SPA}": 0.0, f"{node(13)}|{SPB}": 0.0},
        "mu (J/mol)")
    put(f"{LIB}#V_149", {SPA: 1e-5, SPB: 0.0},     # k_ct charge-transfer —
        # SELECTIVE: only species A transfers across the interface —
        # a real electrode transfers one redox couple.  With k_ct on
        # both species, antisymmetric mu gives r_A = r_B identically,
        # net i = 0 and no EMF.
        "k_ct")
    put(f"{ONT}#V_11", {"": 0.0}, "t")              # time markers — shared
    put(f"{ONT}#V_21", {"": 0.0}, "to")             # scalar cells —
    put(f"{ONT}#V_22", {"": 1.0}, "te")             # ontology# not library#

    # ---- environment (boundary pins) ----
    put(f"{LIB}#V_133", over_nodes(                 # Ue — terminal potentials
        [1, 10, 17], 0.0), "Ue env (V)")
    put(f"{LIB}#V_139", {                           # mu_el feed datum
        f"{node(n)}|{s}": 0.0
        for n in [1, 10, 17] for s in [SPA, SPB]}, "mu_el env")
    put(f"{ONT}#V_34", over_nodes(                  # p_mech ambient
        [1, 10, 17], 1e5), "p_mech (Pa)")

    # ---- lumped_conductor energy leg ----
    put(f"{LIB}#V_144", over_nodes([3, 8], 0.0), "apel")

    # ---- lumped_electrolyte reaction datum ----
    put(f"{LIB}#V_93", {                            # r datum
        f"{node(13)}|{s}": 0.0 for s in [SPA, SPB]}, "r")

    # ---- persist ----
    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st} dirty={out.get('dirty', '?')}")


if __name__ == "__main__":
    main()
