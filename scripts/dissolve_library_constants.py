#!/usr/bin/env python3
"""Library-constant dissolution — the foundation already carries the
SI-2019 layer (ruled 2026-12-18, constants taxonomy).

The library grew its own constant layer before the foundation seed
existed: V_82 (Boltz), V_83 (Avo), V_84 (R, with E_44), V_138
(const_F, with E_85), V_141 (const_e, the only valued one).  The
ontology foundation now carries the same constants under the SAME
LABELS with the same values — so the library copies are pure shadows
violating the taxonomy: defining-exact constants are foundation
content, derived-exact are equations there.

Resolution is label-based, nearest-scope-first: every victim equation
re-resolves to the foundation constant automatically once the shadow
is gone.  The obstacle is mechanical — stored incidence lists block
shadow deletion (409).  The dissolution therefore:

  1. captures every victim equation's full record;
  2. deletes the victim equations (their content is preserved here
     and re-authored in step 4 — nothing is lost);
  3. deletes the five shadows (their own defining equations E_44/E_85
     die with them; the ontology's E_91/E_92 already carry the
     derived-exact definitions);
  4. re-authors the victim equations with IDENTICAL rhs text —
     label resolution now lands on the foundation constants and the
     recompile regenerates honest incidence lists.

Idempotent — safe to re-run (a re-run finds no shadows and no victims
in shadow-referencing state).

Usage:  python3 scripts/dissolve_library_constants.py [--dry-run]
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
LIB = "https://w3id.org/promo/library"

SHADOWS = {
    "Boltz": "V_82",
    "Avo": "V_83",
    "R": "V_84",
    "const_F": "V_138",
    "const_e": "V_141",
}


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
    print(f"FAIL {tag}: {st} {str(out)[:800]}", file=sys.stderr)
    sys.exit(1)


def quote(iri):
    return urllib.parse.quote(iri, safe="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    shadow_iris = {f"{LIB}#{frag}" for frag in SHADOWS.values()}

    # --- scan every artefact for own-equations incident on shadows ---
    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue", st, cat)
    victims = []   # (eq_home_graph, variable record, key, equation)
    seen = set()
    for line in cat.get("lines", []):
        home = line["iri"]
        gl = quote(home)
        st, ctx = req("GET", f"/api/equation/context?graph={gl}")
        if st != 200:
            continue
        for v in ctx.get("variables", []):
            for key, e in (v.get("equations") or {}).items():
                if e.get("iri") in seen:
                    continue
                inc = set(e.get("incidence_list") or [])
                if inc & shadow_iris:
                    eq_graph = str(e.get("iri", "")).split("#", 1)[0]
                    victims.append((eq_graph, v, key, e))
                    seen.add(e.get("iri"))
    victims = [x for x in victims
               if x[1]["iri"] not in shadow_iris]
    print(f"{len(victims)} victim equations reference shadow constants")
    for eq_graph, v, key, e in victims:
        print(f"  [{eq_graph.split('/')[-1]}] {v.get('label')}/{key}: "
              f"{(e.get('rhs') or '')[:70]}")
    if args.dry_run:
        return

    # --- 1./2. capture + delete victim equations ---
    captured = []
    for eq_graph, v, key, e in victims:
        captured.append({
            "eq_graph": eq_graph,
            "eq_iri": e["iri"],
            "var_iri": v["iri"],
            "var_graph": v["iri"].split("#", 1)[0],
            "internal_id": e.get("internal_id"),
            "rhs": e.get("rhs"),
            "equation_class": e.get("equation_class"),
            "network": e.get("network", "physical"),
            "doc": e.get("doc", ""),
            "lhs": e.get("lhs"),
        })
        gl = quote(eq_graph)
        st, out = req("DELETE",
                      f"/api/equation/equations/{quote(e['iri'])}"
                      f"?graph={gl}")
        if st not in (200, 404):
            fail(f"delete victim equation {e['iri']}", st, out)
    print(f"{len(captured)} victim equations captured + deleted")

    # --- 3. delete the five shadows — fixpoint loop: the shadows'
    #        own defining equations reference each other (E_44 uses
    #        Avo/Boltz, E_85 uses Avo/const_e), so R/const_F must die
    #        before their operands; iterating avoids encoding the
    #        dependency order by hand ---
    deleted = 0
    gl_lib = quote(LIB)
    remaining = list(SHADOWS.items())
    while remaining:
        progress = False
        for label, frag in list(remaining):
            st, out = req(
                "DELETE",
                f"/api/equation/variables/{quote(f'{LIB}#{frag}')}"
                f"?graph={gl_lib}")
            if st in (200, 404):
                if st == 200:
                    deleted += 1
                remaining.remove((label, frag))
                progress = True
            elif st == 409:
                continue   # a sibling shadow's equation still references it
            else:
                fail(f"delete shadow {label}", st, out)
        if not progress:
            fail("shadow delete fixpoint", 409,
                 "blocked: " + ", ".join(l for l, _ in remaining))
    print(f"{deleted} shadow constants deleted from the library")

    # --- 4. re-author victim equations verbatim ---
    restored = 0
    for c in captured:
        if c["var_graph"] == c["eq_graph"]:
            # home-owned equation: re-PUT the variable carrying only its
            # home-graph equations plus the restored one.
            gl = quote(c["var_graph"])
            st, ctx = req("GET", f"/api/equation/context?graph={gl}")
            if st != 200:
                fail("re-read context", st, ctx)
            var = next((x for x in ctx.get("variables", [])
                        if x["iri"] == c["var_iri"]), None)
            if var is None:
                fail("variable lookup", 404, c["var_iri"])
            eqs = {}
            for k2, e2 in (var.get("equations") or {}).items():
                if not str(e2.get("iri", "")).startswith(
                        c["var_graph"] + "#"):
                    continue
                eqs[k2] = {
                    "iri": e2["iri"],
                    "internal_id": e2.get("internal_id"),
                    "lhs": e2.get("lhs"),
                    "rhs": e2.get("rhs"),
                    "equation_class": e2.get("equation_class"),
                    "network": e2.get("network", "physical"),
                    "doc": e2.get("doc", ""),
                }
            eqs[c["internal_id"]] = {
                "iri": c["eq_iri"],
                "internal_id": c["internal_id"],
                "lhs": c["lhs"],
                "rhs": c["rhs"],
                "equation_class": c["equation_class"],
                "network": c["network"],
                "doc": c["doc"],
            }
            rec = {
                "iri": var["iri"],
                "internal_id": var.get("internal_id"),
                "label": var["label"],
                "doc": var.get("doc", ""),
                "network": var.get("network", "physical"),
                "units": var.get("units"),
                "index_structures": var.get("index_structures") or [],
                "classifications": var.get("classifications") or {},
                "equations": eqs,
                # structural fields ride verbatim — the PUT is replace
                # semantics and referenced variables lock them, so
                # omitting any of these 409s the restore.
                "aliases": var.get("aliases") or {},
                "port_variable": var.get("port_variable", False),
                "tokens": var.get("tokens") or [],
                "type": var.get("type"),
                "domain_iri": var.get("domain_iri"),
            }
            if var.get("token_vector") is not None:
                rec["token_vector"] = var["token_vector"]
            if var.get("value") is not None:
                rec["value"] = var["value"]
            st, out = req(
                "PUT",
                f"/api/equation/variables/{quote(var['iri'])}"
                f"?graph={gl}", rec)
            if st != 200:
                fail(f"restore {var.get('label')}", st, out)
        else:
            # foreign alternative: the alternatives write path in the
            # equation's owning graph (replace-per-internal_id).
            gl = quote(c["eq_graph"])
            st, out = req("POST",
                          f"/api/equation/alternatives?graph={gl}", {
                              "variable": c["var_iri"],
                              "internal_id": c["internal_id"],
                              "rhs": c["rhs"],
                              "equation_class": c["equation_class"],
                              "network": c["network"],
                              "doc": c["doc"],
                          })
            if st not in (200, 201):
                fail(f"restore alternative {c['eq_iri']}", st, out)
        restored += 1
    print(f"{restored} victim equations re-authored — incidence now "
          "lands on the foundation constants")

    print("\nDissolution complete — remember to save the store "
          "(POST /api/ontology/save or ./dev.sh save)")


if __name__ == "__main__":
    main()
