#!/usr/bin/env python3
"""charge_06 — pocket light with CLASSICAL half-cell EMF anchoring.

The charge_03/05 battery anchors its interfacial equilibrium in the
``mu`` datum of the MOBILE electrolyte species (E_r_ct: r :=
k_ct*(eta - mu/(zF))).  Structurally that makes the hot DL node
chemically hot in the transport sense: species migrate down the mu
gradient, the electrolyte reaches electrochemical equilibrium by pure
species rearrangement (z*F*dUe = -dmu, Nernst), eta pins at mu/(zF)
and the faradaic branch dies — the self-discharge of a concentration
cell, which is exactly what the charge_05 probes showed.

Real batteries anchor the EMF in IMMOBILE solid electrode phases.
The classical representation (this model): the equilibrium interface
voltage is DECLARED DATA per interface — the tabulated half-cell
potential, anchored in electrode chemistry that cannot equilibrate
away.  The electrolyte species keep an honest uniform mu (= 0), so
nothing chemically hot sits on anything mobile; the shuttle species
is consumed at one interface and produced at the other, and the
interior charge current is its migration.

New vocabulary, all additive (nothing existing changes):

    eta_eq [N]  macroscopic, V — equilibrium value of the interfacial
                voltage drop eta := phi - Ue for the electrode couple;
                classical electrode-potential datum, per-interface.
    E_r_ct_halfcell  alternative on r:
                r := k_ct * (eta - eta_eq)   — linearised charge
                transfer driven by the DEPARTURE from the interface
                equilibrium.  eta_eq being [N] (not [N,S]) encodes the
                thermodynamic fact that one interface has ONE
                equilibrium voltage, whatever couple sets it.

Fork, per the charge_04 precedent: ``library/assignments-halfcell``
carries all assignments verbatim except ``dl_elyte`` (E_r_ct ->
E_r_ct_halfcell, +eta_eq instantiated), and ``model-charge-6`` pins
it via usesAssignment.  Topology is a VERBATIM clone of
model-charge-5 (battery + lamp + room) — only the semantics differ.

Values: the charge_05 pocket-light set, except
    mu      -> 0 everywhere   (honest electrolyte, no hot species)
    eta_eq  node_11 = 0.0, node_15 = +1.503 V   (anode/cathode half-
            cell potentials; only the difference is physical — the
            cathode-plus polarity now matches the node labels)

Expected: the open-circuit rest state is a true equilibrium (species
rearrangement cannot relax the solid-anchored interface equilibria),
so the discharge through the lamp should SUSTAIN rather than block.

Idempotent — safe to re-run.
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
ASG = "https://w3id.org/promo/library/assignments"
ASG_HC = "https://w3id.org/promo/library/assignments-halfcell"
SPECIES = "https://w3id.org/promo/species"
MODEL_SRC = "https://w3id.org/promo/model-charge-5"
MODEL = "https://w3id.org/promo/model-charge-6"
M = MODEL

SPA = "https://w3id.org/promo/species/Component_mufi5olv"   # cation z=+1
SPB = "https://w3id.org/promo/species/Component_mufi5qax"   # anion z=-1

V_R = f"{LIB}#V_93"          # r        [N,S] reactions
ET_ELYTE = f"{ONT}#etype_dl_elyte"

IDX_N = f"{ONT}#idx_node"
AX_DET = f"{ONT}#axis_determination_physical"
AX_FUN = f"{ONT}#axis_function_physical"
AX_ROLE = f"{ONT}#axis_role_information"
T_DET_CONST = f"{ONT}#term_determination_constant"
T_FUN_COEFF = f"{ONT}#term_function_coefficient"
T_ROLE_PAR = f"{ONT}#term_info_role_parameter"
TOK_CHG = f"{ONT}#token_charge"
EQ_GENERIC = f"{ONT}#eqclass_generic"

U_VOLT = [-3, 2, 0, 1, 0, -1, 0, 0]     # same frame as eta/Ue


def req(method, path, body=None):
    r = urllib.request.Request(
        BASE + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def fail(tag, st, out):
    print(f"FAIL {tag}: {st} {str(out)[:400]}", file=sys.stderr)
    sys.exit(1)


def node(n):
    return f"{M}/Node_{n}"


def put(var, cells, label):
    g = urllib.parse.quote(MODEL, safe="")
    st, out = req("PUT", f"/api/instantiate/values?graph={g}",
                  {"variable": var, "values": cells})
    if st != 200:
        fail(label, st, out)
    print(f"{label}: {len(out.get('values', {}))} cell(s)")


def over_nodes(nodes, value, species=None):
    if species is None:
        return {node(n): value for n in nodes}
    return {f"{node(n)}|{s}": value for n in nodes for s in species}


def main():
    gl = urllib.parse.quote(LIB, safe="")

    st, ctx = req("GET", f"/api/equation/context?graph={gl}")
    if st != 200:
        fail("library context", st, ctx)
    live = {v["iri"]: v for v in ctx.get("variables", [])}

    # ================== 1. eta_eq variable =============================
    eta_eq_rec = next((v for v in live.values()
                       if v.get("label") == "eta_eq"
                       and v.get("network") == "macroscopic"), None)
    if eta_eq_rec is None:
        used = {v["internal_id"] for v in live.values()}
        nxt = max((int(i[2:]) for i in used
                   if i.startswith("V_") and i[2:].isdigit()),
                  default=0) + 1
        while f"V_{nxt}" in used:
            nxt += 1
        iid = f"V_{nxt}"
        iri = f"{LIB}#{iid}"
        eta_eq_rec = {
            "iri": iri, "label": "eta_eq", "network": "macroscopic",
            "domain_iri": f"{ONT}#domain_macroscopic", "type": None,
            "units": U_VOLT, "index_structures": [IDX_N],
            "internal_id": iid,
            "aliases": {"latex": "{\\eta}^{eq}", "global_ID": iri},
            "doc": "Equilibrium interfacial voltage drop — the value "
                   "of eta := phi - Ue at which the electrode couple "
                   "is at equilibrium; the classical half-cell "
                   "potential, declared per interface as tabulated "
                   "data.  Anchored in the IMMOBILE electrode "
                   "chemistry: unlike the mu/(zF) anchor it plays no "
                   "role in electrolyte transport, so species "
                   "rearrangement cannot relax it.  [N]-indexed on "
                   "purpose: one interface has ONE equilibrium "
                   "voltage, whichever couple sets it (charge_06).",
            "port_variable": False, "frozen": False,
            # token profile mirrors eta exactly so eta - eta_eq
            # signature-checks in the rate law.
            "tokens": [TOK_CHG], "token_vector": None, "value": None,
            "equations": {},
            "classifications": {
                AX_DET: T_DET_CONST,
                AX_FUN: T_FUN_COEFF,
                AX_ROLE: T_ROLE_PAR},
        }
        st, out = req("POST", f"/api/equation/variables?graph={gl}",
                      eta_eq_rec)
        if st not in (200, 201):
            fail("eta_eq POST", st, out)
        print(f"{iid} eta_eq: POST {st}")
    else:
        iri = eta_eq_rec["iri"]
        print(f"{eta_eq_rec['internal_id']} eta_eq: exists")
    V_ETA_EQ = iri

    # ================== 2. rate-law alternative on r ===================
    rec_r = dict(live[V_R])
    eqs = rec_r.setdefault("equations", {})
    have = set(eqs) | {e.get("internal_id") for e in eqs.values()
                       if isinstance(e, dict)}
    if "E_r_ct_halfcell" not in have:
        eqs["E_r_ct_halfcell"] = {
            "iri": f"{LIB}#E_r_ct_halfcell",
            "internal_id": "E_r_ct_halfcell",
            "lhs": V_R,
            "rhs": "( physical!k_ct * ( macroscopic!eta - "
                   "macroscopic!eta_eq ) )",
            "equation_class": EQ_GENERIC,
            "network": "reactions",
            "doc": "linearised charge transfer driven by the "
                   "departure from the interface equilibrium — "
                   "r := k_ct*(eta - eta_eq); classical half-cell "
                   "anchoring (charge_06), replacing the mu/(zF) "
                   "anchor of E_r_ct that leaks into electrolyte "
                   "transport.",
        }
        st, out = req(
            "PUT", f"/api/equation/variables/"
            f"{urllib.parse.quote(V_R, safe='')}?graph={gl}", rec_r)
        if st != 200:
            fail("r alt-eq", st, out)
        print("V_93 r: +E_r_ct_halfcell alternative")
    else:
        print("E_r_ct_halfcell: exists")

    # ================== 3. assignments fork ============================
    st, cat = req("GET", "/api/catalogue")
    existing = {a["iri"] for a in cat.get("lines", [])}
    if ASG_HC not in existing:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": ASG_HC, "type": "Assignment",
            "label": "assignments — half-cell EMF variant",
            "uses": [ONT], "uses_library": [LIB]})
        if st not in (200, 201):
            fail("asg artefact", st, out)
        print("created", ASG_HC)

    st, asgs = req("GET", f"/api/behaviour/assignments?graph="
                          f"{urllib.parse.quote(ASG, safe='')}")
    if st != 200:
        fail("assignments GET", st, asgs)

    ghc = urllib.parse.quote(ASG_HC, safe="")
    for a in asgs:
        sel = {k: a[k] for k in
               ("entity_type", "sequence", "base_equation",
                "state_variables", "instantiated", "ports", "outputs")}
        if a["entity_type"] == ET_ELYTE:
            sel["sequence"] = [
                f"{LIB}#E_r_ct_halfcell"
                if e.rsplit("#", 1)[-1] == "E_r_ct" else e
                for e in a["sequence"]]
            if V_ETA_EQ not in sel["instantiated"]:
                sel["instantiated"] = list(a["instantiated"]) + [V_ETA_EQ]
        st, out = req("PUT", f"/api/behaviour/assignment?graph={ghc}",
                      sel)
        if st != 200:
            fail(f"asg {a['entity_type'].rsplit('#', 1)[-1]}", st, out)
        tag = " *" if a["entity_type"] == ET_ELYTE else ""
        print(f"asg {a['entity_type'].rsplit('#', 1)[-1]}: "
              f"closed={out.get('closed')} "
              f"problems={len(out.get('problems') or [])}{tag}")
        for p in (out.get("problems") or []):
            print(f"   problem: {str(p)[:300]}")

    # ================== 4. model clone (verbatim) ======================
    if MODEL not in existing:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": MODEL, "type": "Model",
            "label": "charge_06 pocket light — half-cell EMF",
            "uses": [ONT], "uses_library": [LIB],
            "uses_assignment": [ASG_HC], "uses_species": [SPECIES]})
        if st not in (200, 201):
            fail("model artefact", st, out)
        print("created", MODEL)

    st, doc = req("GET", f"/api/modeller/model?graph="
                         f"{urllib.parse.quote(MODEL_SRC, safe='')}")
    if st != 200:
        fail("model doc GET", st, doc)
    doc = json.loads(json.dumps(doc).replace(MODEL_SRC, MODEL))
    st, out = req("PUT", f"/api/modeller/model?graph="
                         f"{urllib.parse.quote(MODEL, safe='')}", doc)
    if st != 200:
        fail("model PUT", st, out)
    print(f"model-charge-6 PUT ({len(doc.get('nodes', []))} nodes, "
          f"{len(doc.get('arcs', []))} arcs)")

    # ================== 5. values ======================================
    # ---- conduction legs — near-ideal ---------------------------------
    LEGS = [1, 2, 3, 4, 11, 12, 13, 14]
    put(f"{LIB}#V_135",
        {f"{M}/Arc_{a}": 1e5 for a in LEGS}, "kEl legs")
    put(f"{LIB}#V_136",
        {f"{M}/Arc_{a}": 1e-3 for a in LEGS}, "Rel legs")

    # ---- the lamp ------------------------------------------------------
    put(f"{LIB}#V_160", {node(18): 0.33},
        "Gel lamp (S) — 3 ohm filament, torch-bulb scale")

    # ---- ionic transport ----------------------------------------------
    put(f"{LIB}#V_42", {
        f"{node(n)}|{s}": 3e-6
        for n in [12, 14, 16] for s in [SPA, SPB]},
        "kDiffX (D/L) — thin separator, R_ion ~0.36 ohm")
    put(f"{LIB}#V_54", {**over_nodes([12, 14, 16], 1e-4),
                        node(20): 1e-5},
        "Ayz (m2)")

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

    # ---- THE SEMANTIC SWAP --------------------------------------------
    # mu: honest electrolyte — uniform zero, nothing hot on anything
    # mobile.  The EMF now lives ONLY in the eta_eq interface data.
    put(f"{LIB}#V_35", {
        f"{node(n)}|{s}": 0.0
        for n in [11, 15, 13] for s in [SPA, SPB]},
        "mu (J/mol) — uniform zero: honest electrolyte")
    put(V_ETA_EQ, {
        node(11): 0.0,          # anode half-cell potential (reference)
        node(15): 1.503},       # cathode — the 1.5 V difference IS
        "eta_eq (V) — half-cell equilibrium potentials")   # the EMF
    put(f"{LIB}#V_149", {SPA: 2e-4, SPB: 0.0},
        "k_ct — species A shuttles only")

    # ---- time markers --------------------------------------------------
    put(f"{ONT}#V_11", {"": 0.0}, "t")
    put(f"{ONT}#V_21", {"": 0.0}, "to")
    put(f"{ONT}#V_22", {"": 600.0}, "te — 10 min pocket-light window")

    # ---- environment pins ----------------------------------------------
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
        "kQX — kQX*Ayz = 3e-4 W/K")
    put(f"{LIB}#V_48", {node(19): 1e-3, node(21): 5.0e4},
        "Cp total (J/K) — mg-scale filament; room sink")
    put(f"{LIB}#V_103", {
        node(19): 1e-3 * 293.0, node(21): 5.0e4 * 293.0},
        "dHdt state IC = H0 (J) — both lumps start at 293 K")

    # ---- persist ----
    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st} dirty={out.get('dirty', '?')}")
    print("=== charge_06 half-cell authored ===")


if __name__ == "__main__":
    main()
