#!/usr/bin/env python3
"""charge_04 — charge-transfer variant of charge_03.

Same 17-node topology and boundary channel as charge_03; the only
difference is the ``dl_elyte`` assignment: the linearised single-step
law ``r := k_ct * eta`` (E_101) is replaced by the textbook
two-step charge-transfer micro-mechanism on a per-species adsorbed
intermediate:

    adsorption      r_ads = k_ads * Σ_S(theta_max - theta)
                            (Langmuir shared-site-pool form;
                            ``1 - Σθ`` is not a legal spelling —
                            ± never broadcasts a scalar, so the
                            site capacity theta_max is explicit)
    desorption      r_des = k_des * theta
    electron transf. r    = (k_et * theta) * eta   (user-ruled linear
                                                  law, now coverage-
                                                  modulated — E_101's
                                                  alternative)
    coverage state  dtheta = r_ads - r_des - r
                    theta  = Integral(dtheta)

    i   = Σ_S z_el·F·r          (unchanged — E_99 / E_iF)
    dndt = anc + and + r        (unchanged — E_50, the species
                                 balance's reaction term IS the ET
                                 step's product rate)

``theta[N,S]`` is the per-species surface coverage (fraction of the
reaction-plane sites committed to species s); the shared free-site
pool ``reduceSum(theta_max - theta, S)`` couples all species at the
site pool, ``theta_max[N,S]`` being the saturation capacity
(physically 1 — the Langmuir monolayer).  Species selectivity lives
entirely in the ``k_ads``/``k_et`` vectors: species with zero
coefficients keep ``theta_s = 0`` and contribute nothing to ``i``.

The variant lives on an artefact fork — ``library/assignments-ct``
carries all seven assignments verbatim except ``dl_elyte`` (extended
sequence, second state var ``dtheta``) — and ``model-charge-4`` pins
it via ``usesAssignment``.  ``library`` gains eight new variables
(theta/dtheta/r_ads/r_des + theta_max + three k coefficients) and
one alternative equation on ``r``; nothing authored earlier changes.

Idempotent — safe to re-run.
"""
import json
import sys
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
ASG = "https://w3id.org/promo/library/assignments"
ASG_CT = "https://w3id.org/promo/library/assignments-ct"
SPECIES = "https://w3id.org/promo/species"
MODEL_SRC = "https://w3id.org/promo/model-charge-3"
MODEL = "https://w3id.org/promo/model-charge-4"

# --- existing vars / equations ---------------------------------------
V_R = f"{LIB}#V_93"          # r        [N,S] reactions
V_DNDT = f"{LIB}#V_94"       # dndt     [N,S] reactions
V_KCT = f"{LIB}#V_149"       # k_ct     [S]   — drops out of the variant
E_101 = f"{LIB}#E_101"       # r := k_ct*eta — replaced by E_r_ct_ads
ET_ELYTE = f"{ONT}#etype_dl_elyte"

# --- tokens / indices / axis terms ------------------------------------
IDX_N = f"{ONT}#idx_node"
IDX_S = f"{ONT}#idx_species"
NS = [IDX_N, IDX_S]
AX_DET = f"{ONT}#axis_determination_physical"
AX_FUN = f"{ONT}#axis_function_physical"
AX_ROLE = f"{ONT}#axis_role_information"
T_DET_VAR = f"{ONT}#term_determination_variable"
T_DET_CONST = f"{ONT}#term_determination_constant"
T_FUN_STATE = f"{ONT}#term_function_state"
T_FUN_REACTION = f"{ONT}#term_function_reaction"
T_FUN_COEFF = f"{ONT}#term_function_coefficient"
T_ROLE_PAR = f"{ONT}#term_info_role_parameter"
EQ_GENERIC = f"{ONT}#eqclass_generic"

CLS_STATE = {AX_DET: T_DET_VAR, AX_FUN: T_FUN_STATE}
CLS_RXN = {AX_DET: T_DET_VAR, AX_FUN: T_FUN_REACTION}
CLS_PARAM = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_COEFF,
             AX_ROLE: T_ROLE_PAR}

# units: (time, length, amount, mass, temperature, current, light, nil)
U_RATE = [-1, 0, 1, 0, 0, 0, 0, 0]     # mol/s  — r, r_ads, k_ads
U_INV_T = [-1, 0, 0, 0, 0, 0, 0, 0]    # 1/s    — dtheta
U_DIM = [0, 0, 0, 0, 0, 0, 0, 0]       # —      — theta
U_KET = [2, -2, 1, -1, 0, 1, 0, 0]     # r/(theta*eta)


def req(method, url, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method,
                               headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r) as resp:
            body = resp.read()
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def eq(frag, lhs_iri, rhs, doc="", network="reactions"):
    return {
        "iri": f"{LIB}#{frag}",
        "internal_id": frag,
        "lhs": lhs_iri,
        "rhs": rhs,
        "equation_class": EQ_GENERIC,
        "network": network,
        "doc": doc,
    }


def var(frag, label, doc, *, cls, units, equations, network,
        index_structures, latex=None):
    iri = f"{LIB}#{frag}"
    return {
        "iri": iri,
        "label": label,
        "network": network,
        "domain_iri": f"{ONT}#domain_{network}",
        "type": None,
        "units": units,
        "index_structures": index_structures,
        "internal_id": frag,
        "aliases": ({"latex": latex, "global_ID": iri}
                    if latex else {"global_ID": iri}),
        "doc": doc,
        "port_variable": False,
        "frozen": False,
        "tokens": [],
        "token_vector": None,
        "value": None,
        "equations": equations,
        "classifications": cls,
    }


def put_var(rec, existing):
    iri = rec["iri"]
    g = urllib.parse.quote(LIB, safe="")
    if iri in existing:
        st, out = req("PUT",
                      f"{BASE}/api/equation/variables/"
                      f"{urllib.parse.quote(iri, safe='')}?graph={g}", rec)
        tag = "PUT"
    else:
        st, out = req("POST", f"{BASE}/api/equation/variables?graph={g}",
                      rec)
        tag = "POST"
    if st not in (200, 201):
        print(f"FAIL {tag} {rec['label']}: {st} {str(out)[:400]}",
              file=sys.stderr)
        sys.exit(1)
    print(f"{iri.split('#')[-1]} {rec['label']}: {tag} {st}")


def main():
    gl = urllib.parse.quote(LIB, safe="")

    st, ctx = req("GET",
                  f"{BASE}/api/equation/context?graph={gl}")
    if st != 200:
        print(f"FAIL context: {st}", file=sys.stderr)
        sys.exit(1)
    live = {v["iri"]: v for v in ctx.get("variables", [])}

    # --- resolve ids: reuse an existing var of the same network+label
    # (idempotent re-runs); otherwise mint max+1 (low ids are recycled
    # deleted vars). -----------------------------------------------------
    NETS = {"theta": "reactions", "dtheta": "reactions",
            "r_ads": "reactions", "r_des": "reactions",
            "k_ads": "physical", "k_des": "physical",
            "k_et": "physical", "theta_max": "physical"}
    used = {v["internal_id"] for v in live.values()}
    nxt = max(
        (int(iid[2:]) for iid in used
         if iid.startswith("V_") and iid[2:].isdigit()),
        default=0) + 1
    ids = {}
    for name in ("theta", "dtheta", "r_ads", "r_des",
                 "k_ads", "k_des", "k_et", "theta_max"):
        found = next((v["internal_id"] for v in live.values()
                      if v["label"] == name
                      and v["network"] == NETS[name]), None)
        if found:
            ids[name] = found
            continue
        while f"V_{nxt}" in used:
            nxt += 1
        ids[name] = f"V_{nxt}"
        nxt += 1
    V_THETA = f"{LIB}#{ids['theta']}"
    V_DTHETA = f"{LIB}#{ids['dtheta']}"
    V_RADS = f"{LIB}#{ids['r_ads']}"
    V_RDES = f"{LIB}#{ids['r_des']}"
    V_KADS = f"{LIB}#{ids['k_ads']}"
    V_KDES = f"{LIB}#{ids['k_des']}"
    V_KET = f"{LIB}#{ids['k_et']}"
    V_THMAX = f"{LIB}#{ids['theta_max']}"

    NEW_VARS = [
        var(ids["theta"], "theta",
            "Surface coverage — per-species fraction of reaction-plane "
            "sites committed to species s (textbook adsorption->ET "
            "charge-transfer mechanism, charge_04 variant).  theta_s = "
            "Integral(dtheta_s); the shared free-site pool "
            "reduceSum(theta_max - theta, S) couples all species.",
            cls=CLS_STATE, units=U_DIM, network="reactions",
            index_structures=NS, latex="{\\theta}",
            equations={
                "E_theta": eq("E_theta", V_THETA,
                              "Integral( dtheta :: universe!t in "
                              "[ universe!to, universe!t ] )",
                              "coverage integrates its balance — "
                              "state feedback through the adsorbate "
                              "layer"),
            }),
        var(ids["dtheta"], "dtheta",
            "Coverage balance — per-species adsorbate rate: "
            "sites fill by adsorption, drain by desorption and by "
            "electron transfer (ionisation into solution).",
            cls=CLS_STATE, units=U_INV_T, network="reactions",
            index_structures=NS, latex="{d\\theta}/dt",
            equations={
                "E_dtheta": eq("E_dtheta", V_DTHETA,
                               "( ( r_ads - r_des ) - r )",
                               "dtheta = r_ads - r_des - r_et "
                               "(r is the ET step's product rate)"),
            }),
        var(ids["r_ads"], "r_ads",
            "Adsorption rate — per-species site filling, proportional "
            "to the shared free-site pool "
            "reduceSum(theta_max - theta, S): every species competes "
            "for the same reaction-plane sites (Langmuir shared-pool "
            "form; theta_max is the site saturation capacity, "
            "physically 1).",
            cls=CLS_RXN, units=U_RATE, network="reactions",
            index_structures=NS, latex="{r}^{ads}",
            equations={
                "E_r_ads": eq("E_r_ads", V_RADS,
                              "( physical!k_ads * reduceSum( "
                              "( physical!theta_max - theta ) , "
                              "S ) )",
                              "adsorption ∝ shared free-site pool"),
            }),
        var(ids["r_des"], "r_des",
            "Desorption rate — per-species site draining, proportional "
            "to coverage.",
            cls=CLS_RXN, units=U_RATE, network="reactions",
            index_structures=NS, latex="{r}^{des}",
            equations={
                "E_r_des": eq("E_r_des", V_RDES,
                              "( physical!k_des * theta )",
                              "desorption ∝ coverage"),
            }),
        var(ids["k_ads"], "k_ads",
            "Adsorption coefficient — per-species site-filling rate "
            "constant (species selectivity dial: zero coefficient → "
            "theta_s stays 0 and the species carries no current).",
            cls=CLS_PARAM, units=U_RATE, network="physical",
            index_structures=[IDX_S], latex="{k}^{ads}",
            equations={}),
        var(ids["k_des"], "k_des",
            "Desorption coefficient — per-species site-draining rate "
            "constant.",
            cls=CLS_PARAM, units=U_RATE, network="physical",
            index_structures=[IDX_S], latex="{k}^{des}",
            equations={}),
        var(ids["theta_max"], "theta_max",
            "Site saturation capacity — total reaction-plane sites "
            "available to species s (physically 1 for the Langmuir "
            "monolayer; keeps the free-site pool "
            "reduceSum(theta_max - theta, S) structurally explicit).",
            cls=CLS_PARAM, units=U_DIM, network="physical",
            index_structures=NS, latex="{\\theta}^{max}",
            equations={}),
        var(ids["k_et"], "k_et",
            "Electron-transfer coefficient — per-species rate "
            "constant of the coverage-modulated linear law "
            "r := k_et*theta*eta (replaces k_ct in the charge_04 "
            "variant).",
            cls=CLS_PARAM, units=U_KET, network="physical",
            index_structures=[IDX_S], latex="{k}^{et}",
            equations={}),
    ]

    for rec in NEW_VARS:
        put_var(rec, live)

    # Second pass: the new equations reference one another
    # (theta <-> dtheta, dtheta -> r_ads/r_des -> theta) so no single
    # ordering resolves every reference at POST time; a swallowed
    # VarError leaves stale rhs/empty incidence.  PUT re-derives now
    # that all vars exist.
    for rec in NEW_VARS:
        if rec["equations"]:
            put_var(rec, live | {r["iri"]: r for r in NEW_VARS})

    # --- alternative rate law on r (E_101 alternative) ------------------
    if V_R not in live:
        print("FAIL r missing from library ctx", file=sys.stderr)
        sys.exit(1)
    rec_r = dict(live[V_R])
    eqs = rec_r.setdefault("equations", {})
    if "E_r_ct_ads" not in {e.get("internal_id") for e in eqs.values()}:
        eqs["E_r_ct_ads"] = eq(
            "E_r_ct_ads", V_R,
            "( ( physical!k_et * theta ) * macroscopic!eta )",
            "ET-step rate — coverage-modulated linear charge-transfer "
            "law (charge_04 alternative to E_101's k_ct*eta)")
    st, out = req("PUT",
                  f"{BASE}/api/equation/variables/"
                  f"{urllib.parse.quote(V_R, safe='')}?graph={gl}",
                  rec_r)
    if st != 200:
        print(f"FAIL r alt-eq: {st} {str(out)[:400]}", file=sys.stderr)
        sys.exit(1)
    print(f"V_93 r: +E_r_ct_ads alternative")

    # --- artefact line: assignments fork ---------------------------------
    st, cat = req("GET", f"{BASE}/api/catalogue")
    existing = {a["iri"] for a in cat.get("lines", [])}
    if ASG_CT not in existing:
        st, out = req("POST", f"{BASE}/api/catalogue/new", {
            "iri": ASG_CT, "type": "Assignment",
            "label": "assignments — charge-transfer variant",
            "uses": [ONT], "uses_library": [LIB]})
        if st not in (200, 201):
            print(f"FAIL asg artefact: {st} {str(out)[:300]}",
                  file=sys.stderr)
            sys.exit(1)
        print("created", ASG_CT)

    st, asgs = req("GET",
                   f"{BASE}/api/behaviour/assignments?graph="
                   f"{urllib.parse.quote(ASG, safe='')}")
    if st != 200:
        print(f"FAIL assignments: {st}", file=sys.stderr)
        sys.exit(1)

    gct = urllib.parse.quote(ASG_CT, safe="")
    for a in asgs:
        sel = {k: a[k] for k in
               ("entity_type", "sequence", "base_equation",
                "state_variables", "instantiated", "ports", "outputs")}
        if a["entity_type"] == ET_ELYTE:
            seq = []
            for e in a["sequence"]:
                if e.rsplit("#", 1)[-1] in ("E_r_ct", "E_101"):
                    seq += [f"{LIB}#E_theta", f"{LIB}#E_r_ads",
                            f"{LIB}#E_r_des", f"{LIB}#E_r_ct_ads",
                            f"{LIB}#E_dtheta"]
                else:
                    seq.append(e)
            sel["sequence"] = seq
            sel["state_variables"] = (a["state_variables"]
                                      + [V_DTHETA])
            sel["instantiated"] = [v for v in a["instantiated"]
                                   if v != V_KCT] + [V_KADS, V_KDES,
                                                    V_KET, V_THMAX]
        st, out = req("PUT",
                      f"{BASE}/api/behaviour/assignment?graph={gct}",
                      sel)
        if st != 200:
            print(f"FAIL asg {a['entity_type'].split('#')[-1]}: "
                  f"{st} {str(out)[:400]}", file=sys.stderr)
            sys.exit(1)
        tag = " *" if a["entity_type"] == ET_ELYTE else ""
        print(f"asg {a['entity_type'].split('#')[-1]}: "
              f"closed={out.get('closed')} "
              f"problems={len(out.get('problems') or [])}{tag}")
        for p in (out.get("problems") or []):
            print(f"   problem: {p}")

    # --- model fork -------------------------------------------------------
    if MODEL not in existing:
        st, out = req("POST", f"{BASE}/api/catalogue/new", {
            "iri": MODEL, "type": "Model",
            "label": "charge_04 ct-adsorption variant",
            "uses": [ONT], "uses_library": [LIB],
            "uses_assignment": [ASG_CT], "uses_species": [SPECIES]})
        if st not in (200, 201):
            print(f"FAIL model artefact: {st} {str(out)[:300]}",
                  file=sys.stderr)
            sys.exit(1)
        print("created", MODEL)

    st, doc = req("GET",
                  f"{BASE}/api/modeller/model?graph="
                  f"{urllib.parse.quote(MODEL_SRC, safe='')}")
    if st != 200:
        print(f"FAIL model doc: {st}", file=sys.stderr)
        sys.exit(1)
    doc = json.loads(json.dumps(doc).replace(MODEL_SRC, MODEL))
    st, out = req("PUT",
                  f"{BASE}/api/modeller/model?graph="
                  f"{urllib.parse.quote(MODEL, safe='')}", doc)
    if st != 200:
        print(f"FAIL model PUT: {st} {str(out)[:300]}", file=sys.stderr)
        sys.exit(1)
    print(f"model-charge-4 PUT "
          f"({len(doc.get('nodes', []))} nodes)")


if __name__ == "__main__":
    main()
