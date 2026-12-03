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

## Open design question — the indexed quadratic form

The test writes the binary mixture scalar-per-component (`n_c`,
`n_h`).  The general mixture form is the quadratic sum

    A2 = Σ_i Σ_j n_i n_j √(a_i a_j) (1 − k_ij)     k_ij indexed [S,S]

which the current index algebra cannot express: the product `n·n` is
elementwise over the *shared* index (R-EQ-7), and a `[S,S]` matrix
carries the *same* index IRI on both axes — ordered-union semantics
cannot distinguish row from column, and there is no outer-product or
axis-renaming construct.  Options when this is ruled:

- distinct row/column index structures over the same species set
  (compare ν indexed `[Q,S]` — different indices compose fine);
- an explicit `outer(a, b)` or contraction operation naming both axes;
- index algebra extended with renaming.

This is a language design decision, not a machinery limitation —
flagged here so it is ruled deliberately before mixture EOS authoring
goes beyond binaries.

## Authoring warnings (from the thesis read-out)

- **Never bake symmetry into the surface.**  Writing `Σ x·a·x`
  exploiting `a` symmetric yields gradients wrong w.r.t. `a` itself
  (Løvfall §7.6) — differentiation must be correct w.r.t. every
  variable, parameters included.
- The residual part must vanish at infinite volume — that is what
  makes the split into ideal + residual well-defined.
