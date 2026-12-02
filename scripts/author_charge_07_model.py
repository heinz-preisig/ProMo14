#!/usr/bin/env python3
"""charge_07 — assignments-affinity fork, model-charge-7 triple
surgery, and affinity values.

Conventions (worked out 2026-12-02, docs/charge-07-design.md):

  de Donder affinity A = -sum(nu mu_tilde).  With Apart defined as
  the PLUS-sum over a node's species, the correct assembly is

      Afi := -(Apart_m + Apart_e) + z_e*F*phi

  where z_e is the SIGNED electron stoichiometry of the electrode
  reaction written in the discharge direction (+1 anode oxidation
  M -> A + e, -1 cathode reduction X + A + e -> MX).  At open
  circuit both interfaces equilibrate and the terminal voltage
  emerges: V = (mu_X + mu_M - mu_MX)/F — the ion and electron terms
  cancel, the cell reaction is M + X -> MX.

  Formation data (J/mol-ish, corpus coherent units): mu_M = mu_X = 0,
  mu_MX = -145000  ->  EMF ~ 1.5 V.  mu_A arbitrary (-10000).
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
ASG_SRC = "https://w3id.org/promo/library/assignments-halfcell"
ASG_AF = "https://w3id.org/promo/library/assignments-affinity"
SPECIES = "https://w3id.org/promo/species"
MODEL_SRC = "https://w3id.org/promo/model-charge-6"
MODEL = "https://w3id.org/promo/model-charge-7"
M = MODEL

ET_METAL = f"{ONT}#etype_dl_metal"
ET_ELYTE = f"{ONT}#etype_dl_elyte"
ET_SURF = f"{ONT}#etype_dl_surface"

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


def main():
    gl = urllib.parse.quote(LIB, safe="")
    ga = urllib.parse.quote(ASG_AF, safe="")

    st, ctx = req("GET", f"/api/equation/context?graph={gl}")
    if st != 200:
        fail("context", st, ctx)
    live = {v["iri"]: v for v in ctx.get("variables", [])}
    labels = {v.get("label"): v for v in live.values()}

    def V(label):
        return labels[label]["iri"]

    def eq_iri(iid):
        for v in live.values():
            for e in (v.get("equations") or {}).values():
                if isinstance(e, dict) and e.get("internal_id") == iid:
                    return e["iri"]
        return f"{LIB}#{iid}"

    # species IRIs by label
    st, sp = req("GET", f"/api/species/species?graph="
                        f"{urllib.parse.quote(SPECIES, safe='')}")
    comp = {c.get("label"): c["iri"] for c in sp["components"]}
    print("species:", sorted(comp))

    # ============ 1. E_Afi sign fix — de Donder minus ==================
    afi = labels["Afi"]
    rec = dict(afi)
    eqs = dict(rec.get("equations") or {})
    target = None
    for ek, e in eqs.items():
        if isinstance(e, dict) and e.get("internal_id") == "E_Afi":
            target = ek
    if target:
        rhs = eqs[target].get("rhs", "")
        fixed = ("( ( physical!z_e * physical!const_F ) * macroscopic!phi )"
                 " - ( macroscopic!Apart_m + macroscopic!Apart_e )")
        if rhs != fixed:
            eqs[target] = dict(eqs[target], rhs=fixed,
                               doc="affinity assembly — de Donder "
                                   "A = -sum(nu mu_tilde): MINUS the "
                                   "phase partials plus the signed "
                                   "electron term z_e*F*phi "
                                   "(charge_07, 2026-12-02)")
            rec["equations"] = eqs
            st, out = req("PUT", f"/api/equation/variables/"
                                 f"{urllib.parse.quote(afi['iri'], safe='')}"
                                 f"?graph={gl}", rec)
            print("E_Afi sign fix:", st)
        else:
            print("E_Afi: sign already correct")

    # ============ 2. assignments-affinity fork =========================
    st, cat = req("GET", "/api/catalogue")
    existing = {a["iri"] for a in cat.get("lines", [])}
    if ASG_AF not in existing:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": ASG_AF, "type": "Assignment",
            "label": "assignments — affinity/surface variant",
            "uses": [ONT], "uses_library": [LIB]})
        if st not in (200, 201):
            fail("asg artefact", st, out)
        print("created", ASG_AF)

    st, asgs = req("GET", f"/api/behaviour/assignments?graph="
                          f"{urllib.parse.quote(ASG_SRC, safe='')}")
    if st != 200:
        fail("assignments GET", st, asgs)

    # also pull the surface assignment from the BASE assignments graph
    st, base_asgs = req("GET", f"/api/behaviour/assignments?graph="
                               f"{urllib.parse.quote('https://w3id.org/promo/library/assignments', safe='')}")
    surf_a = next((a for a in base_asgs
                   if a["entity_type"] == ET_SURF), None)
    if surf_a:
        asgs = list(asgs) + [surf_a]

    # variable IRIs
    V_XI = V("xi_aff"); V_NU = V("nu"); V_CP0 = V("chemPot0")
    V_APM = V("Apart_m"); V_APE = V("Apart_e")
    V_PHI = V("phi"); V_I = V("i"); V_MUEL = V("chemPot_el")
    V_UE = labels.get("Ue", {}).get("iri")
    V_FE = None
    for lab in ("fe",):
        if lab in labels:
            V_FE = labels[lab]["iri"]
    V_DNDT = labels.get("dndt", {}).get("iri")
    V_DQELDT = labels.get("dqeldt", {}).get("iri")

    E = eq_iri
    for a in asgs:
        sel = {k: a[k] for k in
               ("entity_type", "sequence", "base_equation",
                "state_variables", "instantiated", "ports", "outputs")}
        et = a["entity_type"]
        if et == ET_METAL:
            # add the solid-species inventory chain: n integral,
            # honest-mu, partial affinity, extent-driven production
            seq = [E("E_51"), E("E_chi_mix"), E("E_mu_ideal"),
                   E("E_mu_el"), E("E_Apart_m")]
            seq += list(a["sequence"])          # charge chain + dqel
            seq += [E("E_r_nu_xi"), E("E_50")]
            sel["sequence"] = seq
            st_vars = list(a["state_variables"])
            if V_DNDT and V_DNDT not in st_vars:
                st_vars.append(V_DNDT)
            sel["state_variables"] = st_vars
            inst = list(a["instantiated"])
            for vv in (V_NU, V_CP0):
                if vv not in inst:
                    inst.append(vv)
            sel["instantiated"] = inst
            ports = list(a["ports"])
            if V_XI not in ports:
                ports.append(V_XI)
            sel["ports"] = ports
            outs = list(a["outputs"])
            if V_APM not in outs:
                outs.append(V_APM)
            sel["outputs"] = outs
        elif et == ET_ELYTE:
            # drop the eta/linear-rate chain — the surface owns the
            # kinetics now; add partial affinity + extent production
            drop = {E("E_eta"), E("E_r_ct_halfcell"), E("E_iF")}
            seq = []
            for e in a["sequence"]:
                if e in drop:
                    continue
                if e == E("E_40"):
                    # insert affinity chain before the transport sums
                    seq += [E("E_Apart_e"), E("E_r_nu_xi")]
                seq.append(e)
            sel["sequence"] = seq
            inst = [x for x in a["instantiated"]]
            if V_NU not in inst:
                inst.append(V_NU)
            sel["instantiated"] = inst
            ports = [p for p in a["ports"] if p != V_PHI]
            if V_XI not in ports:
                ports.append(V_XI)
            sel["ports"] = ports
            outs = [o for o in a["outputs"] if o != V_I]
            if V_APE not in outs:
                outs.append(V_APE)
            sel["outputs"] = outs
        st, out = req("PUT", f"/api/behaviour/assignment?graph={ga}", sel)
        tag = et.rsplit("#", 1)[-1]
        if st != 200:
            fail(f"asg {tag}", st, out)
        print(f"asg {tag}: closed={out.get('closed')} "
              f"problems={len(out.get('problems') or [])}")
        for p in (out.get("problems") or [])[:4]:
            print(f"   problem: {str(p)[:220]}")

    # ============ 3. model-charge-7 — triple surgery ===================
    if MODEL not in existing:
        st, out = req("POST", "/api/catalogue/new", {
            "iri": MODEL, "type": "Model",
            "label": "charge_07 — affinity surface battery",
            "uses": [ONT], "uses_library": [LIB],
            "uses_assignment": [ASG_AF], "uses_species": [SPECIES]})
        if st not in (200, 201):
            fail("model artefact", st, out)
        print("created", MODEL)

    st, doc = req("GET", f"/api/modeller/model?graph="
                         f"{urllib.parse.quote(MODEL_SRC, safe='')}")
    if st != 200:
        fail("model GET", st, doc)
    doc = json.loads(json.dumps(doc).replace(MODEL_SRC, MODEL))

    ALLOC_AN = f"{SPECIES}/Allocation_anode_solids"
    ALLOC_CA = f"{SPECIES}/Allocation_cathode_solids"
    R_AN = next((r["iri"] for r in sp["reactions"]
                 if r.get("label") == "R_an"), None)
    R_CA = next((r["iri"] for r in sp["reactions"]
                 if r.get("label") == "R_ca"), None)

    # --- rewire: find the metal/elyte nodes by type+label -------------
    def nid(suffix):
        for n in doc["nodes"]:
            if n["iri"].endswith(suffix):
                return n
        return None

    m_an = nid("/Node_5")    # DL-metal −  (anode in discharge)
    m_ca = nid("/Node_6")    # DL-metal +
    e_an = nid("/Node_11")   # DL-elyte −
    e_ca = nid("/Node_15")   # DL-elyte +

    # drop the direct pair reference arcs Arc_5, Arc_10
    doc["arcs"] = [a for a in doc["arcs"]
                   if not (a["iri"].endswith("/Arc_5") or
                           a["iri"].endswith("/Arc_10"))]

    # surface nodes
    if not nid("/Node_22"):
        doc["nodes"].append({
            "iri": f"{M}/Node_22", "entityType": ET_SURF,
            "label": "DL-surface −", "speciesAllocation": None,
            "reactions": [R_AN] if R_AN else [], "fixes": [],
            "alignedComponent": None})
    if not nid("/Node_23"):
        doc["nodes"].append({
            "iri": f"{M}/Node_23", "entityType": ET_SURF,
            "label": "DL-surface +", "speciesAllocation": None,
            "reactions": [R_CA] if R_CA else [], "fixes": [],
            "alignedComponent": None})

    # electrode solids allocations
    m_an["speciesAllocation"] = ALLOC_AN
    m_ca["speciesAllocation"] = ALLOC_CA

    # access arcs — reference type, direction-blind per the builder
    existing_arcs = {a["iri"] for a in doc["arcs"]}
    def add_arc(num, src, tgt):
        iri = f"{M}/Arc_{num}"
        if iri in existing_arcs:
            return
        doc["arcs"].append({
            "iri": iri, "sourceIri": src, "targetIri": tgt,
            "arcType": "https://w3id.org/promo#ArcType/reference",
            "referenceFrom": None, "referenceTo": None,
            "permeable": None})

    add_arc(22, m_an["iri"], f"{M}/Node_22")
    add_arc(23, e_an["iri"], f"{M}/Node_22")
    add_arc(24, m_ca["iri"], f"{M}/Node_23")
    add_arc(25, e_ca["iri"], f"{M}/Node_23")

    gmod = urllib.parse.quote(MODEL, safe="")
    st, out = req("PUT", f"/api/modeller/model?graph={gmod}", doc)
    if st != 200:
        fail("model PUT", st, out)
    print(f"model-charge-7 PUT ({len(doc.get('nodes', []))} nodes, "
          f"{len(doc.get('arcs', []))} arcs)")

    # ============ 4. values ============================================
    def put(var, cells, label):
        st, out = req("PUT", f"/api/instantiate/values?graph={gmod}",
                      {"variable": var, "values": cells})
        if st != 200:
            fail(label, st, out)
        print(f"{label}: {len(out.get('values', {}))} cell(s)")

    SPM = comp["M"]; SPX = comp["X"]; SPMX = comp["MX"]

    # stoichiometry — signed, discharge direction forward
    put(V_NU, {
        f"{node(5)}|{SPM}": -1.0,      # anode: M consumed
        f"{node(11)}|{SPA}": +1.0,     # anode: A released
        f"{node(6)}|{SPX}": -1.0,      # cathode: X consumed
        f"{node(6)}|{SPMX}": +1.0,     # cathode: MX formed
        f"{node(15)}|{SPA}": -1.0,     # cathode: A absorbed
    }, "nu tables")

    # electron stoichiometry on the surfaces
    put(V("z_e"), {node(22): +1.0, node(23): -1.0}, "z_e")

    # kinetics
    put(V("L_aff"), {node(22): 5e-12, node(23): 5e-12}, "L_aff")

    # formation chemical potentials — the EMF source
    put(V_CP0, {
        f"{node(5)}|{SPM}": 0.0,
        f"{node(6)}|{SPX}": 0.0,
        f"{node(6)}|{SPMX}": -145000.0,
        f"{node(11)}|{SPA}": -10000.0,
        f"{node(15)}|{SPA}": -10000.0,
        f"{node(11)}|{SPB}": 0.0,
        f"{node(15)}|{SPB}": 0.0,
    }, "chemPot0 formation")

    # solid inventories — charged state
    put(f"{LIB}#V_94", {
        f"{node(5)}|{SPM}": 1e-2,
        f"{node(6)}|{SPX}": 1e-2,
        f"{node(6)}|{SPMX}": 1e-4,
    }, "dndt solid ICs")

    # persist
    st, out = req("POST", "/api/ontology/save")
    print(f"save: {st}")
    print("=== charge_07 affinity model authored ===")


if __name__ == "__main__":
    main()
