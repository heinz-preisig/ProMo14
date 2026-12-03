#!/usr/bin/env python3
"""CoolProp import adapter — materialise a pure-fluid Helmholtz EOS as
library artefact content (§20, R-DATA-1..4).

Import is an authoring-time act: this script fetches the EOS coefficient
data through CoolProp's fluid JSON and writes ordinary ProMo content —
constant-class variables (values in promo:value, never literals in
equations) plus symbolic equation records — through the API.  Nothing
fetches at codegen or execution time.

Term semantics verified numerically against CoolProp 8.1.0
(scripts/verify_coolprop_terms logic, 2026-12-03):

    alpha0 / alpha1 ideal terms, in (delta, tau):
      Lead                     a1 + a2·tau + ln(delta)
      LogTau                   a·ln(tau)
      PlanckEinstein           Σ n·ln(1 − exp(−t·tau))
      PlanckEinsteinFunctionT  Σ n·ln(1 − exp(−(v/Tcrit)·tau))
      EnthalpyEntropyOffset    a1 + a2·tau
    residual:
      Power      n·delta^d·tau^t · [exp(−delta^l) when l ≠ 0]
      Gaussian   n·delta^d·tau^t·exp(−eta·(delta−eps)² − beta·(tau−gamma)²)

    delta = rho/rho_reducing (molar), tau = T_reducing/T, A = n·R·T·alpha.

Unsupported term types (Power-ideal, PlanckEinsteinGeneralized,
NonAnalytic — water/CO2/air need them) refuse honestly: the fluid is
rejected, not silently truncated.

Architecture notes:
  - The chain totalises first: ntot := reduceSum(n, S), so every
    downstream variable is uniformly [N]-indexed and +/- conformity
    (R-EQ-9/14) is clean.  mu = ParDiff(A, n) still differentiates
    w.r.t. species amounts through the totaliser — the Kronecker
    machinery's normaliser case.
  - Labels carry a per-fluid suffix (``_me`` for methane): the chain
    shape is generic but coefficients are fluid-specific; the
    species-indexed generalisation (one chain, [S]-indexed
    coefficients) is the endgame, not milestone 1.
  - Provenance: human detail stays in doc strings; pass ``--source``
    to attach the ruled machine-queryable provenance links (R-DATA-3/8).
    The flag accepts a SourceLocation IRI, or a DataSource artefact IRI
    when that artefact carries exactly one location.
  - Coefficients dedup by exact value across the whole fluid.

Idempotent — safe to re-run (existing labels are skipped).

Usage:  python3 scripts/import_coolprop.py [FluidName] [--dry-run]
        [--source SOURCE_OR_LOCATION_IRI]
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

import CoolProp.CoolProp as CP

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
LIB = "https://w3id.org/promo/library"

IDX_N = f"{ONT}#idx_node"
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
U_KELVIN = [0, 0, 0, 0, 1, 0, 0, 0]
U_MOLDENSITY = [0, -3, 1, 0, 0, 0, 0, 0]
U_JOULE = [-2, 2, 0, 1, 0, 0, 0, 0]

CLS_CONST = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_COEFF, AX_ROLE: T_ROLE_PAR}
CLS_PARAM = {AX_DET: T_DET_CONST, AX_FUN: T_FUN_PARAM, AX_ROLE: T_ROLE_PAR}
CLS_VAR = {AX_DET: T_DET_VAR, AX_ROLE: T_ROLE_OUT}

#: term types this adapter can render — anything else refuses the fluid
IDEAL_SUPPORTED = {
    "IdealGasHelmholtzLead",
    "IdealGasHelmholtzLogTau",
    "IdealGasHelmholtzPlanckEinstein",
    "IdealGasHelmholtzPlanckEinsteinFunctionT",
    "IdealGasHelmholtzEnthalpyEntropyOffset",
}
RESIDUAL_SUPPORTED = {
    "ResidualHelmholtzPower",
    "ResidualHelmholtzGaussian",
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
    print(f"FAIL {tag}: {st} {str(out)[:600]}", file=sys.stderr)
    sys.exit(1)


def fail_text(message):
    print(f"FAIL {message}", file=sys.stderr)
    sys.exit(1)


def resolve_source_location(source):
    """Resolve ``--source`` to the SourceLocation IRI links point at.

    Provenance edges point to locations, not to the source artefact itself.
    For ergonomics the flag also accepts the artefact IRI when it carries
    exactly one location; zero or multiple locations are ambiguous and
    refuse honestly.
    """
    if "#" in source:
        return source
    graph = urllib.parse.quote(source, safe="")
    st, out = req("GET", f"/api/provenance/source?graph={graph}")
    if st != 200:
        fail("source metadata read", st, out)
    locations = out.get("locations") or []
    if len(locations) != 1:
        fail_text(
            f"--source {source} has {len(locations)} locations; pass the "
            "intended SourceLocation IRI explicitly")
    return locations[0]["iri"]


def validate_source_location(source_location):
    """Validate an explicit location before any mutation is attempted."""
    source = source_location.split("#", 1)[0]
    graph = urllib.parse.quote(source, safe="")
    st, out = req("GET", f"/api/provenance/source?graph={graph}")
    if st != 200:
        fail("source metadata read", st, out)
    locations = {x.get("iri") for x in out.get("locations") or []}
    if source_location not in locations:
        fail_text(f"no such SourceLocation in {source}: {source_location}")


def ensure_library_source_pin(source_location):
    """Ensure LIB pins the DataSource owning ``source_location`` (R-DATA-5)."""
    source = source_location.split("#", 1)[0]
    st, catalogue = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, catalogue)
    line = next((x for x in catalogue.get("lines", [])
                 if x.get("iri") == LIB), None)
    if line is None:
        fail_text(f"library artefact not in catalogue: {LIB}")
    pins = list(line.get("usesDataSource") or [])
    if source in pins:
        return
    pins.append(source)
    st, out = req("PUT", "/api/catalogue/pins", {
        "iri": LIB, "usesDataSource": pins,
    })
    if st != 200:
        fail("usesDataSource pin", st, out)
    print(f"library: pinned data source {source}")


def provenance_linker(source_location):
    """Return a merge-and-write provenance linking closure, or None."""
    if not source_location:
        return None
    validate_source_location(source_location)
    ensure_library_source_pin(source_location)
    graph = urllib.parse.quote(LIB, safe="")

    def link(record_iri):
        query = urllib.parse.urlencode({"graph": LIB, "record": record_iri})
        st, current = req("GET", f"/api/provenance/links?{query}")
        if st != 200:
            fail(f"provenance read {record_iri}", st, current)
        locations = list(current.get("locations") or [])
        if source_location in locations:
            return
        locations.append(source_location)
        st, out = req("PUT", f"/api/provenance/links?graph={graph}", {
            "record": record_iri, "locations": locations,
        })
        if st != 200:
            fail(f"provenance link {record_iri}", st, out)

    return link


class ConstantBank:
    """Mint constant-class variables, deduplicated by exact value.

    Coefficients are dimensionless scalars carrying their number in
    promo:value — R-EQ-1 keeps digits out of equations entirely.
    """

    def __init__(self, prefix, provenance):
        self.prefix = prefix
        self.provenance = provenance
        self.by_value = {}     # repr -> label
        self.records = []      # variable records to post
        self.n = 0

    def get(self, value, units=None, note=""):
        key = repr(float(value)) + "|" + str(units or DIMLESS)
        if key in self.by_value:
            return self.by_value[key]
        self.n += 1
        label = f"{self.prefix}c{self.n}"
        self.by_value[key] = label
        self.records.append((label, float(value), units or DIMLESS, note))
        return label


def build_alpha0(terms, bank, tau, delta):
    """Render the ideal part as expression source text."""
    parts = []
    for term in terms:
        ty = term["type"]
        if ty == "IdealGasHelmholtzLead":
            a1 = bank.get(term["a1"], note="ideal lead a1")
            a2 = bank.get(term["a2"], note="ideal lead a2")
            parts.append(f"{a1} + {a2} * {tau} + ln({delta})")
        elif ty == "IdealGasHelmholtzLogTau":
            a = bank.get(term["a"], note="ideal logtau")
            parts.append(f"{a} * ln({tau})")
        elif ty == "IdealGasHelmholtzPlanckEinstein":
            for n, t in zip(term["n"], term["t"]):
                cn = bank.get(n, note="Planck-Einstein n")
                ct = bank.get(t, note="Planck-Einstein t")
                parts.append(
                    f"{cn} * ln(one - exp(neg({ct} * {tau})))")
        elif ty == "IdealGasHelmholtzPlanckEinsteinFunctionT":
            tcrit = term["Tcrit"]
            for n, v in zip(term["n"], term["v"]):
                cn = bank.get(n, note="Planck-Einstein n")
                # the ratio v/Tcrit is the operational coefficient —
                # precomputed at the import boundary, documented here
                ct = bank.get(v / tcrit,
                              note=f"Planck-Einstein v/Tcrit (v={v} K)")
                parts.append(
                    f"{cn} * ln(one - exp(neg({ct} * {tau})))")
        elif ty == "IdealGasHelmholtzEnthalpyEntropyOffset":
            a1 = bank.get(term["a1"], note="h/s offset a1 "
                          f"(reference {term.get('reference', '?')})")
            a2 = bank.get(term["a2"], note="h/s offset a2")
            parts.append(f"{a1} + {a2} * {tau}")
        else:
            raise ValueError(f"unsupported ideal term {ty}")
    return " + ".join(parts) if parts else None


def build_alphar(terms, bank, tau, delta):
    """Render the residual part as expression source text."""
    pieces = []
    for term in terms:
        ty = term["type"]
        if ty == "ResidualHelmholtzPower":
            for n, t, d, l in zip(term["n"], term["t"],
                                  term["d"], term["l"]):
                cn = bank.get(n, note="residual power n")
                factors = []
                if d != 0:
                    if d == 1:
                        factors.append(delta)
                    else:
                        cd = bank.get(float(d), note="power exponent d")
                        factors.append(f"{delta}^{cd}")
                if t != 0:
                    ct = bank.get(t, note="power exponent t")
                    factors.append(f"{tau}^{ct}")
                body = cn if not factors else \
                    cn + " * " + " * ".join(factors)
                if l:
                    cl = bank.get(float(l), note="power exponent l")
                    body += f" * exp(neg({delta}^{cl}))"
                pieces.append(body)
        elif ty == "ResidualHelmholtzGaussian":
            for n, t, d, eta, eps, beta, gam in zip(
                    term["n"], term["t"], term["d"], term["eta"],
                    term["epsilon"], term["beta"], term["gamma"]):
                if eta <= 0 or beta <= 0:
                    raise ValueError(
                        "gaussian damping eta/beta must be positive — "
                        "the neg-of-sum rendering assumes it")
                cn = bank.get(n, note="gaussian n")
                ceta = bank.get(eta, note="gaussian eta")
                ceps = bank.get(eps, note="gaussian epsilon")
                cbeta = bank.get(beta, note="gaussian beta")
                cgam = bank.get(gamma if (gamma := gam) else gam,
                                note="gaussian gamma")
                factors = []
                if d:
                    if d == 1:
                        factors.append(delta)
                    else:
                        cd = bank.get(float(d), note="gaussian exponent d")
                        factors.append(f"{delta}^{cd}")
                if t:
                    ct = bank.get(t, note="gaussian exponent t")
                    factors.append(f"{tau}^{ct}")
                dd = f"({delta} - {ceps}) * ({delta} - {ceps})"
                tt = f"({tau} - {cgam}) * ({tau} - {cgam})"
                ex = (f"exp(neg({ceta} * {dd} + {cbeta} * {tt}))")
                factors.append(ex)
                pieces.append(cn + " * " + " * ".join(factors))
        else:
            raise ValueError(f"unsupported residual term {ty}")
    return " + ".join(pieces) if pieces else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fluid", nargs="?", default="Methane")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--source",
        help="SourceLocation IRI, or a DataSource artefact IRI carrying "
             "exactly one location")
    args = parser.parse_args()
    fluid = args.fluid
    dry = args.dry_run
    prefix_map = {"Methane": "me", "HydrogenSulfide": "hs",
                  "Nitrogen": "ni", "Oxygen": "ox"}
    fp = prefix_map.get(fluid, fluid[:2].lower())

    data = json.loads(CP.get_fluid_param_string(fluid, "JSON"))[0]
    eos = data["EOS"][0]
    ideal_types = {t["type"] for t in eos["alpha0"]}
    res_types = {t["type"] for t in eos["alphar"]}
    bad = (ideal_types - IDEAL_SUPPORTED) | (res_types - RESIDUAL_SUPPORTED)
    if bad:
        print(f"REFUSE {fluid}: unsupported term types {sorted(bad)} — "
              "extending the adapter is an honest act, truncation is not")
        sys.exit(2)

    reducing = eos["STATES"]["reducing"]
    Tred = reducing["T"]
    rhored = reducing["rhomolar"]
    bib = eos.get("BibTeX_EOS", "?")
    molar_mass = eos.get("molar_mass", "?")
    today = date.today().isoformat()
    provenance = (f"Imported from CoolProp 8.1.0 fluid database "
                  f"({fluid}), retrieval {today}; EOS citation BibTeX "
                  f"key `{bib}`; molar mass {molar_mass} kg/mol; "
                  f"reducing state T={Tred} K, "
                  f"rho={rhored} mol/m^3.")

    # --- constants ---
    bank = ConstantBank(f"cp{fp}_", provenance)
    alpha0_src = build_alpha0(eos["alpha0"], bank, f"tau_{fp}",
                              f"delta_{fp}")
    alphar_src = build_alphar(eos["alphar"], bank, f"tau_{fp}",
                              f"delta_{fp}")
    print(f"{fluid}: {bank.n} distinct constants, "
          f"alpha0 {len(alpha0_src)} chars, alphar {len(alphar_src)} chars")

    if dry:
        print("--- alpha0 ---")
        print(alpha0_src[:2000])
        print("--- alphar ---")
        print(alphar_src[:2000])
        return

    # --- write through the API ---
    source_location = (resolve_source_location(args.source)
                       if args.source else None)
    link_provenance = provenance_linker(source_location)
    gl = urllib.parse.quote(LIB, safe="")
    st, ctx = req("GET", f"/api/equation/context?graph={gl}")
    if st != 200:
        fail("library context", st, ctx)
    labels = {v.get("label"): v for v in ctx.get("variables", [])}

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

    def post_var(rec):
        label = rec["label"]
        existing = labels.get(label)
        if existing is not None:
            print(f"{label}: exists — skipped")
            record_iri = existing["iri"]
            equation_iris = [
                eq.get("iri") for eq in (existing.get("equations") or {}).values()
                if eq.get("iri")
            ]
        else:
            st, out = req("POST", f"/api/equation/variables?graph={gl}", rec)
            if st not in (200, 201):
                fail(f"{label} POST", st, out)
            print(f"{rec['internal_id']} {label}: POST {st}")
            record_iri = rec["iri"]
            equation_iris = [
                eq.get("iri") for eq in (rec.get("equations") or {}).values()
                if eq.get("iri")
            ]
        if link_provenance is not None:
            link_provenance(record_iri)
            for equation_iri in equation_iris:
                link_provenance(equation_iri)

    def var_record(frag, label, doc, *, cls, units, value=None,
                   index_structures=None, equations=None):
        return {
            "iri": f"{LIB}#{frag}", "label": label, "network": "physical",
            "domain_iri": f"{ONT}#domain_physical", "type": None,
            "units": units,
            "index_structures": index_structures or [],
            "internal_id": frag,
            "aliases": {"global_ID": f"{LIB}#{frag}"},
            "doc": doc + "\n\nProvenance: " + provenance,
            "port_variable": False, "frozen": False,
            "tokens": [], "token_vector": None,
            "value": value, "equations": equations or {},
            "classifications": cls,
        }

    def eq(frag, lhs_frag, rhs, doc=""):
        return {
            "iri": f"{LIB}#{frag}", "internal_id": frag,
            "lhs": f"{LIB}#{lhs_frag}", "rhs": rhs,
            "equation_class": EQ_GENERIC, "network": "physical",
            "doc": doc,
        }

    # 1. coefficient constants
    for label, value, units, note in bank.records:
        post_var(var_record(
            mint(), label,
            f"CoolProp {fluid} EOS coefficient — {note}.",
            cls=CLS_CONST, units=units, value=repr(value)))

    # 2. fluid reducing-state constants — plus the EOS's own gas
    # constant: alpha is non-dimensionalised by the R the correlation
    # was FITTED with (8.31451 for methane — not the exact SI value),
    # so reproducing the published thermodynamics exactly requires
    # that fitted value.  It is fluid data, not the universal constant.
    gas_const = eos.get("gas_constant")
    R_units = [-2, 2, -1, 1, -1, 0, 0, 0]
    for label, value, units, what in (
            (f"Tc_{fp}", Tred, U_KELVIN, "reducing temperature"),
            (f"rhoc_{fp}", rhored, U_MOLDENSITY,
             "reducing molar density"),
            (f"R_{fp}", gas_const, R_units,
             "gas constant the EOS was fitted with — part of the "
             "correlation, deliberately NOT the universal R")):
        post_var(var_record(
            mint(), label,
            f"CoolProp {fluid}: {what} of the EOS reducing state.",
            cls=CLS_PARAM, units=units, value=repr(float(value))))

    # 3. the chain — totaliser first so everything is uniformly [N]
    def chain_var(label, doc, units, rhs=None, eqfrag=None):
        equations = {}
        frag = mint()
        if rhs is not None:
            equations[eqfrag] = eq(eqfrag, frag, rhs, doc)
        rec = var_record(frag, label, doc, cls=CLS_VAR, units=units,
                         index_structures=[IDX_N], equations=equations)
        post_var(rec)
        return frag

    chain_var(f"ntot_{fp}",
              f"Total molar amount — pure-fluid totaliser "
              f"(reduceSum over the species axis). CoolProp {fluid}.",
              [0, 0, 1, 0, 0, 0, 0, 0],
              rhs="reduceSum( ( physical!n ), S )",
              eqfrag=f"E_ntot_{fp}")
    chain_var(f"tau_{fp}",
              f"Inverse reduced temperature tau = T_reducing/T.  "
              f"CoolProp {fluid}.", DIMLESS,
              rhs=f"physical!Tc_{fp} * inv(physical!T)",
              eqfrag=f"E_tau_{fp}")
    chain_var(f"rho_{fp}",
              f"Molar density ntot/V.  CoolProp {fluid}.", U_MOLDENSITY,
              rhs=f"physical!ntot_{fp} * inv(physical!V)",
              eqfrag=f"E_rho_{fp}")
    chain_var(f"delta_{fp}",
              f"Reduced density rho/rho_reducing.  CoolProp {fluid}.",
              DIMLESS,
              rhs=f"physical!rho_{fp} * inv(physical!rhoc_{fp})",
              eqfrag=f"E_delta_{fp}")
    chain_var(f"alpha0_{fp}",
              f"Ideal-gas part of the reduced Helmholtz energy.  "
              f"CoolProp {fluid}.", DIMLESS,
              rhs=alpha0_src, eqfrag=f"E_alpha0_{fp}")
    chain_var(f"alphar_{fp}",
              f"Residual part of the reduced Helmholtz energy.  "
              f"CoolProp {fluid}.", DIMLESS,
              rhs=alphar_src, eqfrag=f"E_alphar_{fp}")
    chain_var(f"alpha_{fp}",
              f"Reduced Helmholtz energy alpha0 + alphar.  "
              f"CoolProp {fluid}.", DIMLESS,
              rhs=f"physical!alpha0_{fp} + physical!alphar_{fp}",
              eqfrag=f"E_alpha_{fp}")
    chain_var(f"A_{fp}",
              f"THE HELMHOLTZ SURFACE in natural variables (T, V, n): "
              f"A = ntot·R·T·alpha.  CoolProp {fluid} — the §19 "
              f"fundamental relation, ready for symbolic "
              f"differentiation (mu = ParDiff(A, n)).", U_JOULE,
              rhs=(f"physical!ntot_{fp} * physical!R_{fp} * physical!T"
                   f" * physical!alpha_{fp}"),
              eqfrag=f"E_A_{fp}")

    print(f"\n{fluid}: EOS authored — remember to save the store "
          "(POST /api/ontology/save)")


if __name__ == "__main__":
    main()
