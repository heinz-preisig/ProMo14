#!/usr/bin/env python3
"""Podlaha Table IV transcription — first closure-line content
(R-DATA-12/15/17/18, §26).

Transcribes the verified ternary-system correlations (docs/aa-cell-data.md,
visually verified 2026-12-03 against print) into a dedicated ``Closure``
artefact line:

  - zincate solubility  Ceq_Zn(OH)4--(C_OH-)   — 3 regimes
  - solution conductivity  kappa(C_OH-)         — 4 regimes
  - density  rho(C_OH-, C_zincate)              — single-regime polynomial

Two forms per piecewise correlation, per R-DATA-18:

  - the SHARP transcription (``*_sharp_p4``) — literature-faithful
    ``piecewise(cond, below, above)`` nesting, endpoint strictness as
    printed (sign-keyed selection resolves equality measure-zero
    differences; documented, not hidden);
  - the DEPLOYED smooth form — sigmoid blends
    ``w·above + (1−w)·below`` in ordinary algebra, blend location and
    width as constant-class data.  The smooth forms carry the plain
    labels (``ceqZn_p4``, ``kappa_p4``): they are what models consume.

Curation diagnostics (zero-jump, monotonicity/overshoot — the
curation-time numeric checks of R-DATA-18/19) run on the pure-Python
mirror of the same coefficient table and print a report; ``--check``
exits nonzero when a diagnostic fails so the script doubles as the
regression gate.

NOT transcribed (documented deferral): the activity-coefficient block
(ln gamma, f_i, ionic strength).  It is single-regime content exercising
no new machinery, and its faithful spelling needs the species/index
layer (I = ½Σ z_i²m_i over the ion set — a modelling decision, not a
transcription fact).  First consumer drives.

Units caveat: the correlations are fitted in mol/cm³ (concentration),
g/cm³ (density) and S/cm (conductivity) — the 8-vector records the
dimension only; the cm-scaling is baked into the fitted coefficients
and documented per variable.

Idempotent — safe to re-run (existing labels are skipped).

Usage:  python3 scripts/transcribe_podlaha_tableIV.py [--dry-run] [--check]
"""

import argparse
import json
import math
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
CLO = "https://w3id.org/promo/closure-podlaha-tableIV"
SRC = "https://w3id.org/promo/source-podlaha-1994"
LOC = f"{SRC}#tableIV"

EQ_GENERIC = f"{ONT}#eqclass_generic"
AX_DET = f"{ONT}#axis_determination_physical"
AX_FUN = f"{ONT}#axis_function_physical"
AX_ROLE = f"{ONT}#axis_role_information"
T_DET_CONST = f"{ONT}#term_determination_constant"
T_DET_VAR = f"{ONT}#term_determination_variable"
T_FUN_COEFF = f"{ONT}#term_function_coefficient"
T_FUN_PARAM = f"{ONT}#term_function_parameter"
T_ROLE_PAR = f"{ONT}#term_info_role_parameter"
T_ROLE_OUT = f"{ONT}#term_info_role_output"

# units vectors — [time, length, amount, mass, temperature, current, light, nil]
DIMLESS = [0] * 8
U_CONC = [0, -3, 1, 0, 0, 0, 0, 0]        # mol/cm3 as fitted (see caveat)
U_DENSITY = [0, -3, 0, 1, 0, 0, 0, 0]     # g/cm3 as fitted
U_COND = [3, -1, 0, -1, 0, 2, 0, 0]       # S/cm as fitted

CLS_CONST = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_COEFF, AX_ROLE: T_ROLE_PAR}
CLS_PARAM = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_PARAM, AX_ROLE: T_ROLE_PAR}
CLS_VAR = {AX_DET: T_DET_VAR, AX_ROLE: T_ROLE_OUT}

# ---------------------------------------------------------------------------
# The coefficient table — single source of truth for BOTH the symbolic
# transcription and the numeric diagnostics.  Polynomial branches are
# c0 + c1·C + c2·C² in mol/cm³; the conductivity cos branch is custom.
# ---------------------------------------------------------------------------

# zincate solubility, 3 regimes in C_OH (mol/cm3)
CEQ_T = [2.1e-3, 9.0e-3]          # regime thresholds
CEQ_POLY = [
    [1.0e-6],                     # below t1 — constant solubility
    [-2.1e-4, 9.75e-2, 1.25],     # intermediate
    [1.0e-4, 3.0e-2, 5.0],        # high
]

# conductivity, 4 regimes in C_OH (mol/cm3)
KAPPA_T = [1.5e-3, 3.7e-3, 9.0e-3]
KAPPA_LIN = [                     # shifted-linear branches: a + m·(C − c0)
    (0.03655, 195.34, 1.513e-4),  # below t1
    (0.3, 134.10, 1.5e-3),        # t1..t2
]
KAPPA_COS = (0.6572, 0.00645, 0.0105)   # amp·cos[(π/2)·((C − mid)/halfwidth)]
KAPPA_HIGH = (0.61, 57.805, 0.009)      # a − m·(C − c0), above t3

# density polynomial in (C_OH, C_zincate), g/cm3
RHO_COEFF = {
    "c0": 1.0, "oh1": 46.70, "oh2": -625.90,
    "zn1": 128.475, "zn2": -401.68,
}

# Sigmoid blend widths — initial curation choice: 1% of threshold,
# two decades below the tightest regime spacing (2.2e-3), so blends
# never overlap.  Data, not structure: re-curation edits values only.
BLEND_FRACTION = 0.01


# ---------------------------------------------------------------------------
# Numeric mirrors for the diagnostics
# ---------------------------------------------------------------------------

def poly(coeffs, c):
    return sum(ci * c ** p for p, ci in enumerate(coeffs))


def ceq_sharp(c):
    if c <= CEQ_T[0]:
        return poly(CEQ_POLY[0], c)
    if c < CEQ_T[1]:
        return poly(CEQ_POLY[1], c)
    return poly(CEQ_POLY[2], c)


def ceq_branch(i, c):
    return poly(CEQ_POLY[i], c)


def kappa_cos(c):
    amp, mid, hw = KAPPA_COS
    return amp * math.cos((math.pi / 2) * ((c - mid) / hw))


def kappa_sharp(c):
    a, m, c0 = KAPPA_LIN[0]
    if c <= KAPPA_T[0]:
        return a + m * (c - c0)
    a, m, c0 = KAPPA_LIN[1]
    if c < KAPPA_T[1]:
        return a + m * (c - c0)
    if c < KAPPA_T[2]:
        return kappa_cos(c)
    a, m, c0 = KAPPA_HIGH
    return a - m * (c - c0)


def kappa_branch(i, c):
    if i == 0:
        a, m, c0 = KAPPA_LIN[0]
        return a + m * (c - c0)
    if i == 1:
        a, m, c0 = KAPPA_LIN[1]
        return a + m * (c - c0)
    if i == 2:
        return kappa_cos(c)
    a, m, c0 = KAPPA_HIGH
    return a - m * (c - c0)


def sigmoid(c, t, s):
    z = (c - t) / s
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def smooth_piecewise(branches, thresholds, widths, c):
    """Nested sigmoid blend mirroring the sharp nesting structure."""
    def layer(i):
        if i == len(branches) - 1:
            return branches[i](c)
        w = sigmoid(c, thresholds[i], widths[i])
        return (1.0 - w) * branches[i](c) + w * layer(i + 1)
    return layer(0)


# ---------------------------------------------------------------------------
# Diagnostics — zero-jump (R-EQ-18/R-DATA-18) + monotonicity/overshoot
# ---------------------------------------------------------------------------

def diagnostics():
    """Run the curation diagnostics on both piecewise correlations.

    Returns (report_lines, failures)."""
    out = []
    failures = []
    widths_ceq = [BLEND_FRACTION * t for t in CEQ_T]
    widths_kappa = [BLEND_FRACTION * t for t in KAPPA_T]

    def zero_jump(name, branch, thresholds):
        """The mandatory continuity diagnostic (R-EQ-18) — reported on
        the SHARP branches as a literature fact.  The deployed smooth
        form is continuous by construction; the jump sizes inform the
        blend-width curation."""
        for i, t in enumerate(thresholds):
            lo = branch(i, t)
            hi = branch(i + 1, t)
            jump = hi - lo
            scale = max(abs(lo), abs(hi), 1e-30)
            rel = abs(jump) / scale
            crossing = "inverted crossing" if (
                (lo - hi) * (branch(i, t * 0.9) - branch(i + 1, t * 0.9))
                < 0) else ""
            out.append(f"  {name} @ C={t:g}: below={lo:.6g} above={hi:.6g} "
                       f"jump={jump:+.3g} ({rel:.2%} of scale) {crossing}")

    def scan(name, branch, sharp, thresholds, widths, lo_c, hi_c, n=4000):
        """Deviation + monotonicity scan over the validity range.

        A sigmoid blend is a convex combination of the branches, so
        pointwise overshoot beyond the branch envelope is impossible by
        construction — the meaningful curation measures are: how far
        the deployed form departs from the literature values, whether
        it converges back outside the transition windows, and whether
        blending introduces spurious non-monotonicity (possible when
        the branches cross inversely at a threshold)."""
        ceqb = [lambda c, i=i: branch(i, c)
                for i in range(len(thresholds) + 1)]
        smooth = lambda c: smooth_piecewise(ceqb, thresholds, widths, c)
        scale = max(abs(sharp(lo_c + (hi_c - lo_c) * k / n))
                    for k in range(n + 1)) or 1e-30
        max_dev = max_rel = 0.0
        where = lo_c
        tail_bad = None
        prev_sh = prev_sm = None
        sh_sign = sm_sign = 0
        sh_turns = sm_turns = 0
        for k in range(n + 1):
            c = lo_c + (hi_c - lo_c) * k / n
            sh = sharp(c)
            sm = smooth(c)
            dev = abs(sm - sh)
            rel = dev / max(abs(sh), 1e-30)
            if dev > max_dev:
                max_dev, max_rel, where = dev, rel, c
            # tail convergence: outside ±5 widths of every threshold.
            # Gated on SCALE-relative deviation (dev / max|sharp| over
            # the scan), not pointwise-relative: these correlations span
            # decades, and where the sharp value sits at the measurement
            # floor (e.g. ceqZn's 1e-6 constant branch) even a tiny
            # absolute tail contamination is a large pointwise fraction
            # while remaining irrelevant on the correlation's scale.
            if all(abs(c - t) > 5 * s for t, s in zip(thresholds, widths)):
                if dev / scale > 1e-3 and dev > 1e-12:
                    tail_bad = (c, dev / scale)
            if prev_sh is not None:
                for prev, cur, attr in ((prev_sh, sh, "sh"),
                                        (prev_sm, sm, "sm")):
                    d = cur - prev
                    if abs(d) > 0:
                        s_now = 1 if d > 0 else -1
                        if attr == "sh":
                            if sh_sign and s_now != sh_sign:
                                sh_turns += 1
                            sh_sign = s_now
                        else:
                            if sm_sign and s_now != sm_sign:
                                sm_turns += 1
                            sm_sign = s_now
            prev_sh, prev_sm = sh, sm
        out.append(f"  {name} scan [{lo_c:g}, {hi_c:g}]: "
                   f"max |smooth−sharp| = {max_dev:.3g} "
                   f"({max_rel:.2%} rel) at C={where:.4g}; "
                   f"monotonicity turns sharp={sh_turns} smooth={sm_turns}"
                   + ("" if sm_turns <= sh_turns
                      else "  ← SPURIOUS NON-MONOTONICITY"))
        if tail_bad is not None:
            failures.append(
                f"{name} tail deviation {tail_bad[1]:.2%} at C="
                f"{tail_bad[0]:.4g} outside transition windows")
        else:
            out.append(f"  {name}: smooth converges to sharp outside "
                       "transition windows (tail invariant ok)")

    out.append("zero-jump at regime thresholds (sharp branches, "
               "literature facts):")
    zero_jump("ceqZn", ceq_branch, CEQ_T)
    zero_jump("kappa", kappa_branch, KAPPA_T)
    out.append("deployed-form deviation scan (curation quality of the "
               "sigmoid smoothing):")
    scan("ceqZn", ceq_branch, ceq_sharp, CEQ_T, widths_ceq, 1e-4, 1.2e-2)
    scan("kappa", kappa_branch, kappa_sharp, KAPPA_T, widths_kappa,
         1e-4, 1.2e-2)
    return out, failures


# ---------------------------------------------------------------------------
# API helpers (the import_coolprop shape)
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


def fail(tag, st, out):
    print(f"FAIL {tag}: {st} {str(out)[:600]}", file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Symbolic rendering
# ---------------------------------------------------------------------------

def units_pow_minus(u_out, u_in, p):
    """Units of a polynomial coefficient c_p in out = Σ c_p·in^p."""
    return [a - p * b for a, b in zip(u_out, u_in)]


def render_poly(coeffs, csym, bank, note, u_out=None, u_in=None):
    terms = []
    for p, ci in enumerate(coeffs):
        units = (units_pow_minus(u_out, u_in, p)
                 if u_out is not None and u_in is not None else None)
        sym = bank.get(ci, units, note=f"{note} c{p}")
        if p == 0:
            terms.append(sym)
        elif p == 1:
            terms.append(f"{sym} * {csym}")
        else:
            terms.append(f"{sym} * {csym} * {csym}")
    return "(" + " + ".join(terms) + ")" if len(terms) > 1 else terms[0]


def render_nested_piecewise(branch_exprs, thresholds, csym, bank, note):
    """piecewise(C − t1, b0, piecewise(C − t2, b1, b2)) — sign-keyed."""
    def layer(i):
        if i == len(branch_exprs) - 1:
            return f"({branch_exprs[i]})"
        t = bank.get(thresholds[i], U_CONC, note=f"{note} threshold {i + 1}")
        return (f"piecewise({csym} - {t}, ({branch_exprs[i]}), "
                f"{layer(i + 1)})")
    return layer(0)


def render_sigmoid(csym, t_val, s_val, bank, note):
    """w = inv(one + exp(neg((C − t)·inv(s)))) — ordinary algebra."""
    t = bank.get(t_val, U_CONC, note=f"{note} blend location")
    s = bank.get(s_val, U_CONC, note=f"{note} blend width (curation data)")
    return f"inv(one + exp(neg(({csym} - {t}) * inv({s}))))"


def render_nested_blend(branch_exprs, thresholds, widths, csym, bank, note):
    """The deployed smooth form — mirrors the sharp nesting exactly."""
    def layer(i):
        if i == len(branch_exprs) - 1:
            return f"({branch_exprs[i]})"
        w = render_sigmoid(csym, thresholds[i], widths[i], bank, note)
        return (f"((one - {w}) * ({branch_exprs[i]}) + "
                f"{w} * {layer(i + 1)})")
    return layer(0)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--check", action="store_true",
                        help="run diagnostics only; exit nonzero on failure")
    args = parser.parse_args()

    lines, failures = diagnostics()
    print("curation diagnostics:")
    for ln in lines:
        print(ln)
    if args.check:
        if failures:
            print("\nFAILED:", "; ".join(failures))
            sys.exit(1)
        print("\nall curation diagnostics pass")
        return
    if failures:
        print("\nWARNING: diagnostics report failures — transcribing anyway;"
              " re-curation is a data edit", file=sys.stderr)

    # --- symbolic rendering ---
    widths_ceq = [BLEND_FRACTION * t for t in CEQ_T]
    widths_kappa = [BLEND_FRACTION * t for t in KAPPA_T]

    class Bank:
        """Constant-bank with the import_coolprop dedup semantics."""
        def __init__(self):
            self.by_value = {}
            self.records = []
            self.n = 0

        def get(self, value, units=None, note=""):
            key = repr(float(value)) + "|" + str(units or DIMLESS)
            if key in self.by_value:
                return self.by_value[key]
            self.n += 1
            label = f"p4c_{self.n}"
            self.by_value[key] = label
            self.records.append((label, float(value), units or DIMLESS, note))
            return label

    bank = Bank()
    COH = "cOH_p4"
    CZN = "cZn_p4"

    # zincate solubility branches
    ceq_exprs = [render_poly(coeffs, COH, bank, "ceqZn",
                             u_out=U_CONC, u_in=U_CONC)
                 for coeffs in CEQ_POLY]
    ceq_sharp_src = render_nested_piecewise(ceq_exprs, CEQ_T, COH, bank, "ceqZn")
    ceq_smooth_src = render_nested_blend(ceq_exprs, CEQ_T, widths_ceq,
                                         COH, bank, "ceqZn")

    # conductivity branches
    u_slope = [a - b for a, b in zip(U_COND, U_CONC)]

    def render_shifted_linear(a, m, c0, sign, note):
        sa = bank.get(a, U_COND, f"{note} intercept")
        sm = bank.get(m, u_slope, f"{note} slope")
        sc = bank.get(c0, U_CONC, f"{note} shift")
        op = "+" if sign > 0 else "-"
        return f"{sa} {op} {sm} * ({COH} - {sc})"

    k_lin0 = render_shifted_linear(*KAPPA_LIN[0], +1, "kappa low")
    k_lin1 = render_shifted_linear(*KAPPA_LIN[1], +1, "kappa mid-low")
    amp, mid, hw = KAPPA_COS
    s_amp = bank.get(amp, U_COND, "kappa cos amplitude")
    s_mid = bank.get(mid, U_CONC, "kappa cos centre")
    s_hw = bank.get(hw, U_CONC, "kappa cos halfwidth")
    s_pi = bank.get(math.pi, None, "pi — ratio of circumference to "
                    "diameter; exact mathematical constant, closure-local "
                    "pending a seed-floor decision")
    s_half = "half"  # seeded universal constant (network root)
    k_cos = (f"{s_amp} * cos({s_pi} * {s_half} * ({COH} - {s_mid})"
             f" * inv({s_hw}))")
    k_high = render_shifted_linear(KAPPA_HIGH[0], KAPPA_HIGH[1],
                                   KAPPA_HIGH[2], -1, "kappa high")
    kappa_exprs = [k_lin0, k_lin1, k_cos, k_high]
    kappa_sharp_src = render_nested_piecewise(kappa_exprs, KAPPA_T,
                                              COH, bank, "kappa")
    kappa_smooth_src = render_nested_blend(kappa_exprs, KAPPA_T,
                                           widths_kappa, COH, bank, "kappa")

    # density — coefficient units rho/conc^power
    u_rho1 = units_pow_minus(U_DENSITY, U_CONC, 1)
    u_rho2 = units_pow_minus(U_DENSITY, U_CONC, 2)
    rho_units = {"oh1": u_rho1, "oh2": u_rho2, "zn1": u_rho1, "zn2": u_rho2}
    rc = {k: bank.get(v, rho_units[k], f"rho coefficient {k}")
          for k, v in RHO_COEFF.items() if k != "c0"}
    # the intercept is NOT dimensionless `one` — it is the pure-solvent
    # reference density 1 g/cm3, a fitted constant carrying density
    # units (the write-path units check enforces this distinction).
    r0 = bank.get(RHO_COEFF["c0"], U_DENSITY,
                  "rho intercept — pure-solvent reference density "
                  "(1 g/cm3 in the fitted units)")
    rho_src = (f"{r0} + {rc['oh1']} * {COH} + {rc['oh2']} * {COH} * {COH}"
               f" + {rc['zn1']} * {CZN} + {rc['zn2']} * {CZN} * {CZN}")

    print(f"\n{bank.n} distinct constants; "
          f"sharp ceq {len(ceq_sharp_src)} chars, "
          f"smooth kappa {len(kappa_smooth_src)} chars")
    if args.dry_run:
        print("--- ceq sharp ---\n" + ceq_sharp_src)
        print("--- ceq smooth ---\n" + ceq_smooth_src)
        print("--- kappa sharp ---\n" + kappa_sharp_src)
        print("--- kappa smooth ---\n" + kappa_smooth_src)
        print("--- rho ---\n" + rho_src)
        return

    # --- create the closure artefact (idempotent) ---
    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, cat)
    if not any(x.get("iri") == CLO for x in cat.get("lines", [])):
        st, out = req("POST", "/api/catalogue/new", {
            "iri": CLO, "type": "Closure",
            "label": "Podlaha Table IV electrolyte correlations",
            "uses": [ONT], "uses_data_source": [SRC],
        })
        if st != 200:
            fail("closure artefact creation", st, out)
        print(f"closure artefact created: {CLO}")
    else:
        print(f"closure artefact exists: {CLO}")

    gl = urllib.parse.quote(CLO, safe="")
    st, ctx = req("GET", f"/api/equation/context?graph={gl}")
    if st != 200:
        fail("closure context", st, ctx)
    labels = {v.get("label"): v for v in ctx.get("variables", [])}

    def link_provenance(record_iri):
        query = urllib.parse.urlencode({"graph": CLO, "record": record_iri})
        st, current = req("GET", f"/api/provenance/links?{query}")
        if st != 200:
            fail(f"provenance read {record_iri}", st, current)
        locations = list(current.get("locations") or [])
        if LOC in locations:
            return
        locations.append(LOC)
        st, out = req("PUT", f"/api/provenance/links?graph={gl}",
                      {"record": record_iri, "locations": locations})
        if st != 200:
            fail(f"provenance link {record_iri}", st, out)

    _minted = set()

    def mint():
        used = {v["internal_id"] for v in ctx.get("variables", [])} | _minted
        nxt = max((int(i[2:]) for i in used
                   if i.startswith("V_") and i[2:].isdigit()),
                  default=0) + 1
        while f"V_{nxt}" in used:
            nxt += 1
        _minted.add(f"V_{nxt}")
        return f"V_{nxt}"

    def eq(frag, lhs_frag, rhs, doc=""):
        return {
            "iri": f"{CLO}#{frag}", "internal_id": frag,
            "lhs": f"{CLO}#{lhs_frag}", "rhs": rhs,
            "equation_class": EQ_GENERIC, "network": "physical",
            "doc": doc,
        }

    def var_record(frag, label, doc, *, cls, units, value=None,
                   equations=None):
        return {
            "iri": f"{CLO}#{frag}", "label": label, "network": "physical",
            "domain_iri": f"{ONT}#domain_physical", "type": None,
            "units": units, "index_structures": [],
            "internal_id": frag,
            "aliases": {"global_ID": f"{CLO}#{frag}"},
            "doc": doc,
            "port_variable": False, "frozen": False,
            "tokens": [], "token_vector": None,
            "value": value, "equations": equations or {},
            "classifications": cls,
        }

    def post_var(rec):
        label = rec["label"]
        existing = labels.get(label)
        if existing is not None:
            print(f"{label}: exists — skipped")
            record_iri = existing["iri"]
            equation_iris = [
                e.get("iri") for e in (existing.get("equations") or {}).values()
                if e.get("iri")
            ]
        else:
            st, out = req("POST", f"/api/equation/variables?graph={gl}", rec)
            if st not in (200, 201):
                fail(f"{label} POST", st, out)
            print(f"{rec['internal_id']} {label}: POST {st}")
            record_iri = rec["iri"]
            equation_iris = [
                e.get("iri") for e in (rec.get("equations") or {}).values()
                if e.get("iri")
            ]
        link_provenance(record_iri)
        for e in equation_iris:
            link_provenance(e)

    # 1. constants
    for label, value, units, note in bank.records:
        post_var(var_record(
            mint(), label,
            f"Podlaha Table IV fitted coefficient — {note}.  "
            "Transcribed from the verified table (docs/aa-cell-data.md); "
            "concentrations in mol/cm3 as printed.",
            cls=CLS_CONST, units=units, value=repr(value)))

    # 2. interface concentrations — the closure's inputs, bound at
    # linking time (R-DATA-17: candidates from pinned closure lines)
    for label, doc in (
            (COH, "Hydroxide concentration C_OH- — closure INPUT, bound "
                  "at behaviour-linking time.  mol/cm3 scaling is baked "
                  "into the fitted coefficients (see units caveat)."),
            (CZN, "Zincate concentration C_Zn(OH)4-- — closure INPUT, "
                  "bound at behaviour-linking time.  mol/cm3 scaling.")):
        post_var(var_record(mint(), label, doc, cls=CLS_VAR, units=U_CONC))

    # 3. outputs — sharp + smooth pairs, density
    def output(label, doc, units, rhs, eqfrag):
        frag = mint()
        equations = {eqfrag: eq(eqfrag, frag, rhs, doc)}
        post_var(var_record(frag, label, doc, cls=CLS_VAR, units=units,
                            equations=equations))

    output("ceqZn_sharp_p4",
           "Zincate solubility, SHARP piecewise transcription — "
           "literature-faithful provenance parent of ceqZn_p4 "
           "(R-DATA-18).  3 regimes in C_OH; sign-keyed selection.",
           U_CONC, ceq_sharp_src, "E_ceqzn_sharp_p4")
    output("ceqZn_p4",
           "Zincate solubility, DEPLOYED smooth form — nested sigmoid "
           "blends in ordinary algebra, blend location/width as data.  "
           "Curated child of ceqZn_sharp_p4 (R-DATA-18); diagnostics "
           "in scripts/transcribe_podlaha_tableIV.py.",
           U_CONC, ceq_smooth_src, "E_ceqzn_p4")
    output("kappa_sharp_p4",
           "Solution conductivity, SHARP piecewise transcription — "
           "provenance parent of kappa_p4.  4 regimes in C_OH "
           "(linear/linear/cosine/linear); endpoint equality gaps as "
           "printed.  S/cm scaling baked into coefficients.",
           U_COND, kappa_sharp_src, "E_kappa_sharp_p4")
    output("kappa_p4",
           "Solution conductivity, DEPLOYED smooth form — nested "
           "sigmoid blends.  Curated child of kappa_sharp_p4 "
           "(R-DATA-18).  S/cm scaling.",
           U_COND, kappa_smooth_src, "E_kappa_p4")
    output("rho_p4",
           "Solution density — single-regime polynomial in (C_OH, "
           "C_zincate).  g/cm3 scaling (rho = 1 at the pure-solvent "
           "limit by construction of the fit).",
           U_DENSITY, rho_src, "E_rho_p4")

    print("\nTable IV transcription authored — remember to save the "
          "store (POST /api/ontology/save)")


if __name__ == "__main__":
    main()
