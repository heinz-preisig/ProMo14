# EOS authoring — the SRK worked example

Guidance tier.  The first complete equation-of-state case exercised
against the §19 differentiation machinery:
`backend/equation/test_srk.py` — the two-part Helmholtz surface for
the CH₄–H₂S mixture of Løvfall (2008) Appendix B, authored as parsed
source text with real SI units, differentiated through the full
pipeline, verified against finite differences for both species.

## The construction — why "two EOS" is really three relations

Every reference-quality EOS composes the Helmholtz surface
additively in its natural variables `(T, V, n)`:

    A(T,V,n) = A_ideal(T,V,n) + A_residual(T,V,n)

but the count of ingredients is three:

1. **Caloric ideal-gas correlation** (substance-specific): `cp°(T)`
   polynomial plus formation `H0`, `S0` — tabulated *at reference
   pressure* `p°`.  `p°` is a fixed datum, not a variable.
2. **Residual/departure part** (substance-specific): the integrated
   cubic.  A pressure-explicit EOS becomes a Helmholtz contribution
   through `A^res = ∫(nRT/V − p) dV` at constant `T,n` — for SRK this
   integrates in closed form to the logarithmic terms; what gets
   authored is the already-integrated form.
3. **The ideal gas law** `pV = nRT` (universal, parameter-free):
   converts the pressure-referenced ideal-gas entropy into volume
   coordinates (`p = nRT/V` substitution inside `ln(nRT/(V·p°))`).
   Without it the ideal part cannot even be stated in `(T,V,n)`.

Only relations 1–2 carry parameters, which is why the literature
counts "two EOS".

## What the test proves

- The whole composition passes the write-path unit check with real SI
  units — `ln` arguments dimensionless throughout, the `[S,S]` mixing
  arithmetic consistent end to end.
- `mu = ParDiff(A, n)` survives: substitution inlines the definition
  chain (~25 intermediate equations), differentiation applies the
  chain rule through `ln`, `sqrt`, products and the mixing quadratic
  form, and the derived tree numerically matches finite differences
  of the authored surface — for *both* species (the cross-interaction
  `(1−k12)` term differentiates correctly in both directions).

## Constants under R-EQ-1

The parser admits no numeric literals, so every constant of the EOS
is a constant-class variable: `0.42748`/`0.08664` (SRK model
constants), the `1` in `(1 − sqrt(Tr))`, the `1/2, 1/3, 1/4` of the
`cp` integrals, `R`, `p°`, `T0`.  This is the exact shape EOS
authoring takes in the library: the EOS is symbolic algebra over
declared constants; the numbers live in the constant records /
instantiation data.

## The indexed quadratic form — RULED 2026-12-03 (R-EQ-15/16/17)

The test writes the binary mixture scalar-per-component (`n_c`,
`n_h`).  The general mixture form is the quadratic sum

    A2 = Σ_i Σ_j n_i n_j √(a_i a_j) (1 − k_ij)     k_ij indexed [S,S]

which the index algebra could not express before the ruling: the
product `n·n` is elementwise over the *shared* index (R-EQ-7), and a
`[S,S]` matrix carries the *same* index IRI on both axes.

**Ruled: same-element-space copies + `view`, no outer product.**  The
analysis that shaped the ruling:

- **No naked outer product is needed.**  `√(a_i a_j) = √a_i·√a_j`
  factorizes exactly, so with `y = n·√a` (elementwise) the form is a
  quadratic form in the matrix `(1−k)`: `y·((1−k)·y)` — two nested
  single-axis matrix-vector contractions, no rank-3 object.  The
  factorization is a property of the geometric-mean combining rule,
  but even non-factorizable rules (van der Waals one-fluid,
  Wong–Sandler) produce pair constructions only *inside contraction
  bodies*.
- **`k_ij` is irreducibly matrix-typed data** — one number per
  species pair, valued at instantiation — so two distinguishable
  same-set axes are required regardless of the algebra.
- The matrix is declared over copies `S`, `S'` (distinct IRIs, same
  element set, ontology same-element-space predicate — R-EQ-15);
  vectors move between axes through `view(y, S, S')` (R-EQ-16), and
  the contractions are ordinary `reduceSum`s — zero new contraction
  machinery.
- Differentiating the form w.r.t. `n` must produce the correct
  Hessian structure (`[S,S']` by construction) — Kronecker deltas
  carry axis-copy identity (R-EQ-17).

Implementation is deferred to the first consumer (mixture EOS beyond
binaries or the Legendre Hessian layer); rationale in
`design-principles.md` §8.

## Authoring warnings (from the thesis read-out)

- **Never bake symmetry into the surface.**  Writing `Σ x·a·x`
  exploiting `a` symmetric yields gradients wrong w.r.t. `a` itself
  (Løvfall §7.6) — differentiation must be correct w.r.t. every
  variable, parameters included.
- The residual part must vanish at infinite volume — that is what
  makes the split into ideal + residual well-defined.
