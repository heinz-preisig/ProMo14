# cell-01 — minimal electrochemical cell on the entity foundation

**Status: design draft (2026-12-04)** — Tier D of
`docs/README.md`: living while the design is open, converts to a
narrative record when the cell is built.  First model built on
`entity-foundation-draft.md`; intended as a demonstration of the
architecture's ability to model interfacial structure explicitly.
Not yet implemented.

## 1. Purpose and scope

The simplest system that exercises every architectural mechanism:
one electrolyte, two electrodes, reactions, thermal effects.
Deliberately a *demonstration* — entity-level honesty over compactness.

In scope: species, charge, dynamic energy (temperature emerges),
interfacial double layers as explicit three-point structures,
discharge through an external load.
Out of scope: momentum, pressure dynamics, spatial resolution
(single lumps everywhere — refinement ladder comes after).

## 2. Entity inventory

Per electrode `x ∈ {a (anode), c (cathode)}`:

| entity | class | state inventory | role |
|---|---|---|---|
| metal bulk `Mx` | volume | n (solid species), Z_mx, U | electron reservoir, plate supply |
| left plate `Px_m` | point capacity | n (small), Z, U | double-layer metal plate |
| middle `Xx` | point capacity | n (small), Z, U | conversion locus / reaction plane |
| right plate `Px_e` | point capacity | n (small), Z, U | double-layer electrolyte plate |
| electrolyte bulk `E` | volume (one, shared) | n (ions), Z, U | ion reservoir |

Circuit and boundary:

| entity | class | role |
|---|---|---|
| electronic leg `Lx` ×2 | transport | metal bulk → plate electron supply |
| ionic leg `Dx` ×2 | transport | electrolyte bulk → plate ion supply |
| external legs ×2 | transport | metal bulks → external circuit |
| load | conversion/transport | dissipative resistance, the drain |
| ground | environment | potential reference + charge closure |
| room | environment | thermal reference |
| heat leg | transport | cell → room heat removal |

## 3. Topology

```
        external circuit:  Ma — leg — load — leg — Mc
                          |                        |
                        ground (reference)        room (thermal, via heat legs)

anode:    Ma —La— Pa_m ~~ Xa ~~ Pa_e —Da— E —Dc— Pc_e ~~ Xc ~~ Pc_m —Lc— Mc  :cathode
                (~~ = conversion arcs through the middle capacity)
```

- the interface triple `Px_m — Xx — Px_e` is the explicit double layer
- each plate couples to its bulk through a short transport leg
- species transport carries charge in all legs; conversion only in
  the middle capacities; no naked charge flux anywhere

## 4. State inventory per capacity (the audit checklist)

Every capacity carries {nᵢ (moles), Z, U} — ruled moles primitive,
Z symbol, charge derived-in-principle / primitive-at-interfaces.
Balance equations: dn/dt, dZ/dt, dU/dt = sums of fluxes/conversions.
Intensities T, μᵢ, φ derived from the energy surface, never primitive.

## 5. Energy surface — minimal honest content

- electrolyte: ideal mixing + formation terms + caloric (cp) +
  temperature-dependent transport (Podlaha Table III fits where
  applicable)
- solids: formation energies/entropies + caloric
- plates + middle: same structure, small inventories; capacitor term
  on the two plates jointly (charge separation energy)
- dissipation: legs ohmic (flux × driving force), interfaces
  affinity × conversion rate; reversible T·ΔS reaction heat emerges
  from formation entropies — not patched

## 6. Verification ladder (each rung a regression test)

1. **structure**: /model clean, species distribute, all ports bound
2. **inert**: no reactions — conservation of every species, charge,
   energy under any transient perturbation
3. **thermal**: reaction off, temperature perturbation — heat flows
   to room correctly
4. **reactions on**: EMF appears at zero current (Nernst limit —
   affinity zero at equilibrium); discharge through load — terminal
   voltage, inventories deplete stoichiometrically, heat generation
   matches dissipation+reversible analysis
5. **refinement rungs**: subdivide electrolyte (ionic chain
   semantics test), then electrodes — the per-leg Kirchhoff question
   gets its minimal failing/passing cases here

## 7. Open choices for the user

- **chemistry**: reuse AA species (data exists, Podlaha-verified) vs
  a simpler pedagogical couple?  AA reuse costs nothing structurally
  and keeps the demonstration aimed at the real target.
- **external circuit detail**: minimal (metal—leg—load—leg—metal
  with ground in loop) vs any additional rails — recommend minimal.
- numeric scale of plate/middle capacities — order-of-magnitude
  initial guesses from physical double-layer values (µF/cm²).

## 8. Composition — the cell as five parts (2026-12-06)

The cell is built **compositionally** — this is the first real
exercise of the referenced-composite machinery (§22/§33/§58), chosen
over a flat build because retrofitting composition is painful and
standalone-testable parts de-risk the physics incrementally.

**Five parts, two and two mirroring plus the middle:**

```
 [anode-bulk]—[anode-interface]—[electrolyte]—[cathode-interface]—[cathode-bulk]
```

- **electrode-bulk** ×2 — volume with solid + electrolyte species
  inventories, electron reservoir.  Same structural type both sides.
- **interface** ×2 — the double-layer triple `P_m — X — P_e` with its
  conversion arcs.  Same structural type both sides.
- **electrolyte** ×1 — the bulk ionic conductor.

**Fault-line logic.**  The seams are all *within one material phase*:
bulk↔interface is metal-side transport, interface↔electrolyte is
ionic transport.  The two intimate two-sided couplings — the
capacitive plate pairing and the conversion stoichiometry spanning
phases — live *inside* the interface composite and never cross a
composite boundary.  Conversion arcs as ports would be a bad shape;
here they cannot occur.

The electrolyte composite is deliberately clean — a bulk conductor
with two transport ports — so the electrolyte-subdivision refinement
rung (§6 rung 5) becomes purely internal evolution of one composite,
invisible to the rest.

**Why separate bulk and interface composites rather than half-cell
bundles:** reuse granularity.  The interface triple is one structural
type; the bulk is another; each is independently reusable and
independently testable.  An interface alone against phantom bulk +
phantom electrolyte *is* the classical half-cell measurement setup —
the phantom closure reproduces the configuration the literature data
was measured in.

**Chemistry is per-occurrence content** — the same composite types
serve both sides because chemistry is placement, not structure.  The
requirement and placement-override mechanism are ruled in
`behaviour-linker-design-discussion.md` §58.  §61 refines the means:
reaction activation is presence-derived, so occurrence chemistry is
controlled through allocation/permeability placements and effective
species-scheme/data pins rather than per-reaction hosting licences.

**Metal-side supply refinement.**  The first build's short metal-side
transport leg is only an interim lumped supply abstraction; the honest
refinement is a moving reaction front on the metal side (user-confirmed
2026-12-06, BL §61).  Its representation is downstream machinery, not a
change to the interface's conversion semantics.

**Initial material loading is occurrence content.**  The cell is
assembled with its contents in place — there is no reservoir and no
continuing feed.  What each part holds at assembly is initial loading:
amount-layer data, represented either as a time-zero injection or as
initial-condition content — alternative representations of the same
inventory, never additive (BL §61).  Like the chemistry placements,
the loading differs per occurrence: anode and cathode bulks share one
structural type but are filled differently.  Presence never carries
the amount — how presence seeding interacts with the loading
representations is open machinery (`species-status.md`, Open/deferred).

**Build order** — part by part, standalone-verified up the §6 ladder
before integration:

1. one interface + one bulk, zinc chemistry, phantom electrolyte;
2. the cathode occurrences (chemistry overrides);
3. the electrolyte composite;
4. integration — then the lamp circuit and thermal environment as
   further parts of the flashlight.

## Provenance

Design session 2026-12-04 continuing the entity-foundation rulings.
Predecessor analysis: `lumped-aa-model.md` (aa_01 calibration,
aa-fv3 machinery boundary).
