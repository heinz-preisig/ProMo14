# Session handoff — evening 2026-12-03

**Provenance is now operational, CoolProp is backfilled, and the
Podlaha AA-cell parameter tables II–V are visually verified.**  The
remaining blocker before electrochemical library curation is semantic,
not extractional: Table IV requires a ruled piecewise-expression
construct.

This is an append-only evening record.  It supersedes the open-items
part of `session-handoff-2026-12-03.md` without rewriting it.

## Commits in this session

- `003222c feat(provenance): add authoring API and adapter support`
- `a560e6e data: author first data sources and CoolProp provenance`
- `d539b36 build(ocr): add optional tesseract python dependencies`
- `a6bdfa3 data: verify Podlaha table II extraction`
- `4e35ba4 data: verify Podlaha table IV correlations`
- `0ddb654 data: verify Podlaha binary and heat tables`
- this handoff commit

At the time of writing the backend suite had last been run after the
provenance API changes: **663 passed**.  Later commits changed only
OCR/data/documentation state, not backend code.

## Provenance machinery now exists

`backend/core/provenance.py` is mounted at `/api/provenance`:

- `GET/PUT /source` — read/replace `promo:DataSource` citation, DOI/URL,
  source type, licence, retrieval date.
- `PUT /location` — create/replace a `promo:SourceLocation` with
  locator, extraction fidelity, optional fit quality.
- `GET/PUT /links` — read/replace `promo:provenance` links for a record.

The API validates source type/fidelity/fit-quality values against the
ontology-seeded provenance-axis instances.  Links are refused when the
owning `DataSource` is not pinned by the editable artefact.
`uses_data_source` is now exposed at catalogue artefact creation.

Regression coverage: `backend/core/test_provenance_api.py`.

## Live provenance state

Persisted in `data/*.trig`; mutate only through the API.

### CoolProp

- DataSource: `https://w3id.org/promo/source-coolprop`
- Type: `DatabaseSnapshot`, CoolProp 8.1.0, PyPI URL, MIT licence
- Location: `...#methane_json`, `Verified`, `Fitted`
- The library pins the source through `promo:usesDataSource`.
- **97/97** methane variable/equation subjects have
  `promo:provenance` links to `...#methane_json`; no dangling subjects.

The links are record-level, not network-level.  This is deliberate:
the shared library `physical` network contains unrelated records, so a
network-level default would over-attribute them.  Network-level links
remain appropriate only when every record in that network scope truly
shares the source.

`import_coolprop.py` now accepts `--source`.  It accepts either a
SourceLocation IRI or a DataSource IRI with exactly one location,
validates it before mutation, ensures the library pin, and merge-writes
provenance for both newly authored and already existing records.  A
second backfill run is a no-op.

### Podlaha & Cheh 1994

- DataSource: `https://w3id.org/promo/source-podlaha-1994`
- Correct citation identity: JES 141(1) 15, DOI `10.1149/1.2054677`,
  **Part V — High Discharge Rates** (not Part I).
- Locations now present and all `Verified`:
  - `#tableII` — Table II, pp. 19–20
  - `#tableIII` — Table III, p. 20
  - `#tableIV` — Table IV, p. 20
  - `#tableV` — Table V, p. 20

No library records have yet been curated from Podlaha, so there are no
Podlaha provenance links yet.  The verified extraction is in
`docs/aa-cell-data.md`.

## OCR/PDF verification results

The Podlaha PDF was found in the local Dropbox tree, rendered at 400
dpi, and checked visually.  Important corrections now in
`docs/aa-cell-data.md`:

- Table II:
  - `k⁰_x = 0.005`, not `0.9`
  - `Q₀ = 2.59 Ah`, not `3.6`
  - cathode active mass `8.39 g`, not `8.9`
  - anode-reaction `α_a = 0.75`, not `0.9`
  - `n = 236` is the sensitivity-analysis comparison count, not an
    electron count
  - `ε⁰_Hg = 0.009` and `σ_Hg = 1.06×10⁴`, not separator values
  - `D_b,b = 6.9×10⁻⁶ cm²/s` is the zincate diffusion coefficient;
    Fig. 22 writes the same quantity as `D_K2Zn(OH)4`
- Table III:
  - conductivity coefficients corrected to `4.8581×10⁶` and
    `2.1437×10⁸`
  - diffusion exponent uses `C^1.5` and `C²` in its final concentration
    terms
  - full density, `γ_KOH`, and molality polynomial fits transcribed
  - sanity at `C_OH = 0.007 mol/cm³` (~7 M): conductivity
    `0.669 S/cm`, `D_KOH = 2.77×10⁻⁵ cm²/s`, density `1.347`,
    molality `7.017`
- Table IV:
  - piecewise solubility/conductivity transcribed with printed endpoint
    strictness
  - activity equations corrected; in particular the final molality sum
    in `ln γ_K2Zn(OH)4` is **not squared**
- Table V: all heat-transfer values match print.

Two caveats must survive curation:

1. Table II prints `K_eq (mol/cm³)`, while the List of Symbols prints
   `(mol/cm³)²`.  Do not resolve this silently; inspect the
   precipitation-rate equation and dimensional convention.
2. Table IV conductivity uses strict interior inequalities.  Equality
   at exactly `3.7×10⁻³` or `9.0×10⁻³` is not assigned by the printed
   branches.

## Immediate next decision — piecewise expressions

Table IV cannot be curated honestly into the current expression
language because it is genuinely piecewise.  Do not encode it with
`max/min` tricks or a smoothed approximation without a ruling; that
changes the mathematics and interacts badly with differentiation.

A proper design/ruling should cover:

- branch conditions as symbolic relations
- branch ordering or explicit non-overlap semantics
- behaviour at gaps and boundary equality
- units checking across branch results
- evaluation and codegen
- differentiation inside branches and explicit treatment/refusal at
  boundaries
- parser/editor representation, not only backend triples

Until that ruling exists, extract constants and non-piecewise empirical
correlations first, or keep Table IV as verified extraction notes only.

## Remaining literature/curation work

- ChemElectroChem 2024 is still not OCR-extracted.  The required OCR
  tools now exist (see machine setup below).
- Zhang & Cheh 1999 sensitivity results are only notes in
  `docs/aa-cell-data.md`; no Zhang DataSource artefact has been
  authored yet.
- ChemElectroChem 2024 likewise has no DataSource artefact yet.
- Table I geometry in `docs/aa-cell-data.md` was not given its own
  SourceLocation during this session; add one if it becomes curation
  input.
- Consider whether `fitQuality` should be set per table/location when
  the semantics are unambiguous.  It was deliberately left unset for
  the mixed Podlaha tables.
- Carryovers unchanged: R-EQ-15/16/17 implementation on first consumer,
  Legendre-layer gaps, reaction-domain equations, SHACL at publish
  boundary, behaviour-linker UI, multi-pin `usesSpecies`, cross-artefact
  consistency review.

## Another computer — required installation and bootstrap

### System packages

Ubuntu/Debian packages needed for the current repository workflows:

```bash
sudo apt update
sudo apt install -y git curl poppler-utils tesseract-ocr ocrmypdf
```

Notes:

- `poppler-utils` provides `pdftotext`/`pdftoppm`.
- `ocrmypdf` pulls Ghostscript and the PDF-native dependencies.
- No heavier table-extraction package is currently required.
- On this machine the verified versions were Tesseract 5.5.0,
  OCRmyPDF 16.13.0+dfsg1, Poppler 26.01.0.

### Python / uv

Install `uv` if absent:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then from the repository root install all locked Python extras:

```bash
uv sync --all-extras
```

The `ocr` optional extra is needed for Python-side OCR scripting
(`pytesseract`, `pillow`); the `dev` extra is needed for tests.
`uv.lock` is authoritative.

Useful checks:

```bash
uv run pytest backend/ -x -q
uv run python - <<'PY'
import pytesseract
print(pytesseract.get_tesseract_version())
PY
```

### Node / frontend

Node is managed through nvm and is not necessarily on `PATH`:

```bash
source ~/.nvm/nvm.sh
npm install
```

Only needed when rebuilding or developing frontend apps.  After any
frontend source edit:

```bash
source ~/.nvm/nvm.sh
npm run build -w @promo/<app>
```

### Repository data and services

`data/*.trig` is tracked for two-machine synchronisation.  On the
other machine, **pull; do not wipe-restart** or the synchronized store
content will be lost locally.

Start/check services:

```bash
./dev.sh start backend
./dev.sh status
```

The store is in memory.  Mutations are API-only and persist only after:

```bash
./dev.sh save
```

or `POST /api/ontology/save`.  Save before editing anything under
`backend/`, because uvicorn reload reconstructs the store from
`data/*.trig` and discards unsaved mutations.

### PDF inputs

The Podlaha PDF is **not in the repository**.  On this machine it was:

```text
~/Dropbox/checked_out/Research.Papers_and_Reports.2026.005_ProMo_Battery_simulations/Podlaha_1994_J._Electrochem._Soc._141_15.pdf
```

Copy or sync the PDFs separately on another machine.  The verified
numerical extraction itself is in `docs/aa-cell-data.md`; the PDF is
needed only for re-verification or further extraction.
