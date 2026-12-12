#!/usr/bin/env python3
"""charge_05 — battery discharge through a heating wire into a room.

Clone of model-charge-3 (the verified battery: antisymmetric mu datum
on node_11, selective k_ct, electrochemical r := k_ct*(eta - mu/zF),
OCV = mu/(z*F) ~ 51.8 mV) plus the energy-consumer chain the user
specified 2026-12-01:

    The load is a heating wire with a certain energy capacity.
    Its energy balance takes electrical work in and a heat flow to
    the room out; the wire temperature is defined via its heat
    capacity.

Topology additions (4 nodes, 5 arcs — see MODEL CLONE section):

    Node_10  env -> lumped_conductor   (+ terminal post; its Ue pin
                                        disappears — the pin would
                                        clamp the terminal voltage)
    Node_18  etype_load               heating wire, electrical half —
                                        conduction transport verbatim
                                        (fe = kEl*sum(sigma*Ue, X), a
                                        resistor) plus Pel_tot output
    Node_19  etype_wire_thermal       the wire's thermal mass:
                                        dUdt = ahq + Pel_tot,
                                        T = U/Cp  (user's heat-capacity
                                        temperature)
    Node_20  etype_heat_transport     Fourier/Newton leg wire -> room,
                                        fQx = kQX*Ayz*sum(sigma*T, X)
                                        (E_28 verbatim)
    Node_21  etype_room               room air lump: dUdt = ahq,
                                        T = U/Cp

    Arc_17/18  Node_10 - load - Node_1     charge (token-flow)
    Arc_19     load -> wire                access (reference, Pel_tot)
    Arc_20/21  wire - heat leg - room      heat (token-flow)

The electrical loop closes env_1(ground) -> chain_1 -> DL pair ->
chain_2 -> Node_10 -> load -> env_1: the interfacial EMF drives a
discharge current through the wire.  Electrical work consumed there
( Pel_tot = sum sigma*(Ue*fe) over X ) crosses to the thermal side
by an access arc — the transducer pairing pattern, since one entity
type claims one token.

New vocabulary, all additive (no fork of assignments needed — nothing
existing changes):
    etype_load          child of etype_conduction_transport
    etype_wire_thermal  child of etype_lumped
    etype_room          child of etype_lumped
    Pel_tot  [N]        dissipated power scalar + E_Pel_tot
    E_dUdt_wire         dUdt := ahq + Pel_tot   (alternative on dUdt)
    E_dUdt_heat         dUdt := ahq             (alternative on dUdt)
    E_U                 U := Integral(dUdt)     (first definition of U)
    E_T_cap             T := U*inv(Cp)          (alternative on T;
                        Cp is the lump's TOTAL heat capacity J/K —
                        ParDiff(H,T) — the air amount lives inside the
                        Cp datum)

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
SPECIES = "https://w3id.org/promo/species"
MODEL_SRC = "https://w3id.org/promo/model-charge-3"
MODEL = "https://w3id.org/promo/model-charge-5"

SPA = "https://w3id.org/promo/species/Component_mufi5olv"   # cation z=+1
SPB = "https://w3id.org/promo/species/Component_mufi5qax"   # anion z=-1

# --- vars / equations --------------------------------------------------
V_FE = f"{LIB}#V_132"       # fe   charge flow
V_UE = f"{LIB}#V_133"       # Ue   charge effort
V_FQX = f"{LIB}#V_55"       # fQx  heat flow per contact
V_T = f"{ONT}#V_9"          # T    temperature effort (ontology floor)
V_U = f"{ONT}#V_5"          # U    internal energy (ontology floor)
V_DUDT = f"{LIB}#V_145"     # dUdt — WRONG FRAME (cleanup target)
V_DHDT = f"{LIB}#V_103"     # dHdt enthalpy rate state
V_H = f"{LIB}#V_45"         # H    enthalpy state
V_CP = f"{LIB}#V_48"        # Cp   total heat capacity (J/K)
V_KQX = f"{LIB}#V_50"       # kQX  heat-transfer coeff
V_AYZ = f"{LIB}#V_54"       # Ayz  cross-section
V_KEL = f"{LIB}#V_135"      # kEl  conductance coeff
V_REL = f"{LIB}#V_136"      # Rel  lead resistance
V_CEL = f"{LIB}#V_134"      # Cel  charge capacitance
V_TIME = f"{ONT}#V_11"      # t    time marker
F_HEAT = f"{ONT}#F_heat"    # heat incidence matrix

IDX_N = f"{ONT}#idx_node"
AX_DET = f"{ONT}#axis_determination_physical"
AX_FUN = f"{ONT}#axis_function_physical"
T_DET_VAR = f"{ONT}#term_determination_variable"
T_FUN_FLOW = f"{ONT}#term_function_flow"
EQ_GENERIC = f"{ONT}#eqclass_generic"

U_POWER = [-3, 2, 0, 1, 0, 0, 0, 0]   # W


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


def main():
    gl = urllib.parse.quote(LIB, safe="")
    go = urllib.parse.quote(ONT, safe="")

    st, ctx = req("GET", f"/api/equation/context?graph={gl}")
    if st != 200:
        fail("library context", st, ctx)
    live = {v["iri"]: v for v in ctx.get("variables", [])}

    # ================== 1. entity types ================================
    st, ets = req("GET", f"/api/ontology/entity-types?graph={go}")
    if st != 200:
        fail("entity types", st, ets)
    have_et = {e["iri"] for e in ets}
    src_et = {e["iri"].rsplit("#", 1)[-1]: e for e in ets}

    NEW_ETYPES = [
        ("etype_load", "Heating wire — electrical",
         "etype_conduction_transport",
         "Electrical half of the heating wire — a charge transport "
         "(resistor: fe = kEl*sum(sigma*Ue, X)) that additionally "
         "reports the electrical power it consumes, Pel_tot = "
         "sum(sigma*(Ue*fe), X).  The dissipation crosses to the "
         "wire's thermal half over an access arc — the transducer "
         "pairing pattern, one token per entity."),
        ("etype_wire_thermal", "Heating wire — thermal mass",
         "etype_lumped",
         "Thermal half of the heating wire — a thermal capacity with "
         "energy balance dUdt = ahq + Pel_tot: electrical work in "
         "(access arc) minus heat lost to the room.  Wire temperature "
         "defined via its heat capacity: T = U/Cp."),
        ("etype_room", "Room — air lump",
         "etype_lumped",
         "Room air as a thermal capacity — dUdt = ahq (heat inflow "
         "from the wire's heat leg), T = U/Cp.  Cp is the lump's "
         "total heat capacity; the given amount of air lives inside "
         "the Cp datum."),
    ]
    for frag, label, parent, doc in NEW_ETYPES:
        iri = f"{ONT}#{frag}"
        if iri in have_et:
            print(f"{frag}: exists")
            continue
        tpl = src_et[parent.rsplit("#", 1)[-1]]
        rec = dict(tpl)
        rec.update({
            "iri": iri, "label": label,
            "parent": f"{ONT}#{parent}", "description": doc,
            "scale_values": tpl.get("scale_values") or [],
        })
        st, out = req("POST", f"/api/ontology/entity-types?graph={go}",
                      rec)
        if st not in (200, 201):
            fail(f"etype {frag}", st, out)
        print(f"{frag}: POST {st}")

    # ================== 2. Pel_tot var + equation ======================
    pel_tot_rec = next((v for v in live.values()
                        if v.get("label") == "Pel_tot"), None)
    if pel_tot_rec is None:
        used = {v["internal_id"] for v in live.values()}
        nxt = max((int(i[2:]) for i in used
                   if i.startswith("V_") and i[2:].isdigit()),
                  default=0) + 1
        while f"V_{nxt}" in used:
            nxt += 1
        iid = f"V_{nxt}"
        iri = f"{LIB}#{iid}"
        pel_tot_rec = {
            "iri": iri, "label": "Pel_tot", "network": "macroscopic",
            "domain_iri": f"{ONT}#domain_macroscopic", "type": None,
            "units": U_POWER, "index_structures": [IDX_N],
            "internal_id": iid,
            "aliases": {"latex": "{P}^{el}_{tot}", "global_ID": iri},
            "doc": "Electrical power consumed by a two-contact "
                   "charge transport — the sigma-weighted through-sum "
                   "of per-contact power Ue*fe = Joule dissipation "
                   "inside the element.  Read by the transducer's "
                   "thermal half over an access arc.",
            "port_variable": True, "frozen": False,
            # token_signal only, algebraically neutral — the phi/i
            # access-arc pattern: a conserved-token claim would widen
            # the port demand surface to token-flow contacts.
            "tokens": [f"{ONT}#token_signal"],
            "token_vector": {}, "value": None,
            "equations": {
                "E_Pel_tot": {
                    "iri": f"{LIB}#E_Pel_tot",
                    "internal_id": "E_Pel_tot", "lhs": iri,
                    # G*dV^2 form — the per-contact product sigma*(Ue*fe)
                    # needs the X<->A_el join, a documented open language
                    # gap (design-discussion §32/§45).  For a resistive
                    # element the dissipation G*dV*i = G*dV^2 spells with
                    # scalar through-drops only.
                    "rhs": "( ( Gel * reduceSum( ( physical!sigma * "
                           "Ue ), X ) ) * reduceSum( ( physical!sigma "
                           "* Ue ), X ) )",
                    "equation_class": EQ_GENERIC,
                    "network": "macroscopic",
                    "doc": "dissipated power = conductance times "
                           "squared through-drop — the resistive "
                           "element's Joule heat, spelt join-free "
                           "because the per-contact form sigma*(Ue*fe) "
                           "needs the open X<->A_el join (§32/§45).",
                },
            },
            "classifications": {
                AX_DET: T_DET_VAR, AX_FUN: T_FUN_FLOW},
        }
        st, out = req("POST", f"/api/equation/variables?graph={gl}",
                      pel_tot_rec)
        if st not in (200, 201):
            fail("Pel_tot POST", st, out)
        print(f"{iid} Pel_tot: POST {st}")
    else:
        iid = pel_tot_rec["internal_id"]
        iri = pel_tot_rec["iri"]
        print(f"{iid} Pel_tot: exists")
    V_PELTOT = iri

    # --- force-update E_Pel_tot's rhs — the first POST persisted the
    # join-needing per-contact form; the resistive G*dV^2 spelling is
    # the join-free replacement.
    WANT_RHS = ("( ( Gel * reduceSum( ( physical!sigma * Ue ), X ) ) "
                "* reduceSum( ( physical!sigma * Ue ), X ) )")
    rec = dict(live[V_PELTOT])
    # match by durable equation IRI — the server mints numeric internal
    # ids (E_Pel_tot's record is internal_id E_108), so an internal_id
    # match never fires and the rewrite silently skips.
    def _is_pel_tot(e):
        return (isinstance(e, dict)
                and (e.get("iri") or "").endswith("#E_Pel_tot"))
    cur = ""
    for e in (rec.get("equations") or {}).values():
        if _is_pel_tot(e):
            cur = (e.get("rhs") or "").strip()
    if cur != WANT_RHS:
        for k, e in (rec.get("equations") or {}).items():
            if _is_pel_tot(e):
                e["rhs"] = WANT_RHS
        st, out = req(
            "PUT", f"/api/equation/variables/"
            f"{urllib.parse.quote(V_PELTOT, safe='')}?graph={gl}", rec)
        if st != 200:
            fail("E_Pel_tot rewrite", st, out)
        print("E_Pel_tot: rewritten join-free (G*dV^2)")

    # --- Gel: element conductance [N] — a lumped resistor's conductance
    # is an element property, unlike the distributed legs' per-arc kEl.
    gel_rec = next((v for v in live.values()
                    if v.get("label") == "Gel"), None)
    if gel_rec is None:
        used = {v["internal_id"] for v in live.values()}
        nxt = max((int(i[2:]) for i in used
                   if i.startswith("V_") and i[2:].isdigit()),
                  default=0) + 1
        while f"V_{nxt}" in used:
            nxt += 1
        gid = f"V_{nxt}"
        giri = f"{LIB}#{gid}"
        U_SIEMENS = [3, -2, 0, -1, 0, 2, 0, 0]   # S = s3 A2 / (kg m2)
        gel_rec = {
            "iri": giri, "label": "Gel", "network": "macroscopic",
            "domain_iri": f"{ONT}#domain_macroscopic", "type": None,
            "units": U_SIEMENS, "index_structures": [IDX_N],
            "internal_id": gid,
            "aliases": {"latex": "{G}^{el}", "global_ID": giri},
            "doc": "Element conductance — a lumped charge-transport "
                   "element's through-conductance [N].  Unlike kEl "
                   "[A_el] on the distributed legs, a discrete "
                   "resistor's conductance is a property of the "
                   "element, not of each contact.",
            "port_variable": False, "frozen": False, "tokens": [],
            "token_vector": None, "value": None, "equations": {},
            "classifications": {
                AX_DET: f"{ONT}#term_determination_constant",
                AX_FUN: f"{ONT}#term_function_coefficient",
                f"{ONT}#axis_role_information":
                    f"{ONT}#term_info_role_parameter",
            },
        }
        st, out = req("POST", f"/api/equation/variables?graph={gl}",
                      gel_rec)
        if st not in (200, 201):
            fail("Gel POST", st, out)
        print(f"{gid} Gel: POST {st}")
    else:
        giri = gel_rec["iri"]
        print(f"{gel_rec['internal_id']} Gel: exists")
    V_GEL = giri

    # ================== 3. alternative equations =======================
    def alt_eq(var_iri, frag, rhs, doc, network):
        rec = dict(live[var_iri])
        eqs = rec.setdefault("equations", {})
        # live records carry full equation bodies under the key already
        have = set()
        for k, e in eqs.items():
            have.add(k)
            if isinstance(e, dict):
                have.add(e.get("internal_id"))
        if frag in have:
            print(f"{frag}: exists")
            return
        eqs[frag] = {
            "iri": f"{LIB}#{frag}", "internal_id": frag,
            "lhs": var_iri, "rhs": rhs,
            "equation_class": EQ_GENERIC, "network": network,
            "doc": doc,
        }
        # Check in library scope regardless of the var's home: writes
        # route to the owning graph by IRI (_write_graph — the post-
        # incident fix), while library scope resolves both library and
        # ontology references (needed for E_T_cap on ontology#V_9,
        # which references library#H/Cp).
        st_, out_ = req(
            "PUT",
            f"/api/equation/variables/"
            f"{urllib.parse.quote(var_iri, safe='')}?graph={gl}", rec)
        if st_ != 200:
            fail(f"{frag} alt", st_, out_)
        print(f"{frag}: added to {var_iri.rsplit('#', 1)[-1]}")

    # --- remove the wrong-frame dUdt alternatives (user ruled the
    # enthalpy balance: at atmospheric pressure the heat input goes
    # into H, and Cp = ParDiff(H,T) is the constant-pressure heat
    # capacity — pairing U with Cp mixes thermodynamic frames).
    rec = dict(live.get(V_DUDT) or {})
    eqs = rec.get("equations") or {}
    if any(k in eqs for k in ("E_dUdt_wire", "E_dUdt_heat")):
        rec["equations"] = {k: e for k, e in eqs.items()
                            if k not in ("E_dUdt_wire", "E_dUdt_heat")
                            and (not isinstance(e, dict)
                                 or e.get("internal_id") not in
                                 ("E_dUdt_wire", "E_dUdt_heat"))}
        st_, out_ = req(
            "PUT",
            f"/api/equation/variables/"
            f"{urllib.parse.quote(V_DUDT, safe='')}?graph={gl}", rec)
        if st_ != 200:
            fail("dUdt cleanup", st_, out_)
        print("V_145 dUdt: wrong-frame alternatives removed")

    # --- load conduction law: fe := Gel * through-drop — same ohmic
    # content as E_fe_ohm but with the element-scoped conductance.
    alt_eq(
        V_FE, "E_fe_gel",
        "( Gel * reduceSum( ( physical!sigma * Ue ), X ) )",
        "ohmic through-flow with element conductance — the lumped "
        "resistor's law; alternative to E_fe_ohm (kEl per-arc) for "
        "discrete elements whose conductance is element-scoped.",
        "macroscopic")

    # --- enthalpy-frame balance alternatives.  The general balance
    # E_dHdt (species enthalpy + heat + work + pressure terms) reduces
    # EXACTLY for these lumps: no species arcs (ah = 0), no mechanical
    # work (aw = 0), constant volume/pressure lump (al = 0).  The
    # wire's electrical work input is the conversion source Pel_tot,
    # read over the access arc — matching the user's phrasing:
    # "the energy balance has electrical work as input and a heat
    # flow to the room".
    alt_eq(
        V_DHDT, "E_dHdt_wire",
        "( physical!ahq + Pel_tot )",
        "wire thermal-mass enthalpy balance — electrical work in "
        "(Pel_tot over the access arc) plus heat-contact flows "
        "(ahq = sum F_heat*fQx, signed negative out): the wire warms "
        "by Joule input minus heat lost to the room.  Exact "
        "reduction of E_dHdt for a species-free, work-free lump.",
        "macroscopic")
    alt_eq(
        V_DHDT, "E_dHdt_heat",
        "physical!ahq",
        "room air enthalpy balance — heat inflow summation only.  "
        "Exact reduction of E_dHdt for a species-free, work-free "
        "lump; constant-pressure pV work is precisely why the frame "
        "is enthalpy.",
        "macroscopic")
    alt_eq(
        V_H, "E_H",
        "Integral( macroscopic!dHdt :: universe!t in "
        "[ universe!to, universe!t ] )",
        "enthalpy integrates its balance — capacitance reading of H "
        "as the lump's energy state.  Alternative to the "
        "thermodynamic E_18 (U + p*V), which needs U/V states these "
        "lumps don't carry.",
        "physical")
    # E_T_cap (T := H*inv(Cp)) is NOT authored here anymore — ruled
    # 2026-12-11: an authored inverse is the wrong frame entirely.
    # The architecture is the root formulation — H = integral cp(T)
    # dT as canonical algebra, the DAE solver inverting numerically
    # — and the empirical content is only the cp(T) form, supplied
    # by closure lines as foreign alternatives on canonical Cp
    # (R-DATA-24): closure-cp-constant is the seed, authored by
    # scripts/reshape_cp_closure.py.  The assignment sequences below
    # still reference the historical {LIB}#E_T_cap IRI: re-running
    # this script end-to-end needs the closure-line successor wired
    # in first (the wire/room assignments are not in the store
    # anyway — the charge_05 frame is partially retired).

    # ================== 4. assignments ================================
    ET_LOAD = f"{ONT}#etype_load"
    ET_WIRE = f"{ONT}#etype_wire_thermal"
    ET_ROOM = f"{ONT}#etype_room"
    ET_HTX = f"{ONT}#etype_heat_transport"
    E_FEOHM = f"{LIB}#E_fe_ohm"
    E_28 = f"{LIB}#E_28"
    E_59 = f"{LIB}#E_59"

    st, have_asg = req(
        "GET",
        f"/api/behaviour/assignments?graph="
        f"{urllib.parse.quote(ASG, safe='')}")
    if st != 200:
        fail("assignments GET", st, have_asg)
    have_ets = {a["entity_type"] for a in have_asg}

    ga = urllib.parse.quote(ASG, safe="")
    NEW_ASSIGNMENTS = [
        (ET_LOAD, {
            "entity_type": ET_LOAD,
            "sequence": [f"{LIB}#E_fe_gel", f"{LIB}#E_Pel_tot"],
            "base_equation": None,
            "state_variables": [],
            "instantiated": [V_GEL, f"{ONT}#F_el"],
            "ports": [V_UE],
            "outputs": [V_FE, V_PELTOT],
        }),
        (ET_WIRE, {
            "entity_type": ET_WIRE,
            "sequence": [E_59, f"{LIB}#E_dHdt_wire", f"{LIB}#E_H",
                         f"{LIB}#E_T_cap"],
            "base_equation": f"{LIB}#E_dHdt_wire",
            "state_variables": [V_DHDT],
            "instantiated": [V_CP, V_TIME, F_HEAT],
            "ports": [V_FQX, V_PELTOT],
            "outputs": [V_T],
        }),
        (ET_HTX, {
            "entity_type": ET_HTX,
            "sequence": [E_28],
            "base_equation": None,
            "state_variables": [],
            "instantiated": [V_KQX, V_AYZ, F_HEAT],
            "ports": [V_T],
            "outputs": [V_FQX],
        }),
        (ET_ROOM, {
            "entity_type": ET_ROOM,
            "sequence": [E_59, f"{LIB}#E_dHdt_heat", f"{LIB}#E_H",
                         f"{LIB}#E_T_cap"],
            "base_equation": f"{LIB}#E_dHdt_heat",
            "state_variables": [V_DHDT],
            "instantiated": [V_CP, V_TIME, F_HEAT],
            "ports": [V_FQX],
            "outputs": [V_T],
        }),
    ]
    for et, sel in NEW_ASSIGNMENTS:
        st, out = req(
            "PUT", f"/api/behaviour/assignment?graph={ga}", sel)
        if st != 200:
            fail(f"asg {et.rsplit('#', 1)[-1]}", st, out)
        tag = "new" if et not in have_ets else "re-PUT"
        print(f"asg {et.rsplit('#', 1)[-1]}: closed={out.get('closed')} "
              f"problems={len(out.get('problems') or [])} ({tag})")
        for p in (out.get("problems") or []):
            print(f"   problem: {str(p)[:300]}")

    # ================== 5. model clone ================================
    st, cat = req("GET", "/api/catalogue")
    existing = {a["iri"] for a in cat.get("lines", [])}
    if MODEL not in existing:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": MODEL, "type": "Model",
            "label": "charge_05 discharge — heating wire + room",
            "uses": [ONT], "uses_library": [LIB],
            "uses_assignment": [ASG], "uses_species": [SPECIES]})
        if st not in (200, 201):
            fail("model artefact", st, out)
        print("created", MODEL)

    st, doc = req(
        "GET", f"/api/modeller/model?graph="
        f"{urllib.parse.quote(MODEL_SRC, safe='')}")
    if st != 200:
        fail("model doc GET", st, doc)
    doc = json.loads(json.dumps(doc).replace(MODEL_SRC, MODEL))

    # --- retype Node_10: environment -> lumped_conductor (terminal post)
    nodes = {n["iri"]: n for n in doc["nodes"]}
    n10 = nodes[f"{MODEL}/Node_10"]
    if n10["entityType"] != f"{ONT}#etype_lumped_conductor":
        n10["entityType"] = f"{ONT}#etype_lumped_conductor"
        print("Node_10 retyped env -> lumped_conductor")

    # --- add the four new nodes ---------------------------------------
    def add_node(num, etype, label):
        iri = f"{MODEL}/Node_{num}"
        if iri not in nodes:
            doc["nodes"].append({
                "iri": iri, "entityType": f"{ONT}#{etype}",
                "label": label, "speciesAllocation": None,
                "reactions": [], "fixes": [], "alignedComponent": None})
            print(f"Node_{num} ({label}): added")

    add_node(18, "etype_load", "load")
    add_node(19, "etype_wire_thermal", "wire")
    add_node(20, "etype_heat_transport", "heat_leg")
    add_node(21, "etype_room", "room")

    # --- add the five new arcs ----------------------------------------
    arcs = {a["iri"] for a in doc["arcs"]}
    TF = "https://w3id.org/promo#ArcType/token-flow"
    REF = "https://w3id.org/promo#ArcType/reference"

    def add_arc(num, src, tgt, atype):
        iri = f"{MODEL}/Arc_{num}"
        if iri not in arcs:
            doc["arcs"].append({
                "iri": iri, "sourceIri": f"{MODEL}/Node_{src}",
                "targetIri": f"{MODEL}/Node_{tgt}",
                "arcType": atype,
                "referenceFrom": None, "referenceTo": None,
                "permeable": None})
            print(f"Arc_{num}: Node_{src}->Node_{tgt} added")

    add_arc(17, 10, 18, TF)     # terminal post -> load   (charge)
    add_arc(18, 18, 1, TF)      # load -> env_1           (charge)
    add_arc(19, 18, 19, REF)    # load -> wire            (Pel_tot)
    add_arc(20, 19, 20, TF)     # wire -> heat leg        (heat)
    add_arc(21, 20, 21, TF)     # heat leg -> room        (heat)

    # --- composite tree: new nodes join the root children -------------
    comp = doc["composites"][0]
    have_ids = {c["iri"] for c in comp["children"]}
    nid = max(c["id"] for c in comp["children"]) + 1
    for num in (18, 19, 20, 21):
        iri = f"{MODEL}/Node_{num}"
        if iri not in have_ids:
            comp["children"].append({"id": nid, "iri": iri})
            nid += 1
    doc["nextTreeId"] = max(doc.get("nextTreeId", 0), nid)
    doc["arcCounter"] = max(doc.get("arcCounter", 0), 22)

    st, out = req(
        "PUT", f"/api/modeller/model?graph="
        f"{urllib.parse.quote(MODEL, safe='')}", doc)
    if st != 200:
        fail("model PUT", st, out)
    print(f"model-charge-5 PUT ({len(doc.get('nodes', []))} nodes, "
          f"{len(doc.get('arcs', []))} arcs)")

    # ================== 6. values =====================================
    def node(n):
        return f"{MODEL}/Node_{n}"

    def put(var, cells, label):
        g = urllib.parse.quote(MODEL, safe="")
        st_, out_ = req("PUT", f"/api/instantiate/values?graph={g}",
                        {"variable": var, "values": cells})
        if st_ != 200:
            fail(label, st_, out_)
        print(f"{label}: {len(out_.get('values', {}))} cell(s)")

    def over_nodes(nlist, value, species=None):
        if species is None:
            return {node(n): value for n in nlist}
        return {f"{node(n)}|{s}": value
                for n in nlist for s in species}

    LEGS = [1, 2, 3, 4, 11, 12, 13, 14]    # original electron legs
    put(f"{LIB}#V_135",
        {f"{MODEL}/Arc_{a}": 1e5 for a in LEGS},
        "kEl legs (S/m-eff) — ideal conductor")
    put(f"{LIB}#V_136",
        {f"{MODEL}/Arc_{a}": 1e-3 for a in LEGS},
        "Rel legs (ohm)")
    put(V_GEL, {node(18): 1.0},
        "Gel wire element conductance (S) — ~1 ohm, so the internal "
        "leg resistance (~1e-5 ohm) never competes")
    put(f"{LIB}#V_42", {                            # kDiffX ionic
        f"{node(n)}|{s}": 1e-9
        for n in [12, 14, 16] for s in [SPA, SPB]}, "kDiffX (m2/s)")
    put(f"{LIB}#V_54", {**over_nodes([12, 14, 16], 1e-4),
                        node(20): 1e-2},            # + heat-leg area
        "Ayz (m2)")
    put(f"{LIB}#V_95", {
        **{f"{node(n)}|{s}": 1e-6
           for n in [11, 15] for s in [SPA, SPB]},
        **{f"{node(13)}|{s}": 1e-4 for s in [SPA, SPB]}},
        "no (mol)")
    put(f"{LIB}#V_6", {
        **{f"{node(n)}|{s}": 1e-6
           for n in [11, 15] for s in [SPA, SPB]},
        **{f"{node(13)}|{s}": 1e-4 for s in [SPA, SPB]}},
        "n IC (mol)")
    put(f"{LIB}#V_130", {
        node(5): 0.0, node(6): 0.0,
        node(3): 0.0, node(8): 0.0}, "qel IC (C)")
    put(f"{LIB}#V_94", {
        **{f"{node(n)}|{s}": 1e-6
           for n in [11, 15] for s in [SPA, SPB]},
        **{f"{node(13)}|{s}": 1e-4 for s in [SPA, SPB]}},
        "dndt state IC (mol)")
    # dqeldt: charge_03 pinned the leg drive cells (galvanostatic).
    # charge_05 drops them — the legs flow freely, the loop closing
    # through the wire.  Only the state ICs (accumulator slots) remain,
    # plus Node_10 now that it is a lumped_conductor.
    put(f"{LIB}#V_131", {node(n): 0.0
                         for n in [5, 6, 3, 8, 10]},
        "dqeldt state IC (C)")
    put(f"{LIB}#V_137", {SPA: 1.0, SPB: -1.0}, "z_el")
    put(f"{LIB}#V_138", {"": 96485.0}, "const_F (C/mol)")
    put(f"{LIB}#V_134", {
        node(11): 2e-5, node(15): 2e-5,
        node(5): 2e-5, node(6): 2e-5,
        node(3): 1e-9, node(8): 1e-9,
        node(10): 1e-9, node(13): 1e-9}, "Cel (F)")
    put(f"{LIB}#V_35", {
        f"{node(11)}|{SPA}": 5e3, f"{node(11)}|{SPB}": -5e3,
        f"{node(15)}|{SPA}": 0.0, f"{node(15)}|{SPB}": 0.0,
        f"{node(13)}|{SPA}": 0.0, f"{node(13)}|{SPB}": 0.0},
        "mu (J/mol) — antisymmetric EMF datum at node_11")
    put(f"{LIB}#V_149", {SPA: 1e-5, SPB: 0.0},
        "k_ct — selective: species A transfers only")
    put(f"{ONT}#V_11", {"": 0.0}, "t")
    put(f"{ONT}#V_21", {"": 0.0}, "to")
    put(f"{ONT}#V_22", {"": 1.0}, "te")

    # ---- environment pins — env_1 ground + env_17 feed; Node_10 no
    # longer an environment (its Ue/mu_el/p_mech pins disappear).
    put(f"{LIB}#V_133", over_nodes([1, 17], 0.0), "Ue env (V)")
    put(f"{LIB}#V_139", {
        f"{node(n)}|{s}": 0.0
        for n in [1, 17] for s in [SPA, SPB]}, "mu_el env")
    put(f"{ONT}#V_34", over_nodes([1, 17], 1e5), "p_mech (Pa)")

    # ---- lumped_conductor / electrolyte seeds -------------------------
    put(f"{LIB}#V_144", over_nodes([3, 8, 10], 0.0), "apel")
    put(f"{LIB}#V_93", {
        f"{node(13)}|{s}": 0.0 for s in [SPA, SPB]}, "r")

    # ---- thermal chain ------------------------------------------------
    put(f"{LIB}#V_50", {node(20): 10.0},
        "kQX heat-transfer coeff — leg conductance kQX*Ayz = 0.1 W/K")
    put(f"{LIB}#V_48", {node(19): 22.5, node(21): 5.0e4},
        "Cp total (J/K) — wire ~50 g metal; room ~50 kg air "
        "(40 m3, rho*cp ~ 1.2e3 J/m3/K)")
    put(f"{LIB}#V_103", {
        node(19): 22.5 * 293.0, node(21): 5.0e4 * 293.0},
        "dHdt state IC = H0 (J) — both lumps start at 293 K")

    # ---- persist ----
    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st} dirty={out.get('dirty', '?')}")
    print("=== charge_05 authored ===")


if __name__ == "__main__":
    main()
