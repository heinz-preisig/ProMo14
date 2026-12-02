#!/usr/bin/env python3
"""charge_07 library — the affinity-driven electrode, surface-entity
architecture (user-ruled 2026-12-02).

Vocabulary, all additive:

    etype_dl_surface  ontology entity type — the electrode surface:
        thin, reaction host, no inventory, no transport.  Per
        interface the double layer becomes a triple:
        dl_metal — dl_surface — dl_elyte.

    nu      [S]  physical, parameter — stoichiometric coefficient of
            each species in THE electrode reaction (one reaction per
            electrode in charge_07 — the Q index is deliberately
            collapsed, see docs/charge-07-design.md; negative for
            reactants, positive for products).  Per-node tables: the
            metal side carries solids rows, the elyte side ion rows.
    Apart   [N]  macroscopic, variable — partial affinity
            contribution of one phase: reduceSum(nu * mu_tilde, S)
            over the node's own species.  All-local indexing; crosses
            to the surface by access arc (signal-token, phi/i
            pattern).
    Afi     [N]  macroscopic, variable — total reaction affinity,
            assembled on the surface:
            Afi := Apart_metal + Apart_elyte + z_e·F·phi
            (electron term — no electron species, ruled).
    xi      [N]  reactions, variable — reaction extent rate; the
            surface is its home.  Signal-token so phase nodes can
            read it back.
    L_aff   [N]  physical, parameter — linear affinity-rate
            coefficient (NET form, house-consistent).

Equations:
    E_Apart     Apart := reduceSum(nu * mu_el, S)     (per phase node)
    E_Afi       Afi := Apart + Apart_peer + z_e·F·phi (surface)
    E_xi_aff    xi := L_aff * Afi                     (surface)
    E_r_nu_xi   r := nu * xi        (alternative on r — species
                production from the shared extent; exact interface
                stoichiometry, the user-ruled coupling)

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

IDX_N = f"{ONT}#idx_node"
IDX_S = f"{ONT}#idx_species"
EQ_GENERIC = f"{ONT}#eqclass_generic"
AX_DET = f"{ONT}#axis_determination_physical"
AX_FUN = f"{ONT}#axis_function_physical"
AX_ROLE = f"{ONT}#axis_role_information"
T_DET_CONST = f"{ONT}#term_determination_constant"
T_DET_VAR = f"{ONT}#term_determination_variable"
T_FUN_COEFF = f"{ONT}#term_function_coefficient"
T_FUN_RXN = f"{ONT}#term_function_reaction"
T_ROLE_PAR = f"{ONT}#term_info_role_parameter"
T_ROLE_OUT = f"{ONT}#term_info_role_output"
TOK_SIG = f"{ONT}#token_signal"

# units frames — measured from the live library (2026-12-02):
#   mu/mu_el  [-2, 2, -1, 1, 0, 0, 0, 0]   r  [-1, 0, 1, 0, 0, 0, 0, 0]
#   z·F·phi exponent-sums exactly onto the mu frame — the assembly
#   is electrochemically consistent by construction.
U_VOLT = [-3, 2, 0, 1, 0, -1, 0, 0]       # eta/phi frame
U_AFFIN = [-2, 2, -1, 1, 0, 0, 0, 0]      # mu frame
U_XI = [-1, 0, 1, 0, 0, 0, 0, 0]          # r frame — nu dimensionless
U_LAFF = [1, -2, 2, -1, 0, 0, 0, 0]       # xi/Afi exponent difference

CLS_PARAM = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_COEFF, AX_ROLE: T_ROLE_PAR}
CLS_RXNVAR = {AX_DET: T_DET_VAR, AX_FUN: T_FUN_RXN, AX_ROLE: T_ROLE_OUT}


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


def eq(frag, lhs_iri, rhs, doc="", network="macroscopic"):
    return {
        "iri": f"{LIB}#{frag}",
        "internal_id": frag,
        "lhs": lhs_iri,
        "rhs": rhs,
        "equation_class": EQ_GENERIC,
        "network": network,
        "doc": doc,
    }


def var(frag, label, doc, *, port, cls, units, equations,
        latex=None, tokens=None, token_vector=None,
        index_structures=None, network="macroscopic"):
    iri = f"{LIB}#{frag}"
    return {
        "iri": iri, "label": label, "network": network,
        "domain_iri": f"{ONT}#domain_{network}", "type": None,
        "units": units,
        "index_structures": index_structures or [IDX_N],
        "internal_id": frag,
        "aliases": ({"latex": latex, "global_ID": iri}
                    if latex else {"global_ID": iri}),
        "doc": doc, "port_variable": port, "frozen": False,
        "tokens": tokens or [], "token_vector": token_vector,
        "value": None, "equations": equations,
        "classifications": cls,
    }


def main():
    gl = urllib.parse.quote(LIB, safe="")
    st, ctx = req("GET", f"/api/equation/context?graph={gl}")
    if st != 200:
        fail("library context", st, ctx)
    live = {v["iri"]: v for v in ctx.get("variables", [])}
    labels = {v.get("label"): v for v in live.values()}

    # Mint unique IDs across the whole run — the live snapshot never
    # refreshes, so track what this run has already handed out.
    _minted = set()

    def mint():
        used = {v["internal_id"] for v in live.values()} | _minted
        nxt = max((int(i[2:]) for i in used
                   if i.startswith("V_") and i[2:].isdigit()),
                  default=0) + 1
        while f"V_{nxt}" in used:
            nxt += 1
        _minted.add(f"V_{nxt}")
        return f"V_{nxt}"

    # cleanup of the 2026-12-02 collision: the first buggy run overwrote
    # Apart_m/Apart_e onto a single V_165 record (Afi).  Delete it when
    # it carries one of our labels so the recreate is clean.
    for v in live.values():
        if v.get("label") in ("Apart_m", "Apart_e", "Afi", "xi_aff",
                              "L_aff", "z_e"):
            vi = urllib.parse.quote(v["iri"], safe="")
            st, out = req("DELETE",
                          f"/api/equation/variables/{vi}?graph={gl}")
            print(f"cleanup {v.get('label')}: {st}")
    st, ctx = req("GET", f"/api/equation/context?graph={gl}")
    live = {v["iri"]: v for v in ctx.get("variables", [])}
    labels = {v.get("label"): v for v in live.values()}

    def ensure_var(label, build):
        if label in labels:
            print(f"{labels[label]['internal_id']} {label}: exists")
            return labels[label]["iri"]
        frag = mint()
        rec = build(frag)
        st, out = req("POST", f"/api/equation/variables?graph={gl}", rec)
        if st not in (200, 201):
            fail(f"{label} POST", st, out)
        print(f"{frag} {label}: POST {st}")
        return rec["iri"]

    V_MUEL = labels.get("chemPot_el", {}).get("iri")
    V_R = labels.get("r", {}).get("iri")
    V_PHI = labels.get("phi", {}).get("iri")
    if not (V_MUEL and V_R and V_PHI):
        fail("prereqs", 0, f"mu_el={V_MUEL} r={V_R} phi={V_PHI}")

    # pass 1 — pure parameters first, so equations referencing them
    # validate when the equation-bearing variables post.
    V_LAFF = ensure_var("L_aff", lambda f: var(
        f, "L_aff",
        "Linear affinity-rate coefficient — the charge-transfer "
        "kinetic coefficient of the affinity law (charge_07).",
        port=False, cls=CLS_PARAM, units=U_LAFF,
        index_structures=[IDX_N], network="physical",
        latex="{L}^{aff}", equations={}))

    V_ZE = ensure_var("z_e", lambda f: var(
        f, "z_e",
        "Electron count of the electrode reaction — the number of "
        "electrons transferred per extent (stoichiometric data, "
        "positive for reduction convention).",
        port=False, cls=CLS_PARAM, units=[0]*8,
        index_structures=[IDX_N], network="physical",
        latex="{z}^{e}", equations={}))

    V_NU = ensure_var("nu", lambda f: var(
        f, "nu",
        "Stoichiometric coefficient of each species in THE electrode "
        "reaction — signed, negative reactant / positive product.  "
        "[S]-indexed per node: the metal side carries solid-species "
        "rows, the elyte side ion rows (charge_07: one reaction per "
        "electrode, the Q index deliberately collapsed — see "
        "docs/charge-07-design.md).  This is the user-ruled "
        "stoichiometry channel: species production derives from the "
        "extent through nu, exactly conserving species across the "
        "interface.",
        port=False, cls=CLS_PARAM, units=[0]*8,
        index_structures=[IDX_S], network="physical",
        latex="{\\nu}", equations={}))

    # Two DISTINCT partial variables — the surface reads both, and
    # identity-binding cannot carry two values of one variable.
    def apart_build(phase):
        def build(f):
            return var(
                f, f"Apart_{phase}",
                f"Partial affinity contribution of the {phase} phase — "
                "reduceSum(nu*mu_el, S) over the node's own species.  "
                "Computed where the inventories live (all-local "
                "indexing); crosses to the surface by access arc — "
                "signal-token only, the phi/i continuity pattern.",
                port=True, cls=CLS_RXNVAR, units=U_AFFIN,
                tokens=[TOK_SIG], token_vector={},
                latex="{A}^{part}_{" + phase + "}",
                equations={
                    f"E_Apart_{phase}": eq(
                        f"E_Apart_{phase}", f"{LIB}#{f}",
                        "reduceSum( ( physical!nu * macroscopic!chemPot_el ), S )",
                        f"{phase}-phase partial affinity — "
                        "stoichiometry-weighted electrochemical "
                        "potential over the node's species "
                        "(charge_07)",
                        network="macroscopic"),
                })
        return build

    V_APART_M = ensure_var("Apart_m", apart_build("m"))
    V_APART_E = ensure_var("Apart_e", apart_build("e"))

    V_AFI = ensure_var("Afi", lambda f: var(
        f, "Afi",
        "Reaction affinity of the electrode reaction — assembled on "
        "the surface from the two phase partials plus the electron "
        "term z_e·F·phi (no electron species, ruled 2026-12-02).  "
        "Afi = 0 is the Nernst equilibrium of the interface; the EMF "
        "emerges from formation data, never authored.",
        port=False, cls=CLS_RXNVAR, units=U_AFFIN,
        tokens=[TOK_SIG], token_vector={},
        latex="{A}",
        equations={}))

    V_XI = ensure_var("xi_aff", lambda f: var(
        f, "xi_aff",
        "Electrode-reaction extent rate — the surface is its home.  "
        "Drives species production on BOTH phase nodes "
        "(r := nu*xi_aff), the exact interface stoichiometry.  "
        "Signal-token: read back over access arcs.",
        port=True, cls=CLS_RXNVAR, units=U_XI, network="reactions",
        tokens=[TOK_SIG], token_vector={},
        latex="{\\xi}",
        equations={
            "E_xi_aff": eq("E_xi_aff", f"{LIB}#{f}",
                           "( physical!L_aff * macroscopic!Afi )",
                           "linear affinity rate law — xi = L·Afi "
                           "(NET form, charge_07; Butler-Volmer "
                           "recordable later)",
                           network="reactions"),
        }))

    # ---- assembly + production equations as alternatives -------------
    # NOTE: there is no GET-by-IRI endpoint — the /context listing
    # carries full variable records including equations; PUT those.
    def merge_eq(var_iri, frag, rhs, doc, network):
        st, ctx2 = req("GET", f"/api/equation/context?graph={gl}")
        if st != 200:
            fail("context refresh", st, ctx2)
        full = next((v for v in ctx2["variables"]
                     if v["iri"] == var_iri), None)
        if full is None:
            fail(f"{var_iri} lookup", 0, "not in context")
        eqs = full.setdefault("equations", {})
        if frag in eqs or any((isinstance(e, dict) and
                               e.get("internal_id") == frag)
                              for e in eqs.values()):
            print(f"{frag}: exists")
            return
        eqs[frag] = eq(frag, var_iri, rhs, doc, network)
        st, out = req("PUT", f"/api/equation/variables/"
                             f"{urllib.parse.quote(var_iri, safe='')}"
                             f"?graph={gl}", full)
        if st != 200:
            fail(f"{frag} PUT", st, out)
        print(f"{frag}: added")

    # Afi assembly on the surface — two distinct partial variables,
    # each arriving over its own access arc; the electron term closes
    # the stoichiometry (z_e·F·phi — sign convention: reduction
    # positive, recorded in the value cells).
    merge_eq(V_AFI, "E_Afi",
             "( ( macroscopic!Apart_m + macroscopic!Apart_e ) + "
             "( ( physical!z_e * physical!const_F ) * macroscopic!phi ) )",
             "affinity assembly — metal partial + electrolyte partial "
             "+ the electron term (no electron species, ruled "
             "2026-12-02); Afi = 0 is the Nernst equilibrium, EMF "
             "emerges from formation data",
             "macroscopic")

    # species production from the shared extent — alternative on r
    merge_eq(V_R, "E_r_nu_xi",
             "( physical!nu * reactions!xi_aff )",
             "species production = stoichiometry × shared extent — "
             "exact interface conservation (charge_07)",
             "reactions")

    # Faradaic current from the extent — alternative on i.  By
    # electroneutrality of the reaction the species-sum Sigma(z·nu)
    # over all participants IS the electron count, so
    # i := z_e·F·xi is the same current the elyte-side z·F·r sum
    # would give — but computed once, on the surface.
    V_I = labels.get("i", {}).get("iri")
    if V_I:
        merge_eq(V_I, "E_iF_xi",
                 "( ( physical!z_e * physical!const_F ) * reactions!xi_aff )",
                 "Faradaic current = electron count × F × extent — "
                 "the surface-home form (charge_07)",
                 "reactions")


if __name__ == "__main__":
    main()
