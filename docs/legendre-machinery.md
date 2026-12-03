# Legendre-transform machinery — the Løvfall thesis read-out

Guidance for the future §19 layer: gradients of Legendre-transformed
energy surfaces in *transformed coordinates*.  Source: B. T. Løvfall,
*Computer Realization of Thermodynamic Models Using Algebraic Objects*
(NTNU PhD thesis 2008:323) — the RGrad language.  This document is
guidance, not normative: it records what the thesis proved, what to
copy, and what ProMo14's architecture already does better.

## What the thesis proved

**Algebraic closure.** A small grammar (sums, products, λ-functions)
is closed under differentiation: every construct's gradient stays
expressible in the same grammar, so arbitrary-order gradients exist
(§6.3).  ProMo14's grammar is bigger (`Integral`, `SolveRoot`, `max`),
so full closure is impossible — our honest refusals (R-EQ-12) are the
correct stance for a richer language.

**The Appendix A scheme.** For `f(r,t)` with `r` transformed away,
`g = f − f_r·r`, gradients in transformed coordinates `(σ,θ)` are
rational in the **inverse Hessian block** `f_rr⁻¹`:

- `g_σ = −r`, `g_θ = f_t` — the classic duality
- `g_σσ = −f_rr⁻¹` — the Hessian inverse enters at second order
- third order: forms like `g_σσσ = f_rr⁻¹·f_rrr·f_rr⁻¹·f_rr⁻¹`,
  needed for tricritical points and phase-boundary Taylor expansions

The conversion rules `h_r = h_σ·f_rr`, `h_t = h_θ + h_σ·f_tr` are the
coordinate-pullback identities all of this follows from.

**Applications that motivate it** (thesis ch. 3–4): phase-stability
testing universal across phase/component counts via Legendre
formulation; critical/tricritical criteria independent of component
count; Taylor expansion of two-phase boundaries.  The third-order
gradients are not academic — stability criteria need them.

## What to copy

- **δ as algebraic object** (thesis eq. A.5 already uses it) —
  convergent with our `KroneckerDelta` design; validated.
- **Constants from differentiation fold into the expression** — they
  solved the same `NumericConstant` problem the same way.  Validated.
- **Memoize + CSE before codegen.**  They unify duplicate expressions
  by string comparison in repeated passes — *up to eighteen* to
  convergence.  Repeated differentiation produces massive sharing;
  naive tree duplication explodes emitted-code size.  Our
  `differentiate()` re-derives fresh — fine at first order, will need
  common-subexpression elimination at second order and up.
- **Rationals stay symbolic until export** — their Ruby `1/2 → 0`
  trap.  We sidestep (string-valued `NumericConstant`), but never let
  host arithmetic touch them.
- **Units checked at construction** — "errors pinpointed before any
  calculations were made".  Convergent with R-EQ-4.

## What NOT to copy — we are already ahead

- **The inverse Hessian lives outside their grammar** ("impossible to
  introduce a general inversion procedure because of its
  multidimensional nature"), so they built a special-purpose
  side-channel: implicit systems as three arrays `[matrix][+terms][−terms]`,
  hand-coded first/second-order gradients, solve deferred to export.
  **ProMo14 has implicit solves first-class** — `SolveRoot`.  The key
  algebraic fact: differentiating `A·x = b` implicitly yields
  `A·x′ = b′ − A′·x` — *the matrix is unchanged*, the linear-system
  form is preserved.  So `x = f_rr⁻¹·rhs` never needs to be a literal
  inverse: it is `SolveRoot(f_rr·x − rhs)`.  Transformed-coordinate
  gradients can live *inside* our grammar where RGrad's couldn't.
  The current refusal of differentials-through-`SolveRoot` in
  `evaluate.py` is exactly the seam this machinery would fill.
- **Positional correspondence fragility** — their λ-argument order
  "cannot be checked" (§7.3).  Ours is IRI-keyed throughout.
- **No inverse transforms, silently wrong** — transforming twice with
  the same variable generates erroneous results they admit they cannot
  prevent.  Any ProMo14 design must make re-transformation a hard
  error.

## The symmetry pitfall (§7.6) — an authoring rule

Exploiting `a` symmetric when writing `f = Σ x·a·x` yields gradients
correct w.r.t. `x` but **wrong w.r.t. `a`**.  When EOS authoring
begins: never bake symmetry assumptions into how a surface equation is
written — differentiation must be correct w.r.t. *every* variable,
parameters included.  This is an authoring rule, not a machinery rule;
it belongs in the EOS authoring guidance when that exists.

## Gaps to close when this layer is built

- **r/t partition metadata** — nothing today marks which natural
  variables of an energy surface are transformable.  Per the
  semantics-in-ontology rule this is ontology content (a
  classification on the transformable subset), not code.
- **Implicit differentiation of `SolveRoot`** — the rule above,
  matrix unchanged.
- **CSE/memoization** in `differentiate`/`evaluate` before
  higher-order work.
- **Deeper simplification** — forms like A.58 must collapse or emitted
  code is unreadable.
- **Re-transformation guard** — hard error, unlike the thesis.
