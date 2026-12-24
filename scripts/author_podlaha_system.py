#!/usr/bin/env python3
"""Author the Duracell-AA system-characterisation data artefact
(Podlaha & Cheh 1994 Tables I+II) plus the intrinsic-property
artefacts the placement test splits off — the first system/device-
subject data artefact (R-DATA-20 subject classes, ruled 2026-12-22).

Placement-test split applied to Table II:
  - SYSTEM artefact (designator key "duracell-aa-podlaha1994"):
    geometry, as-built state, and the as-characterised effective
    kinetic/transport parameters — one coherent measurement act on
    one manufactured cell.
  - SPECIES-keyed intrinsics: pure-solid/liquid molar volumes and
    rho_MnO2 — one single-subject artefact per species (R-DATA-20).
  - MIXTURE-keyed intrinsics: partial molar volumes of KOH and
    K2Zn(OH)4 in the electrolyte.
  - EXCLUDED: K_eq (retired — superseded by the Kriegsmann revised
    equilibrium, ruled 2026-12-23), n = 236 (sensitivity-analysis
    bookkeeping, not data), E0 (already curated as the Zhang OCP
    closure coefficient).

Units convert cgs -> coherent SI at transcription (R-DATA-4, ruled
2026-12-23): cm -> m, mol/cm3 -> mol/m3, cm2/s -> m2/s, A/cm2 -> A/m2,
cm/s -> m/s, g -> kg, Ah -> C, (ohm cm)-1 -> S/m, cm3/mol -> m3/mol,
g/cm3 -> kg/m3.  Conversion arithmetic is tabulated below next to the
verbatim published values for audit.

Also registers the solid/liquid species the intrinsics key on
(Zn, ZnO, MnO2, MnOOH, Hg — CAS-primary) and mints the tableI/tableII
SourceLocations for provenance granularity (R-DATA-7).

Idempotent — PUT semantics replace with identical content.  Run with
the backend live:

    python3 scripts/author_podlaha_system.py [--dry-run]
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:8000"
ONT = "https://w3id.org/promo/ontology"
SPECIES = "https://w3id.org/promo/species"
SRC = "https://w3id.org/promo/source-podlaha-1994"
LOC1 = f"{SRC}#tableI"
LOC2 = f"{SRC}#tableII"
SYS = "https://w3id.org/promo/data-aa-podlaha1994"
MIX = "https://w3id.org/promo/data-koh-zincate-electrolyte"
SYSTEM_KEY = "duracell-aa-podlaha1994"
MIXTURE_KEY = ("https://w3id.org/promo/ontology#aggstate_aqueous"
               "|1310-58-3|7732-18-5"
               "|InChI=1S/2K.4H2O.Zn/h;;4*1H2;/q2*+1;;;;;+2/p-4")

quote = lambda s: urllib.parse.quote(s, safe="")

# unit vectors — order [time, length, amount, mass, temperature,
# current, light, nil]
U_LEN = [0, 1, 0, 0, 0, 0, 0, 0]          # m
U_INV_LEN = [0, -1, 0, 0, 0, 0, 0, 0]     # 1/m (specific area)
U_CONC = [0, -3, 1, 0, 0, 0, 0, 0]        # mol/m3
U_DIFF = [-1, 2, 0, 0, 0, 0, 0, 0]        # m2/s
U_CURDENS = [0, -2, 0, 0, 0, 1, 0, 0]     # A/m2
U_VEL = [-1, 1, 0, 0, 0, 0, 0, 0]         # m/s
U_CHARGE = [1, 0, 0, 0, 0, 1, 0, 0]       # C = A·s
U_MASS = [0, 0, 0, 1, 0, 0, 0, 0]         # kg
U_MOLVOL = [0, 3, -1, 0, 0, 0, 0, 0]      # m3/mol
U_DENS = [0, -3, 0, 1, 0, 0, 0, 0]        # kg/m3
U_SIGMA = [3, -3, 0, -1, 0, 2, 0, 0]      # S/m
U_DIMLESS = [0, 0, 0, 0, 0, 0, 0, 0]

# ---------------------------------------------------------------------------
# Table I+II content — published value, conversion, SI value.
# (label, SI value, unit vector, doc note, provenance location, group)
# ---------------------------------------------------------------------------

def cm(x):
    return x * 1e-2

SYSTEM_RECORDS = [
    # --- Table I: geometry ---
    ("L", cm(4.15), U_LEN, "cell height", LOC1, "geometry"),
    ("r_ac", cm(0.09), U_LEN, "anode current collector (nail) radius", LOC1, "geometry"),
    ("r_a", cm(0.43), U_LEN, "anode-separator interface radius", LOC1, "geometry"),
    ("r_s", cm(0.45), U_LEN, "separator-cathode interface radius", LOC1, "geometry"),
    ("r_c", cm(0.66), U_LEN, "cathode current collector (can) radius", LOC1, "geometry"),
    # --- Table II: as-built state ---
    ("eps0_a", 0.74, U_DIMLESS, "initial anode porosity", LOC2, "as-built"),
    ("eps0_s", 0.8, U_DIMLESS, "initial separator porosity", LOC2, "as-built"),
    ("eps0_c", 0.24, U_DIMLESS, "initial cathode porosity", LOC2, "as-built"),
    ("eps0_Zn", 0.251, U_DIMLESS, "initial zinc volume fraction", LOC2, "as-built"),
    ("eps0_ZnO", 0.0, U_DIMLESS, "initial zinc-oxide volume fraction", LOC2, "as-built"),
    ("eps0_Hg", 0.009, U_DIMLESS, "initial mercury volume fraction", LOC2, "as-built"),
    ("W_cathode", 8.39e-3, U_MASS, "cathode active mass (8.39 g printed)", LOC2, "as-built"),
    ("W_anode", 3.71e-3, U_MASS, "anode active mass (3.71 g printed)", LOC2, "as-built"),
    ("Q0", 2.59 * 3600.0, U_CHARGE, "rated capacity (2.59 A·h printed)", LOC2, "as-built"),
    ("f0", 0.0063, U_DIMLESS, "initial extent of discharge", LOC2, "as-built"),
    ("C0_OH", 0.007e6, U_CONC, "initial hydroxyl concentration (0.007 mol/cm3 printed)", LOC2, "as-built"),
    ("C0_zincate", 0.00053e6, U_CONC, "initial zincate concentration (0.00053 mol/cm3 printed)", LOC2, "as-built"),
    ("a0_a", 50.0e2, U_INV_LEN, "initial specific interfacial area, anode (50 cm-1 printed)", LOC2, "as-built"),
    ("r0", 20e-6, U_LEN, "particle radius (20 um printed)", LOC2, "as-built"),
    # --- Table II: as-characterised effective parameters ---
    ("i0ref_a", 0.06e4, U_CURDENS, "reference exchange current density, anode (0.06 A/cm2 printed)", LOC2, "effective"),
    ("i0ref_c", 2.0e-7 * 1e4, U_CURDENS, "reference exchange current density, cathode (2e-7 A/cm2 printed)", LOC2, "effective"),
    ("alphaA_cathode", 0.5, U_DIMLESS, "anodic transfer coefficient, cathode reaction", LOC2, "effective"),
    ("alphaA_anode", 0.75, U_DIMLESS, "anodic transfer coefficient, anode reaction", LOC2, "effective"),
    ("alphaC_cathode", 0.5, U_DIMLESS, "cathodic transfer coefficient, cathode reaction", LOC2, "effective"),
    ("alphaC_anode", 0.25, U_DIMLESS, "cathodic transfer coefficient, anode reaction", LOC2, "effective"),
    ("kx0", 0.005e-2, U_VEL, "precipitation rate constant (0.005 cm/s printed — corrected row, see extraction notes)", LOC2, "effective"),
    ("K0_KOH", 0.003e-2, U_VEL, "mass-transfer coefficient KOH (0.003 cm/s printed)", LOC2, "effective"),
    ("K0_K2ZnOH4", 0.001e-2, U_VEL, "mass-transfer coefficient K2Zn(OH)4 (0.001 cm/s printed)", LOC2, "effective"),
    ("tv_OH_binary", 0.78, U_DIMLESS, "OH- transference number, KOH electrolyte", LOC2, "effective"),
    ("tv_OH_ternary", 0.74, U_DIMLESS, "OH- transference number, KOH + K2Zn(OH)4 electrolyte", LOC2, "effective"),
    ("tv_zincate", 0.04, U_DIMLESS, "zincate transference number", LOC2, "effective"),
    ("sigma_cathode", 19.8e2, U_SIGMA, "cathode matrix conductivity (19.8 (ohm cm)-1 printed)", LOC2, "effective"),
    ("sigma_Zn", 1.83e5 * 1e2, U_SIGMA, "zinc conductivity (1.83e5 (ohm cm)-1 printed)", LOC2, "effective"),
    ("sigma_ZnO", 0.01e2, U_SIGMA, "zinc-oxide conductivity (0.01 (ohm cm)-1 printed)", LOC2, "effective"),
    ("sigma_Hg", 1.06e4 * 1e2, U_SIGMA, "mercury conductivity (1.06e4 (ohm cm)-1 printed)", LOC2, "effective"),
    ("D_H", 6e-10 * 1e-4, U_DIFF, "proton diffusion coefficient (6e-10 cm2/s printed)", LOC2, "effective"),
    ("D_zincate", 6.9e-6 * 1e-4, U_DIFF, "potassium zincate diffusion coefficient (6.9e-6 cm2/s printed; Table II symbol D_b,b, Fig. 22 D_K2Zn(OH)4)", LOC2, "effective"),
]

# species-keyed intrinsics: (artefact frag, species CAS, aggstate, records)
INTRINSIC_SPECIES = [
    ("data-zn-intrinsic", "zinc", "7440-66-6", "aggstate_solid",
     [("molarVolume", 9.15e-6, U_MOLVOL, "zinc molar volume (9.15 cm3/mol printed)")]),
    ("data-zno-intrinsic", "zinc oxide", "1314-13-2", "aggstate_solid",
     [("molarVolume", 14.51e-6, U_MOLVOL, "ZnO molar volume (14.51 cm3/mol printed)")]),
    ("data-mno2-intrinsic", "manganese dioxide", "1313-13-9", "aggstate_solid",
     [("molarVolume", 17.29e-6, U_MOLVOL, "MnO2 molar volume (17.29 cm3/mol printed)"),
      ("density", 3.4e3, U_DENS, "MnO2 density (3.4 g/cm3 printed)")]),
    ("data-mnooh-intrinsic", "manganese oxyhydroxide", "1310-98-1", "aggstate_solid",
     [("molarVolume", 20.45e-6, U_MOLVOL, "MnOOH molar volume (20.45 cm3/mol printed)")]),
    ("data-water-intrinsic", "water", "7732-18-5", "aggstate_liquid",
     [("molarVolume", 18.07e-6, U_MOLVOL, "water molar volume (18.07 cm3/mol printed)")]),
]

# new species to register (the electrolyte set already exists)
NEW_SPECIES = [
    ("zinc", "zinc", "7440-66-6"),
    ("zincoxide", "zinc oxide", "1314-13-2"),
    ("mno2", "manganese dioxide", "1313-13-9"),
    ("mnooh", "manganese oxyhydroxide MnOOH", "1310-98-1"),
    ("mercury", "mercury", "7439-97-6"),
]

MIXTURE_RECORDS = [
    ("partialMolarVolume_KOH", 17.8e-6, U_MOLVOL,
     "KOH partial molar volume in the electrolyte (17.8 cm3/mol printed)"),
    ("partialMolarVolume_K2ZnOH4", 67.0e-6, U_MOLVOL,
     "K2Zn(OH)4 partial molar volume in the electrolyte (67.0 cm3/mol printed)"),
]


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


def ensure_artefact(cat, iri, label, uses_source=True):
    if any(x.get("iri") == iri for x in cat.get("lines", [])):
        print(f"artefact exists: {iri}")
        return
    body = {"iri": iri, "type": "Data", "label": label, "uses": [ONT]}
    if uses_source:
        body["uses_data_source"] = [SRC]
    st, out = req("POST", "/api/catalogue/new", body)
    if st != 200:
        fail(f"artefact creation {iri}", st, out)
    print(f"artefact created: {iri}")


def stamp_subject(iri, key):
    gl = quote(iri)
    st, out = req("PUT", f"/api/data/subject?graph={gl}",
                  {"subjectKey": key})
    if st != 200:
        fail(f"subjectKey {iri}", st, out)


def write_records(iri, records):
    gl = quote(iri)
    for label, value, units, note, loc in records:
        rec_iri = f"{iri}#{label}"
        st, out = req("PUT", f"/api/data/quantity?graph={gl}", {
            "iri": rec_iri, "label": label, "unitVector": units,
            "feedsVariable": [],
        })
        if st != 200:
            fail(f"quantity {label}", st, out)
        st, out = req("PUT", f"/api/data/quantity/values?graph={gl}",
                      {"iri": rec_iri, "values": {"": float(value)}})
        if st != 200:
            fail(f"values {label}", st, out)
        query = urllib.parse.urlencode({"graph": iri, "record": rec_iri})
        st, current = req("GET", f"/api/provenance/links?{query}")
        if st != 200:
            fail(f"provenance read {label}", st, current)
        locations = list(current.get("locations") or [])
        if loc not in locations:
            locations.append(loc)
            st, out = req("PUT", f"/api/provenance/links?graph={gl}",
                          {"record": rec_iri, "locations": locations})
            if st != 200:
                fail(f"provenance link {label}", st, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run:
        print(f"system artefact: {len(SYSTEM_RECORDS)} records")
        for frag, *_rest in INTRINSIC_SPECIES:
            print(f"intrinsic artefact: {frag}")
        print(f"mixture artefact: {len(MIXTURE_RECORDS)} records")
        return

    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue read", st, cat)

    # --- 1. provenance locations (R-DATA-7 granularity) ---
    gl_src = quote(SRC)
    for frag, locator in (
            ("tableI", "Table I, p. 19 — geometric parameters"),
            ("tableII", "Table II, p. 19 — physical parameters")):
        st, out = req("PUT", f"/api/provenance/location?graph={gl_src}", {
            "iri": f"{SRC}#{frag}",
            "locator": locator,
            "extraction_fidelity": f"{ONT}#provfid_verified",
        })
        if st != 200:
            fail(f"location {frag}", st, out)
    print("tableI/tableII SourceLocations minted")

    # --- 2. register the solid/liquid species ---
    gl_sp = quote(SPECIES)
    st, current = req("GET", f"/api/species/species?graph={gl_sp}")
    if st != 200:
        fail("species read", st, current)
    have = {c["iri"] for c in current.get("components", [])}
    additions = []
    for frag, label, cas in NEW_SPECIES:
        iri = f"{SPECIES}/Component_{frag}"
        if iri not in have:
            additions.append({"iri": iri, "label": label,
                              "casNumber": cas, "inChI": ""})
    if additions:
        doc = {
            "components": (current.get("components") or []) + additions,
            "allocations": current.get("allocations") or [],
            "reactions": current.get("reactions") or [],
        }
        st, out = req("PUT", f"/api/species/species?graph={gl_sp}", doc)
        if st != 200:
            fail("species PUT", st, out)
    print(f"species scheme: +{len(additions)} components "
          f"({len(NEW_SPECIES)} solid/liquid checked)")

    # --- 3. species-keyed intrinsic artefacts ---
    st, cat = req("GET", "/api/catalogue")
    if st != 200:
        fail("catalogue re-read", st, cat)
    for frag, species_label, cas, aggstate, recs in INTRINSIC_SPECIES:
        iri = f"https://w3id.org/promo/{frag}"
        ensure_artefact(cat, iri, f"{species_label} intrinsic properties")
        key = f"{ONT}#{aggstate}|{cas}"
        stamp_subject(iri, key)
        write_records(iri, [(l, v, u, n, LOC2) for l, v, u, n in recs])
        print(f"{iri}: {len(recs)} record(s), key {aggstate}|{cas}")

    # --- 4. mixture-keyed partial molar volumes ---
    ensure_artefact(cat, MIX, "KOH-zincate electrolyte intrinsic properties")
    stamp_subject(MIX, MIXTURE_KEY)
    write_records(MIX, [(l, v, u, n, LOC2) for l, v, u, n in MIXTURE_RECORDS])
    print(f"{MIX}: {len(MIXTURE_RECORDS)} records, mixture key")

    # --- 5. the system-characterisation artefact ---
    ensure_artefact(cat, SYS,
                    "Duracell AA system characterisation "
                    "(Podlaha 1994 Tables I+II)")
    stamp_subject(SYS, SYSTEM_KEY)
    write_records(SYS, [(l, v, u, n + f" [{g}]", loc)
                      for l, v, u, n, loc, g in SYSTEM_RECORDS])
    print(f"{SYS}: {len(SYSTEM_RECORDS)} records, "
          f"system key {SYSTEM_KEY}")
    print("done — save with ./dev.sh save when satisfied")


if __name__ == "__main__":
    main()
