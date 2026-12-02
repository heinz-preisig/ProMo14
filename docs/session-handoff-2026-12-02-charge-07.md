# Session handoff — 2026-12-02 (evening): charge_07 verified

**The EMF is derived, not authored.** charge_07 — the affinity-driven
battery — discharges with the terminal voltage *emerging* from
formation thermochemistry, the solid state of charge depleting, and
species conservation exact to machine precision.  This closes the
scoping opened in the morning session (see
`session-handoff-2026-12-02.md` for the charge_06 half-cell lineage).

Companion design record: **`docs/charge-07-design.md` — the "DESIGN
RECORD" section is the authoritative as-built documentation** (sign
conventions, values, indexing, tripwires).  This handoff is the
narrative + reproduction path.

## Verification numbers (600 s discharge through the 3 Ω lamp)

- **EMF emerges**: Vterm 1.363 → 1.314 V under load, against the
  1.5 V formation-data OCV.  The slide is the Nernst response to
  depleting SOC — the honest-mu chain feeding back into affinities.
- **SOC depletion**: `M` and `X` mirror-deplete `1e-2 → 7.26e-3`
  (−27 %), `MX` grows `1e-4 → 2.84e-3` — cell reaction `M + X → MX`.
- **Conservation exact**: `X+MX` drift 8.7e-18 (machine precision),
  ion-total drift 1.3e-8.  Solids immobile, no leakage into the
  conductors.
- Reproduce:
  ```bash
  ./dev.sh start
  uv run python scripts/author_charge_07_values.py   # idempotent
  # export + run:
  curl -s -X POST "http://localhost:8000/api/instantiate/code/export?graph=...&target=python" \
       -H 'Content-Type: application/json' -d '{"name":"charge_07"}'
  uv run --no-project --with numpy --with scipy python \
       data/generated/charge_07___affinity_surface_battery/run.py
  ```

## What was built (one paragraph)

Per electrode interface the double layer is a **triple**
`dl_metal — dl_surface — dl_elyte` (user-ruled surface entities).
The surface is thin — no inventory, no transport — and **stateless**
(`base_equation=null`, empty states).  Each phase computes a partial
affinity over its own species (`Apart := reduceSum(nu·chemPot_el, S)`);
the surface assembles the de Donder affinity
`Afi := z_e·F·phi − (Apart_m + Apart_e)` and applies the linear NET
law `xi := L_aff·Afi`.  Production `r := nu·xi` crosses back into both
phases by identity over access arcs — exact interface conservation by
stoichiometry.  `chemPot0` formation values are the model's only
energy source; `nu` is `[N,S]`-indexed per-node stoichiometry.
Scripts: `author_charge_07_species.py`, `_library.py`, `_surface.py`,
`_model.py`, `_values.py` — all idempotent.

## Backend changes in this commit

1. **`builder.py` — access-carrier binding** (the significant one):
   ports riding `reference` arcs now bind **once** across all access
   contacts, with identity candidates hoisted above token-comparable
   substitutes globally.  Before, node-indexed ports emitted one
   binding per contact — correct for transport coupling, wrong for
   §57 identity reads: the surface's two access arcs each spuriously
   demanded every port (effort-unavailable on the contact that can't
   supply, substitute-ambiguity where only comparable vars are
   visible).  Regression test
   `test_access_arc_surface_triple_binds_once_per_identity` in
   `test_builder.py` — a metal/surface/elyte triple fixture.
2. **`ontology/service.py` — capabilities POST**: entity-type POST
   accepted `capabilities` but never wrote the `promo:capability`
   triples — silently dropped, blocking `species_source` grants.
   Now forwarded to the store.

608 backend tests pass (`uv run pytest backend/ -x -q`).

## Tripwires worth remembering (all in the design record too)

- **Equation ownership is graph-scoped.**  Moving an equation
  between variables whose homes differ (ontology-resident `V_115`
  vs library `V_93` — there are TWO variables labelled `r`) needs
  the *owning* graph as editable target.  Otherwise the stale copy
  persists, and same-IRI keying in closure makes it win —
  invisible candidates, unclosable assignments.
- **The closure service re-closes and prunes.**  Sequence entries
  that don't resolve at PUT time are silently dropped — additions
  made during a broken window vanish.  Fix the underlying
  resolution first, then re-add.
- **Unlock dance exactness**: stripping a reference to edit a
  structurally locked variable must use the *normalized* rhs text
  (the server drops network qualifiers in self-network positions).
  A mismatched replace is a silent no-op — the PUT returns 200 with
  nothing changed.
- **Species-union zero rows are lethal.**  The species index binds
  the entity type's union across occurrences, so both metal nodes
  carry `{M,X,MX}` rows.  Exact-zero inventory gives `chi=0`,
  `ln chi = −∞`, `nu=0 × (−∞) = NaN`.  Use epsilon traces
  (`1e-12`) — `nu=0` kills the finite product exactly, conservation
  unaffected.
- **`L_aff` stiffness is load-bearing.**  `5e-12` leaves the
  interface kinetic-limited and Vterm collapses to ~0.1 V under
  load; `5e-10` pins near equilibrium.
- **Stale `instantiated` entries enter the par contract** even when
  no equation uses them (`k_ct`/`eta_eq`/`no` had to be pruned).
- Emitted state slots follow the index-declared species order
  (`M,MX,X`), not alphabetical or authoring order — read
  `model_data.json` `ics` before interpreting trajectories.

## Open threads (documented in the design record)

- Butler–Volmer as the alternative rate law; temperature-dependent
  formation data.
- charge_03/05/06 re-verification against the renamed `chemPot`
  family (the rename rewrote shared equations in place).
- The species-artefact reactions `R_an`/`R_ca` are documentary in
  this variant — the activation cascade is bypassed since the
  affinity drives the extent directly; the `Q`-indexed general
  frame (`Ko`/`xi`/`E_49`) remains for multi-reaction futures.
- Value-cell ergonomics: the union-fill requirement (zero/epsilon
  rows for absent species) is machinery the user shouldn't have to
  know about — candidate for a fill-rule pattern default.

---

## Addendum — the `r` disambiguation and label safeguarding (same evening)

The postmortem conversation ruled that the `r` collision itself had to
go, plus two safeguarding gaps had to close.  All landed:

### The rename

Two genuinely different quantities shared the label `r` — the
**position vector** (`V_115`, physical, geometry foundation) and the
**reaction production rate** (`V_93`, reactions).  Renamed per user
ruling: `position` and `reacRate`.  The exercise surfaced a fact worth
remembering: **references are IRI-keyed, not label-keyed** — the
stored equation bodies re-render with current labels, so the rename
propagated to all seven referencing equations (`E_6`, `E_78`, `E_79`,
`E_80` → `position`; `E_50`, `E_99`, `E_102` → `reacRate`) with zero
manual equation edits.  charge_07 re-verified clean after the rename
(0 instantiation problems, initial solve ok, audit 0 errors).

### The safeguarding (both pieces user-approved)

1. **Audit advisory** — the consistency report gains
   `label_overlaps`: same label across *different* networks.  Legal
   by design (network qualification disambiguates) but treacherous —
   unqualified references resolve by network-tree distance, and
   label-keyed tooling outside the resolver picks one arbitrarily.
   Distinct from the forbidden same-`(network,label)` `collisions`.
2. **Write-path warning** — variable POST/PUT returns an
   `X-Label-Overlap` header naming the conflicting variables when the
   label already exists in another network.  Non-blocking, visible to
   scripts exactly at authoring time — the moment the incident could
   have been prevented.  (Fixture subtlety: `root` canonicalises to
   `universe` at write time; warnings cite canonical networks.)

Both regression-tested; 610 backend tests pass.

### What the audit now permanently shows

Two remaining heritage overlaps, visible for future ruling:
`N` (physical `V_85` / reactions `V_86`) and `y` (control `V_76` /
physical `V_129`).  Same treatment applies if ruled — scan
referencing equations first for blast radius, though the IRI-keying
makes renames cheap.

### One correction to the record

The design doc's worry that `chemPot0 + R·T·ln(chi)` had become a
separate variable proved unfounded on inspection: `chemPot` (`V_35`)
carries both `E_5: ParDiff(U,n)` (fundamental definition) and `E_115`
(constitutive ideal-mixing alternative) — the equation-alternatives
discipline held.  `chemPot0`/`chemPot_el` are genuinely distinct
quantities and correctly separate variables.

Commits: `58577b7` (the rename), `d0223f4` (the safeguarding).
