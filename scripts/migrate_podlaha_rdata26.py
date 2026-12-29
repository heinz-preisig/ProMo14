#!/usr/bin/env python3
"""Podlaha Table IV — R-DATA-26 migration (ruled 2026-12-29, Option B).

Migrates the pre-ruling unit-baked closure interface to the explicit
conversion spelling:

  INPUTS — canonical scalar per-species concentrations cOH/cZn are
  minted in the library (macroscopic network, beside c).  Scaled-input
  variables cOH_cm3/cZn_cm3 are closure-local derived content defined
  by exact conversion equations referencing the canonicals
  (``cOH_cm3 := macroscopic!cOH * conv_mol_cm3``).  The verbatim forms
  are rewritten to consume the scaled inputs; cOH_p4/cZn_p4 retire.

  OUTPUTS — the verbatim forms stay closure-local on scaled output
  variables (renamed ceqZn_cm3/kappa_Scm/rho_gcm3 — they ARE the
  literature-unit quantities).  Canonical outputs get conversion
  equations as foreign alternatives (R-DATA-24): rho already exists
  (library#V_73); kappa (electrolyte conductivity) and ceqZn (zincate
  solubility) are minted in the library's properties network.

  CONVENTION — the closure declares all three input-unit compositions
  (mol/cm3, S/cm, g/cm3) so the consistency report validates every
  spelled conversion against the declaration.

Idempotent per step — safe to re-run; existing content is skipped or
replaced with identical content.  Numeric invariant: the conversion
chain is exact-inverse by construction, so literature values are
unchanged; the script re-evaluates the Python mirror at the paper's
reference points as a sanity printout.

Usage:  python3 scripts/migrate_podlaha_rdata26.py [--dry-run]
"""

import argparse
import ast
import json
import math
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

import transcribe_podlaha_tableIV as literature

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"
CLO = "https://w3id.org/promo/closure-podlaha-tableIV"
SRC = "https://w3id.org/promo/source-podlaha-1994"
LOC = f"{SRC}#tableIV"

RHO_CANON = f"{LIB}#V_73"

UNIT_MOL_CM3 = f"{ONT}#unitcomp_mol_cm3"
UNIT_G_CM3 = f"{ONT}#unitcomp_g_cm3"
UNIT_S_CM = f"{ONT}#unitcomp_S_cm"

U_CONC = [0, -3, 1, 0, 0, 0, 0, 0]
U_DENSITY = [0, -3, 0, 1, 0, 0, 0, 0]
U_COND = [3, -1, 0, -1, 0, 2, 0, 0]

EQ_GENERIC = f"{ONT}#eqclass_generic"


# ---------------------------------------------------------------------------
# API helpers (the transcribe_podlaha_tableIV shape)
# ---------------------------------------------------------------------------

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
    except urllib.error.URLError as e:
        print(f"FATAL: backend unreachable at {BASE}: {e}", file=sys.stderr)
        sys.exit(1)


def fail(tag, st, out):
    print(f"FAIL {tag}: {st} {str(out)[:900]}", file=sys.stderr)
    sys.exit(1)


def q(iri):
    return urllib.parse.quote(iri, safe="")


# ---------------------------------------------------------------------------
# Numeric mirror sanity (the transcribe script's coefficient table)
# ---------------------------------------------------------------------------

CEQ_T = [2.1e-3, 9.0e-3]
CEQ_POLY = [
    [1.0e-6],
    [-2.1e-4, 9.75e-2, 1.25],
    [1.0e-4, 3.0e-2, 5.0],
]


def poly(coeffs, c):
    return sum(ci * c ** p for p, ci in enumerate(coeffs))


def ceq_sharp(c):
    if c <= CEQ_T[0]:
        return poly(CEQ_POLY[0], c)
    if c < CEQ_T[1]:
        return poly(CEQ_POLY[1], c)
    return poly(CEQ_POLY[2], c)


def sanity_printout():
    """Print the conversion-chain invariant at reference points.

    Feeding SI concentration c (mol/m3): the scaled input is
    c·1e-6 mol/cm3 — numerically identical to the literature
    concentration; the form evaluates verbatim; the output conversion
    multiplies by inv(1e-6) returning SI.  The chain is exact-inverse,
    so the numbers below are the paper's values, unchanged."""
    print("numeric sanity — conversion chain is exact-inverse:")
    for c_cm3 in (2.1e-3, 7.0e-3, 1.0e-2):
        c_si = c_cm3 * 1e6                     # canonical SI mol/m3
        scaled = c_si * 1e-6                   # cOH_cm3 := cOH * conv
        ceq_cm3 = ceq_sharp(scaled)            # verbatim form
        ceq_si = ceq_cm3 * 1e6                 # inv(conv_mol_cm3) = 1e6
        print(f"  cOH={c_cm3:.2e} mol/cm3 ({c_si:.3g} mol/m3) -> "
              f"ceqZn={ceq_cm3:.4e} mol/cm3 = {ceq_si:.4g} mol/m3 "
              f"(literature value preserved)")


# ---------------------------------------------------------------------------
# Migration steps
# ---------------------------------------------------------------------------

def get_context(graph):
    st, ctx = req("GET", f"/api/equation/context?graph={q(graph)}")
    if st != 200:
        fail(f"context {graph}", st, ctx)
    return ctx


def var_record(iri, label, network, domain_iri, doc, cls, units,
               equations=None, aliases=None):
    return {
        "iri": iri, "label": label, "network": network,
        "domain_iri": domain_iri, "type": None,
        "units": units, "index_structures": [],
        "internal_id": iri.rsplit("#", 1)[-1],
        "aliases": aliases or ({"global_ID": iri} if iri else {}),
        "doc": doc,
        "port_variable": False, "frozen": False,
        "tokens": [], "token_vector": None,
        "value": None, "equations": equations or {},
        "classifications": cls,
    }


def repair_indices(snapshot_path):
    labels = {"cOH_cm3", "cZn_cm3", "ceqZn_cm3", "ceqZn_sharp_cm3",
              "kappa_Scm", "kappa_sharp_Scm", "rho_gcm3"}
    canonical = {"cOH", "cZn", "kappa", "ceqZn"}
    local = [v for v in get_context(CLO)["variables"]
             if v["label"] in labels and v["iri"].startswith(CLO + "#")]
    library = [v for v in get_context(LIB)["variables"]
               if v["label"] in canonical and v["iri"].startswith(LIB + "#")]
    expected = [f"{ONT}#idx_node"]
    path = pathlib.Path(snapshot_path)
    if path.exists():
        snapshot = json.loads(path.read_text())
        if snapshot.get("closure") != CLO:
            raise RuntimeError("Recovery snapshot belongs to another closure")
        local, library = snapshot["local"], snapshot["library"]
    elif len(local) != 7 or len(library) != 4:
        return
    elif all(v["index_structures"] == expected for v in local + library):
        return
    else:
        snapshot = {"closure": CLO, "local": local, "library": library}
        with path.open("x") as stream:
            json.dump(snapshot, stream, indent=2)
    current = get_context(CLO)["variables"]
    targets = [v for v in current if v["label"] in labels | canonical]
    replayed = [v for v in current if v["iri"].startswith(CLO + "#") and v["label"] in labels]
    if (len(targets) == 11 and all(v["index_structures"] == expected for v in targets)
            and len(replayed) == 7 and all(v["equations"] for v in replayed)):
        return
    print(f"Recovery snapshot: {path}")
    for var in current:
        if var["label"] not in labels | canonical | {"rho"}:
            continue
        for eq in var["equations"].values():
            if not eq["iri"].startswith(CLO + "#"):
                continue
            st, out = req("DELETE", "/api/equation/equations/" + q(eq["iri"])
                          + "?graph=" + q(CLO))
            if st != 200:
                fail("detach " + eq["iri"], st, out)
    for graph, records in ((LIB, library), (CLO, local)):
        for var in records:
            body = dict(var)
            body.pop("type", None)
            body["equations"] = {}
            body["index_structures"] = expected
            st, out = req("PUT", "/api/equation/variables/" + q(var["iri"])
                          + "?graph=" + q(graph), body)
            if st != 200:
                fail("index repair " + var["label"], st, out)
    for var in local:
        body = dict(var)
        body.pop("type", None)
        body["index_structures"] = expected
        st, out = req("PUT", "/api/equation/variables/" + q(var["iri"])
                      + "?graph=" + q(CLO), body)
        if st != 200:
            fail("replay " + var["label"], st, out)
    print("Replayed local chain with per-node indices; identities preserved")


def numeric_validation():
    variables = get_context(CLO)["variables"]
    local = {v["label"]: v for v in variables if v["iri"].startswith(CLO + "#")}
    canonical = {v["label"]: v for v in variables if v["iri"].startswith(LIB + "#")}
    equations = {}
    for label, var in {**local, **canonical}.items():
        owned = [e for e in var["equations"].values() if e["iri"].startswith(CLO + "#")]
        if owned:
            if len(owned) != 1:
                raise AssertionError(f"Multiple closure equations on {label}")
            source = re.sub(r"[A-Za-z_][A-Za-z_0-9]*!", "", owned[0]["rhs"])
            equations[label] = ast.parse(source, mode="eval").body
    st, data = req("GET", "/api/data/quantities?graph=" + q("https://w3id.org/promo/data-podlaha-tableIV"))
    if st != 200:
        fail("coefficient values", st, data)
    constants = {v["label"]: float(v["value"]) for v in variables if v.get("value") is not None}
    for record in data["quantities"]:
        constants[record["label"]] = float(record["values"][""])
    for label, expected in (("conv_mol_cm3", 1e-6), ("conv_S_cm", 0.01),
                            ("conv_g_cm3", 0.001)):
        assert constants[label] == expected, (label, constants[label])
    def evaluate(node, values):
        if isinstance(node, ast.Name):
            if node.id not in values:
                values[node.id] = evaluate(equations[node.id], values)
            return values[node.id]
        if isinstance(node, ast.BinOp):
            a, b = evaluate(node.left, values), evaluate(node.right, values)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            args = [evaluate(a, values) for a in node.args]
            return {"inv": lambda x: 1 / x, "neg": lambda x: -x,
                    "exp": math.exp, "cos": math.cos,
                    "piecewise": lambda x, a, b: a if x < 0 else b}[node.func.id](*args)
        raise ValueError(ast.dump(node))
    concentrations = [1e-4, 7e-3, 1e-2, 1.2e-2]
    for threshold in sorted(set(literature.CEQ_T + literature.KAPPA_T)):
        concentrations.extend([threshold * (1 - 1e-9), threshold * (1 + 1e-9)])
    checked = 0
    for c in concentrations:
        for z in (0.0, 5e-4, 1e-3):
            values = {**constants, "cOH": c * 1e6, "cZn": z * 1e6}
            ceq = literature.smooth_piecewise(
                [lambda x, i=i: literature.ceq_branch(i, x) for i in range(3)],
                literature.CEQ_T, [t * literature.BLEND_FRACTION for t in literature.CEQ_T], c)
            kappa = literature.smooth_piecewise(
                [lambda x, i=i: literature.kappa_branch(i, x) for i in range(4)],
                literature.KAPPA_T, [t * literature.BLEND_FRACTION for t in literature.KAPPA_T], c)
            rc = literature.RHO_COEFF
            rho = rc["c0"] + rc["oh1"] * c + rc["oh2"] * c*c + rc["zn1"] * z + rc["zn2"] * z*z
            expected = {"ceqZn_sharp_cm3": literature.ceq_sharp(c),
                        "kappa_sharp_Scm": literature.kappa_sharp(c),
                        "ceqZn_cm3": ceq, "kappa_Scm": kappa, "rho_gcm3": rho,
                        "ceqZn": ceq * 1e6, "kappa": kappa * 100, "rho": rho * 1000}
            for label, want in expected.items():
                got = evaluate(ast.Name(id=label), values)
                assert math.isclose(got, want, rel_tol=1e-12, abs_tol=1e-12), (label, c, z, got, want)
                checked += 1
    print(f"Numeric verification: {checked} stored-expression comparisons passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--repair-snapshot", default="/tmp/promo-podlaha-rdata26-repair.json")
    args = parser.parse_args()

    if args.dry_run:
        print("\ndry-run — no mutations")
        return

    if args.verify_only:
        numeric_validation()
        return

    repair_indices(args.repair_snapshot)
    gl = q(CLO)
    lib_q = q(LIB)

    # --- preconditions ---
    st, cat = req("GET", "/api/catalogue")
    if st != 200 or not any(x.get("iri") == CLO for x in cat.get("lines", [])):
        fail("precondition: closure artefact exists", st, cat)

    clo_ctx = get_context(CLO)
    clo_vars = {v["label"]: v for v in clo_ctx.get("variables", [])}
    lib_ctx = get_context(LIB)
    lib_vars = {v["label"]: v for v in lib_ctx.get("variables", [])}
    # reusable classification templates from existing library content
    cls_c = dict(lib_vars["c"]["classifications"])       # concentration
    cls_rho = dict(lib_vars["rho"]["classifications"])   # property

    # --- step 1: usesLibrary pin -------------------------------------
    line = next(x for x in cat["lines"] if x["iri"] == CLO)
    if LIB not in (line.get("usesLibrary") or []):
        st, out = req("PUT", "/api/catalogue/pins",
                      {"iri": CLO, "usesLibrary": [LIB]})
        if st != 200:
            fail("usesLibrary pin", st, out)
        print("pin: usesLibrary added")
    else:
        print("pin: usesLibrary already present")

    # --- step 2: canonical library variables --------------------------
    def ensure_library_var(label, network, domain_frag, units, cls, doc):
        if label in lib_vars:
            existing = lib_vars[label]
            # repair: the migration's canonicals are [N]-indexed
            # per-node quantities — the closure chain propagates the
            # node index; scalar creation was the first-pass mistake.
            if (label in ("cOH", "cZn", "kappa", "ceqZn")
                    and not existing.get("index_structures")):
                body = dict(existing)
                body.pop("type", None)
                body["index_structures"] = [f"{ONT}#idx_node"]
                st, out = req(
                    "PUT",
                    f"/api/equation/variables/{q(existing['iri'])}"
                    f"?graph={lib_q}", body)
                if st != 200:
                    fail(f"library {label} index repair", st, out)
                print(f"library {label}: index_structures repaired to [N]")
            else:
                print(f"library {label}: exists — skipped")
            return existing["iri"]
        iri = None
        # internal id minting is server-side; the write path ignores
        # client ids for fresh content, so the IRI is provisional —
        # read back by label afterwards.
        rec = var_record(
            "", label, network,
            f"{ONT}#{domain_frag}", doc, cls, units)
        rec["index_structures"] = [f"{ONT}#idx_node"]
        st, out = req("POST", f"/api/equation/variables?graph={lib_q}", rec)
        if st not in (200, 201):
            fail(f"library {label} POST", st, out)
        iri = out.get("iri", rec["iri"])
        print(f"library {label}: created {iri}")
        return iri

    iri_coh = ensure_library_var(
        "cOH", "macroscopic", "domain_macroscopic", U_CONC, cls_c,
        "Hydroxide concentration C_OH- — canonical scalar per-species "
        "concentration (R-DATA-26 Option B, ruled 2026-12-29): the "
        "canonical referent for electrolyte closures.  Species-index "
        "unification is deferred with the species/index layer.")
    iri_czn = ensure_library_var(
        "cZn", "macroscopic", "domain_macroscopic", U_CONC, cls_c,
        "Zincate concentration C_Zn(OH)4-- — canonical scalar "
        "per-species concentration (R-DATA-26 Option B).  The salt-"
        "convention species the literature writes concentrations in.")
    iri_kappa = ensure_library_var(
        "kappa", "properties", "domain_properties", U_COND, cls_rho,
        "Electrolyte conductivity — canonical quantity.  Closure "
        "alternatives attach as foreign equations (R-DATA-24); the "
        "Podlaha line supplies the sigmoid-smoothed Table IV form.")
    iri_ceqzn = ensure_library_var(
        "ceqZn", "properties", "domain_properties", U_CONC, cls_rho,
        "Zincate solubility (equilibrium zincate concentration) — "
        "canonical quantity shared by every solubility closure "
        "(Podlaha Table IV, Kriegsmann revised form).")

    # --- step 3: scaled inputs with conversion equations --------------
    def ensure_scaled_input(label, canonical_network_ref, doc):
        if label in clo_vars:
            print(f"{label}: exists — skipped")
            return
        frag = f"V_new_{label}"
        efrag = f"E_new_{label}"
        equation = {
            "iri": f"{CLO}#{efrag}", "internal_id": efrag,
            "lhs": f"{CLO}#{frag}",
            "rhs": f"( {canonical_network_ref} * conv_mol_cm3 )",
            "equation_class": EQ_GENERIC, "network": "physical",
            "doc": doc,
        }
        cls_input = dict(clo_vars.get("cOH_p4", {}).get("classifications")
                         or cls_c)
        rec = var_record(
            "", label, "physical",
            f"{ONT}#domain_physical", doc, cls_input, U_CONC)
        rec["index_structures"] = [f"{ONT}#idx_node"]
        st, out = req("POST", f"/api/equation/variables?graph={gl}", rec)
        if st not in (200, 201):
            fail(f"{label} POST", st, out)
        equation["iri"] = ""
        equation["lhs"] = out["iri"]
        out["equations"] = {"conversion": equation}
        st, out = req("PUT", f"/api/equation/variables/{q(out['iri'])}?graph={gl}", out)
        if st != 200:
            fail(f"{label} conversion PUT", st, out)
        print(f"{label}: created with conversion equation")

    ensure_scaled_input(
        "cOH_cm3", "macroscopic!cOH",
        "Scaled input — C_OH- in mol/cm3 for the literature-verbatim "
        "forms.  Exact conversion equation referencing canonical "
        "macroscopic!cOH (R-DATA-26): derived closure content, never a "
        "copy.")
    ensure_scaled_input(
        "cZn_cm3", "macroscopic!cZn",
        "Scaled input — C_zincate in mol/cm3 for the literature-"
        "verbatim forms.  Exact conversion equation referencing "
        "canonical macroscopic!cZn (R-DATA-26).")

    # --- step 4: rewrite + relabel the verbatim forms -----------------
    RENAMES = {
        "ceqZn_sharp_p4": "ceqZn_sharp_cm3",
        "ceqZn_p4": "ceqZn_cm3",
        "kappa_sharp_p4": "kappa_sharp_Scm",
        "kappa_p4": "kappa_Scm",
        "rho_p4": "rho_gcm3",
    }

    def rewrite_rhs(text):
        return (text or "").replace("cOH_p4", "cOH_cm3") \
                           .replace("cZn_p4", "cZn_cm3")

    for old, new in RENAMES.items():
        rec = clo_vars.get(old)
        if rec is None:
            print(f"{old}: absent — already migrated or missing, skipped")
            continue
        body = dict(rec)
        body.pop("type", None)  # read-only echo, not a VariableRecord field
        body["label"] = new
        body["index_structures"] = [f"{ONT}#idx_node"]
        body["doc"] = (rec.get("doc") or "") + \
            "  [R-DATA-26 migration 2026-12-29: consumes the scaled " \
            "inputs cOH_cm3/cZn_cm3; the variable IS the literature-" \
            "unit quantity — canonical conversion is spelled in the " \
            "foreign-alternative conversion equations.]"
        eqs = {}
        for eid, eq in (rec.get("equations") or {}).items():
            eq2 = dict(eq)
            eq2["rhs"] = rewrite_rhs(eq2.get("rhs"))
            eqs[eid] = eq2
        body["equations"] = eqs
        iri_enc = q(rec["iri"])
        st, out = req("PUT",
                      f"/api/equation/variables/{iri_enc}?graph={gl}", body)
        if st != 200:
            fail(f"{old} PUT", st, out)
        print(f"{old} -> {new}: rewritten + relabelled")

    # --- step 5: output conversion alternatives (foreign, R-DATA-24) --
    def ensure_alternative(variable_iri, rhs, doc):
        current = next(v for v in get_context(CLO)["variables"] if v["iri"] == variable_iri)
        existing = [e for e in current["equations"].values() if e["iri"].startswith(CLO + "#")]
        if existing:
            if len(existing) != 1:
                raise RuntimeError("Multiple closure alternatives on " + variable_iri)
            print(f"alternative on {current['label']}: exists — skipped")
            return
        st, out = req("POST", f"/api/equation/alternatives?graph={gl}", {
            "variable": variable_iri, "rhs": rhs,
            "network": "physical", "doc": doc,
        })
        if st not in (200, 201):
            fail(f"alternative on {variable_iri}", st, out)
        print(f"alternative on {variable_iri.rsplit('#', 1)[-1]}: "
              f"{out.get('internal_id')}")

    ensure_alternative(
        iri_ceqzn, "( ceqZn_cm3 * inv(conv_mol_cm3) )",
        "Zincate solubility, DEPLOYED smooth Podlaha Table IV form with "
        "the output conversion spelled explicitly: the verbatim form "
        "computes mol/cm3, the exact inverse conversion yields "
        "canonical SI (R-DATA-26).  Provenance parent: "
        "ceqZn_sharp_cm3 (R-DATA-18).")
    ensure_alternative(
        iri_kappa, "( kappa_Scm * inv(conv_S_cm) )",
        "Electrolyte conductivity, DEPLOYED smooth Podlaha Table IV "
        "form with the output conversion spelled explicitly — verbatim "
        "S/cm, canonical SI through inv(conv_S_cm) (R-DATA-26).")
    ensure_alternative(
        RHO_CANON, "( rho_gcm3 * inv(conv_g_cm3) )",
        "Electrolyte density, Podlaha Table IV polynomial with the "
        "output conversion spelled explicitly — verbatim g/cm3, "
        "canonical SI through inv(conv_g_cm3) (R-DATA-26).")

    # --- step 6: retire the pre-ruling interface variables ------------
    for old in ("cOH_p4", "cZn_p4"):
        rec = clo_vars.get(old)
        if rec is None:
            print(f"{old}: already retired")
            continue
        st, out = req("DELETE",
                      f"/api/equation/variables/{q(rec['iri'])}?graph={gl}")
        if st != 200:
            fail(f"{old} DELETE", st, out)
        print(f"{old}: retired")

    # --- step 7: declare the input-unit convention --------------------
    st, out = req("PUT", f"/api/data/unit-conventions?graph={gl}", {
        "unitConventions": [UNIT_MOL_CM3, UNIT_G_CM3, UNIT_S_CM]})
    if st != 200:
        fail("unit-conventions declaration", st, out)
    print("convention declared: mol/cm3, g/cm3, S/cm")

    # --- step 8: verification ------------------------------------------
    st, rep = req("GET", f"/api/equation/consistency?graph={gl}")
    if st != 200:
        fail("consistency report", st, rep)
    print("\nconsistency summary:", rep["summary"])
    rows = rep.get("unit_conventions", [])
    if rows:
        print("unit_conventions rows (UNEXPECTED — investigate):")
        for r in rows:
            print(" ", r.get("severity"), r.get("code"),
                  str(r.get("message"))[:120])
    else:
        print("unit_conventions: clean — every spelled conversion is "
              "declared and well-formed")
    if rows:
        fail("unit conventions", 422, rows)
    errors = [r for r in rep["equations"] if r["status"] == "error"]
    if errors:
        print("ERROR rows:")
        for r in errors:
            print(" ", r["label"], [f["code"] for f in r["findings"]])
        print("\nNOT saving the store — fix the errors first",
              file=sys.stderr)
        sys.exit(1)

    numeric_validation()
    for label in ("cOH", "cZn", "kappa", "ceqZn", "rho", "cOH_cm3", "cZn_cm3",
                  "ceqZn_cm3", "ceqZn_sharp_cm3", "kappa_Scm", "kappa_sharp_Scm", "rho_gcm3"):
        var = next(v for v in get_context(CLO)["variables"] if v["label"] == label)
        if var["index_structures"] != [f"{ONT}#idx_node"]:
            fail("node index " + label, 422, var["index_structures"])
    for var in get_context(CLO)["variables"]:
        if var["iri"].startswith(CLO + "#") and not var["label"].startswith("p4c_"):
            records = [var["iri"]] + [e["iri"] for e in var["equations"].values()]
        else:
            records = [e["iri"] for e in var["equations"].values() if e["iri"].startswith(CLO + "#")]
        for iri in records:
            st, out = req("PUT", f"/api/provenance/links?graph={gl}", {"record": iri, "locations": [LOC]})
            if st != 200:
                fail("provenance " + iri, st, out)

    # --- step 9: save ---------------------------------------------------
    st, out = req("POST", "/api/ontology/save")
    if st != 200:
        fail("store save", st, out)
    print("\nstore saved — migration complete")


if __name__ == "__main__":
    main()
