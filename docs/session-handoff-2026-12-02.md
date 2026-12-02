# Session handoff — 2026-12-02

**The pocket light is lit.** charge_06 — the classical half-cell battery
variant — sustains discharge on verified numerics, after the session
convicted and fixed the missing physics (concentration-dependent
chemical potentials) and two emission-layer root causes.

Commits: `edb452d` (instantiate: IC-seeded solve), `4d90a4c` (data:
charge_06 + honest mu + E_51 fix).

## What was ruled

- **Two battery variants as separate models** (user, this session):
  `charge_06` classical — half-cell equilibrium potentials as
  per-interface data (`eta_eq`, `r := k_ct·(eta − eta_eq)`);
  `charge_07` derived — affinity from electrode-phase species
  (scoping open).
- **The honest path for concentration dependence** (user, this
  session): chemical potentials derive from the energy surface —
  mixing entropy, `mu := mu0 + R·T·ln(chi)` — not a classical
  shortcut.  Recorded as an amendment to design-principles §19.

## The blocking analysis (the why)

Both earlier variants blocked: the faradaic branch never engaged, lamp
dead within a second.  Decisive experiment — even pre-charging the
double layers into the correct charge-separated state re-blocked in
seconds: the dead state was a **true attractor**.  Mechanism: each
interface's fast faradaic feedback pins `eta` at its local equilibrium,
the metal potentials slave to the electrolyte potentials, and the
electrolyte internal field absorbs the entire interfacial EMF.  The
field could do this *for free* because with constant `mu` species
redistribution costs nothing (nanomoles suffice to hold 1.5 V).

Physical comparison: sustaining a bulk field of 1.5 V in a real
electrolyte requires Boltzmann concentration gradients costing
`zF·ΔUe` ≈ 145 kJ/mol — ratio e⁵⁸ — impossible with finite inventory.
So in reality the EMF has nowhere to hide and must appear at the
terminals.  **The concentration dependence of `mu` is not optional
physics** — it is what gives the electrolyte free-energy stiffness.

## What was authored

- `scripts/author_charge_06_halfcell.py` — `eta_eq` (V_161 [N]),
  `E_r_ct_halfcell`, fork `library/assignments-halfcell` (15
  assignments, all closed), `model-charge-6` verbatim clone of
  charge_05 topology.  mu zeroed, eta_eq 0/+1.503 V anode/cathode.
- `scripts/author_charge_06_honest_mu.py` — `chi` (V_162 [N,S], mole
  fraction; `x` was taken by the spatial coordinate — label namespaces
  are flat per network), `mu0` (V_163 [N,S] reference datum),
  `E_chi_mix`, `E_mu_ideal`.  Fork electrolyte assignments insert both
  before `E_mu_el`; `mu` leaves the instantiated list (now computed);
  `mu0`, `T`, `R` enter it.  `T` isothermal datum 293 K; `R` direct
  (const_F precedent).  **Species feed sealed** (`kDiffX` node 16 = 0)
  — a battery is a sealed cell; an open feed is a species bath that
  shorts the concentration dynamics.

## Verified numerics (600 s, Radau, clean emission)

- Sustained discharge: **479 mA / 697 mW**, terminal 1.453 V vs 1.503 V
  OCV (~50 mV internal sag), interfaces depolarised ±25 mV.
- Filament 2616 K steady.
- **Concentration polarization in evidence**: cathode DL strips
  (chi_A → 0.001) — transport-limited shuttle; species conservation
  exact; anode doubles, bulk mediates.

## Emission root causes fixed

1. **`E_51` horizon-form integral** (`[to, te]` — lone anomaly; all
   other accumulators running-form `[to, t]`): defeated the
   content-of-state passthrough, so species inventories emitted as a
   re-quadrature of the ODE slot — factor-(te−to) amplification in
   *all* emitted species dynamics (charge_03/05 included; blocking
   verdicts were equilibrium-invariant, timescales were distorted).
   Resolution: **bared to `Integral(dndt :: t in [to, t])`** — the
   `+ no` wrapper was the anomaly; the corpus semantics is
   slot-is-total with IC pins carrying initial content (cf. `H`).
   `no` (V_95) orphaned, harmless.
2. **IC-seeded t=0 solve** (`emit_python.py`): `fsolve` started at
   zeros — unevaluable once inventory-derived nonlinearities exist
   (`chi = 0/0`).  The emitted `initial()` now seeds pinned state
   slices from their IC tables; `_solve_balance` accepts a seed.
   607 backend tests pass.

## Open threads

- **charge_07 scoping** — electrode-phase species (mu0 becomes
  formation data), the electron's representation vs the DL-pair
  single-family ruling, affinity law replacing the eta_eq anchor.
- `run.py` still hardcodes `(0, 1)` — the `te` value cell never reaches
  the generated driver (pre-existing emission gap, noted before).
- charge_03/05 re-emit corrected math on next export (no action
  needed; behavior changes quantitatively).
- Initial-transient formation physics: the qel=0 start is a
  manufacturing artifact; the formed-state pathway (formation protocol)
  is unexplored.
