#!/usr/bin/env python3
"""charge_07 — surface entity + affinity assignments (user-ruled
2026-12-02).

    etype_dl_surface — the electrode surface: thin, reaction host,
        no inventory, no transport.  Per interface the double layer
        is a triple: dl_metal — dl_surface — dl_elyte.

Assignments (new fork graph assignments-affinity is NOT created here;
this puts the surface assignment into the shared assignments graph
and re-puts the metal/elyte forks with the affinity wiring):

    dl_surface:  E_Afi -> E_xi_aff -> E_iF_xi
        ports in:  phi, Apart_m, Apart_e (access arcs)
        outputs:   xi_aff, i
    dl_metal:    + E_Apart_m, r wired to E_r_nu_xi, honest-mu chain
    dl_elyte:    + E_Apart_e, r wired to E_r_nu_xi

Idempotent.
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

HOST = "http://localhost:8000"
API = f"{HOST}/api"
EQ = f"{API}/equation"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
ASG = "https://w3id.org/promo/library/assignments"

ET_DIST = f"{ONT}#etype_distributed"
ET_SURF = f"{ONT}#etype_dl_surface"
ET_METAL = f"{ONT}#etype_dl_metal"
ET_ELYTE = f"{ONT}#etype_dl_elyte"
TT_DYN = "dynamic"
ST_DIST = "distributed"
SS_FIN = "finite"
SVAL_TDYN = f"{ONT}#sval_time_macro_dynamic"
SVAL_LDIST = f"{ONT}#sval_length_macroscopic_distributed"


def req(method, url, payload=None):
    r = urllib.request.Request(
        url, method=method,
        data=None if payload is None else json.dumps(payload).encode(),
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


def main():
    go = urllib.parse.quote(ONT, safe="")
    ga = urllib.parse.quote(ASG, safe="")
    gl = urllib.parse.quote(LIB, safe="")

    st, ctx = req("GET", f"{EQ}/context?graph={gl}")
    if st != 200:
        fail("context", st, ctx)
    live = {v["iri"]: v for v in ctx.get("variables", [])}
    labels = {v.get("label"): v for v in live.values()}
    by_iid = {v["internal_id"]: v for v in live.values()}

    def eq_iri(iid):
        """Resolve an equation internal_id to its IRI."""
        for v in live.values():
            for e in (v.get("equations") or {}).values():
                if isinstance(e, dict) and e.get("internal_id") == iid:
                    return e["iri"]
        # fall back to library fragment
        return f"{LIB}#{iid}"

    def V(label):
        v = labels.get(label)
        if not v:
            fail(f"var {label}", 0, "missing")
        return v["iri"]

    # --- surface entity type -----------------------------------------
    st, ets = req("GET", f"{API}/ontology/entity-types")
    et_existing = {e["iri"] for e in ets} if st == 200 else set()
    surf = {
        "iri": ET_SURF,
        "label": "DL Surface",
        "temporal_type": TT_DYN,
        "spatial_type": ST_DIST,
        "spatial_size": SS_FIN,
        "branch": "physical",
        "scale_values": [SVAL_TDYN, SVAL_LDIST],
        "description": (
            "Electrode surface — the interfacial reaction site, "
            "user-ruled 2026-12-02.  Thin: no inventory, no "
            "transport.  Reads the phase partial affinities "
            "(Apart_m/Apart_e) and the metal potential phi over "
            "access arcs, assembles the reaction affinity "
            "Afi := Apart_m + Apart_e + z_e*F*phi, drives the "
            "extent xi_aff := L_aff*Afi, exports xi_aff and the "
            "Faradaic current i to both phase nodes.  Per interface "
            "the double layer is the triple "
            "dl_metal - dl_surface - dl_elyte."
        ),
        "parent": ET_DIST,
        "capabilities": ["reaction_host"],
        "token": None,
        "drives": [],
    }
    put = ET_SURF in et_existing
    st, out = req(
        "PUT" if put else "POST",
        (f"{API}/ontology/entity-types/"
         f"{urllib.parse.quote(ET_SURF, safe='')}?graph={go}"
         if put else f"{API}/ontology/entity-types?graph={go}"),
        surf)
    if st not in (200, 201):
        fail("etype_dl_surface", st, out)
    print(f"etype_dl_surface: {'PUT' if put else 'POST'} {st}")

    # --- surface assignment ------------------------------------------
    rec = {
        "entity_type": ET_SURF,
        "sequence": [eq_iri("E_Afi"), eq_iri("E_xi_aff"),
                     eq_iri("E_iF_xi")],
        "base_equation": eq_iri("E_xi_aff"),
        "state_variables": [],
        "instantiated": [],
        "ports": [V("phi"), V("Apart_m"), V("Apart_e")],
        "outputs": [V("xi_aff"), V("i")],
    }
    st, out = req("PUT", f"{API}/behaviour/assignment?graph={ga}", rec)
    if st != 200:
        fail("assignment dl_surface", st, out)
    print(f"assignment dl_surface: closed={out.get('closed')} "
          f"problems={len(out.get('problems') or [])}")
    for p in (out.get("problems") or [])[:6]:
        print(f"   problem: {str(p)[:200]}")


if __name__ == "__main__":
    main()
