"""Code generation — render a checked expression tree to target languages.

The renderer walks the ``Checked`` tree produced by ``checker.check`` rather
than the raw AST: every node carries its inferred index-IRI list, which is
what the tensor operators need (e.g. the position of a reduced index inside
each operand determines the ``tensordot`` axes).

Targets:

- ``python`` — NumPy/SciPy-flavoured code; variables render as their
  ``internal_id`` (ADR-005: internal IDs are the code-generation name).
- ``matlab`` — MATLAB code targeting the ``MultiDimVar`` library
  (``@MultiDimVar``, Einstein-notation operators): ``einsum`` for
  index-preserving/expand/reduce products, ``reducesum``/``reducemult`` for
  index reductions — all keyed by index *labels* (the ``internal_code``
  aliases), not axis positions.
- ``julia`` — Julia code: broadcast dots for element-wise ops, ``*``
  for the matrix·vector contraction pattern, ``dropdims(sum/prod(
  …, dims=))`` for reductions (1-based axes), named helpers
  (``contract``, ``quadgk``, ``nlsolve``, ``gradient``) where the
  runtime supplies the implementation.
- ``latex`` — publication rendering; variables render as their human label
  with index subscripts from the index ``internal_code`` aliases.

Named-helper emissions (``total_diff``, ``par_diff``, ``solve``) mark spots
where the target runtime must supply a numerical implementation — the
expression language carries the semantics, the runtime supplies the solver.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional

from .checker import Checked
from .compile_space import CompileSpace
from .errors import VarError
from .syntax import (
    Add, Call, Expand, Group, IndexPreservingProduct, Instantiate, Integral,
    MaxMin, Number, ParDiff, Piecewise, Power, Product, ReduceSum, Root,
    TotalDiff, UFunc, Var,
)

TARGETS = ("python", "matlab", "julia", "latex")

# Unitary function name → target surface form.  Names not listed fall back
# to the raw function name (user functions render as plain calls).
_UFUNC_PY: Dict[str, str] = {
    "sin": "np.sin", "cos": "np.cos", "tan": "np.tan",
    "exp": "np.exp", "ln": "np.log", "log": "np.log10",
    "sqrt": "np.sqrt", "abs": "np.abs",
    "trans": "np.transpose",
}
_UFUNC_ML: Dict[str, str] = {
    "ln": "log", "log": "log10",
    "trans": "transpose",
}
_UFUNC_TEX: Dict[str, str] = {
    "sin": r"\sin", "cos": r"\cos", "tan": r"\tan",
    "asin": r"\arcsin", "acos": r"\arccos", "atan": r"\arctan",
    "exp": r"\exp", "ln": r"\ln", "log": r"\log",
}
# Julia: same surface names as Matlab mostly; emitted broadcast (``f.(x)``).
_UFUNC_JL: Dict[str, str] = {
    "ln": "log", "log": "log10",
    "trans": "transpose",
}

_GREEK_NAMES = {
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta",
    "eta", "theta", "vartheta", "iota", "kappa", "lambda", "mu", "nu",
    "xi", "pi", "varpi", "rho", "varrho", "sigma", "varsigma", "tau",
    "upsilon", "phi", "varphi", "chi", "psi", "omega",
    "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Upsilon",
    "Phi", "Psi", "Omega",
}


def tex_suggest_alias(name: str) -> str:
    base, separator, qualifier = name.partition("_")
    symbol = "\\" + base if base in _GREEK_NAMES else tex_escape(base)
    if separator and qualifier:
        return "%s_{%s}" % (symbol, tex_escape(qualifier))
    return symbol


def _san(name: str) -> str:
    """Sanitise a surface name into a code-legal identifier."""
    return re.sub(r"\W", "_", name)


def tex_brace_subscripts(alias: str) -> str:
    """Brace unbraced subscript runs in a verbatim ``latex`` alias.

    Aliases often arrive in label form (``F_conv``, ``\\hat{m}_conv``)
    where ``_`` is meant to subscript the whole tail — a bare ``_``
    consumes only ONE token, so ``F_conv`` renders as ``F_c`` + stray
    ``onv``.  ``_conv`` → ``_{conv}``; ``_{...}`` and ``\\_`` pass
    through unchanged."""
    return re.sub(r"(?<!\\)_([A-Za-z0-9]+)", r"_{\1}", alias)


def tex_escape(name: str) -> str:
    """Escape a surface name for math-mode LaTeX — ``A_heat`` → ``A\\_heat``.

    Index ``internal_code`` aliases and variable labels are atomic names,
    not math: a raw ``_`` inside ``_{...}`` is a double-subscript error.
    """
    return name.replace("_", r"\_")


_DOC_ESCAPES = {
    "_": r"\_",
    "^": r"\^{}",
    "~": r"\~{}",
    "%": r"\%",
    "#": r"\#",
    "&": r"\&",
}

#: Unicode → LaTeX, valid inside math spans (bare) and — wrapped in
#: ``$...$`` — in text spans.  Doc strings carry authored physics
#: prose (``v²``, ``σ·p``, ``Δp/ρ``) that pdfLaTeX cannot typeset raw.
_DOC_UNICODE_MATH = {
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta",
    "ε": r"\epsilon", "ζ": r"\zeta", "η": r"\eta", "θ": r"\theta",
    "κ": r"\kappa", "λ": r"\lambda", "μ": r"\mu", "ν": r"\nu",
    "π": r"\pi", "ρ": r"\rho", "σ": r"\sigma", "τ": r"\tau",
    "φ": r"\phi", "χ": r"\chi", "ψ": r"\psi", "ω": r"\omega",
    "Γ": r"\Gamma", "Δ": r"\Delta", "Θ": r"\Theta", "Λ": r"\Lambda",
    "Π": r"\Pi", "Σ": r"\Sigma", "Φ": r"\Phi", "Ω": r"\Omega",
    "∂": r"\partial", "∇": r"\nabla", "∫": r"\int", "∝": r"\propto",
    "·": r"\cdot", "×": r"\times", "−": "-", "√": r"\surd",
    "½": r"\frac{1}{2}",
    "≤": r"\leq", "≥": r"\geq", "≠": r"\neq", "≈": r"\approx",
    "→": r"\to", "←": r"\leftarrow", "↔": r"\leftrightarrow",
    "—": "---", "–": "--", "§": r"\text{\S}", "¶": r"\text{\P}",
    "°": r"^{\circ}",
}

#: Overrides for TEXT spans where the math replacement is wrong —
#: everything else in ``_DOC_UNICODE_MATH`` wraps as ``$cmd$``.
_DOC_UNICODE_TEXT = {
    "§": r"\S",
    "¶": r"\P",
    "°": r"\textdegree",
    "²": r"\textsuperscript{2}",
    "³": r"\textsuperscript{3}",
}

#: Superscript digits are text-only — in math spans they map below.
_DOC_UNICODE_MATH.update({"²": "^{2}", "³": "^{3}"})

#: Precomposed dot-above letters (rate notation ṁ, ṅ, Ė …) → \dot{x}.
_DOC_UNICODE_MATH.update(
    {ch: r"\dot{%s}" % base for ch, base in zip(
        "ḃċḋėḟġḣṁṅṗṙṡṫżẏ"
        "ḂĊḊĖḞĠḢṀṄṖṘṠṪŻẎ",
        "bcdefghmnprstzy"
        "BCDEFGHMNPRSTZY")})


def tex_doc(text: str) -> str:
    """Escape a free-text ``doc`` string for LaTeX text mode.

    Docs are *LaTeX-aware* prose — they may already contain ``\\{``
    — so ``\\`` and braces stay untouched; ``^ _ ~ % # &`` are
    catcode-dangerous and always literal in prose, unicode translates
    to LaTeX (``σ`` → ``$\\sigma$`` in text, ``\\sigma`` inside math),
    and ``$...$`` spans pass through so authored inline math works.
    """
    parts = text.split("$")
    for i, part in enumerate(parts):
        if i % 2:                                  # math span
            for char, repl in _DOC_UNICODE_MATH.items():
                # a control sequence before a letter merges into an
                # undefined command (\sigmav) — terminate it
                if repl.startswith("\\"):
                    repl = repl + " "
                part = part.replace(char, repl)
        else:                                      # text span
            for char, repl in _DOC_ESCAPES.items():
                part = part.replace(char, repl)
            for char, repl in _DOC_UNICODE_MATH.items():
                part = part.replace(
                    char, _DOC_UNICODE_TEXT.get(char, "$%s$" % repl))
        parts[i] = part
    return "$".join(parts)


def tex_append_subscripts(base: str, subs: List[str]) -> str:
    if not subs:
        return base
    while base.startswith("{") and base.endswith("}"):
        depth = 0
        encloses_all = True
        for pos, char in enumerate(base):
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0 and pos != len(base) - 1:
                    encloses_all = False
                    break
        if not encloses_all or depth != 0:
            break
        base = base[1:-1]
    suffix = ",".join(subs)
    if base.endswith("}"):
        depth = 0
        for pos in range(len(base) - 1, -1, -1):
            if base[pos] == "}":
                depth += 1
            elif base[pos] == "{":
                depth -= 1
                if depth == 0:
                    if pos > 0 and base[pos - 1] == "_":
                        return "%s_{%s,%s}" % (base[:pos - 1], base[pos + 1:-1], suffix)
                    break
    return "{%s}_{%s}" % (base, suffix)


class Renderer:
    """Render one ``Checked`` tree for one target."""

    #: ufuncs that preserve sparsity (zeros stay zero).
    _SPARSE_UFUNCS = {"sign", "abs"}

    def __init__(self, space: CompileSpace, target: str,
                 lhs: Optional[str] = None,
                 names: Optional[Dict[str, str]] = None,
                 sparse: Optional[Iterable[str]] = None):
        if target not in TARGETS:
            raise VarError("unknown codegen target %r (expected one of %s)"
                           % (target, TARGETS))
        self.space = space
        self.target = target
        self.lhs = lhs
        #: Optional var-IRI → emitted-name override (model codegen:
        #: per-entity-type instance names, not bare internal_ids).
        self.names = names or {}
        #: Emitted identifiers bound to scipy.sparse literals — the
        #: renderer's sparse-type knowledge for python (other targets
        #: ignore it).
        self.sparse = frozenset(sparse or ())

    # -- variable naming ----------------------------------------------------

    def _var_name(self, node: Var) -> str:
        resolved = self.space.resolve(node.name)
        var = resolved.variable
        if self.target != "latex" and var.iri in self.names:
            return self.names[var.iri]
        if self.target == "latex":
            subs = [
                tex_escape(self.space.index_alias(iri))
                for iri in sorted(var.index_structures)
            ]
            # A latex alias is raw LaTeX (e.g. "\rho", "\dot{m}") — render
            # verbatim (subscript runs braced); otherwise fall back to
            # the italicised label.
            alias = var.aliases.get("latex")
            if alias:
                base = tex_brace_subscripts(alias)
            else:
                label = var.label or node.name
                base = tex_suggest_alias(label)
            # Brace the base: a verbatim alias may itself carry a subscript
            # (``r_z``) — ``{r_z}_{N}`` compiles, ``r_z_{N}`` does not.
            return tex_append_subscripts(base, subs) if subs else base
        name = _san(var.internal_id or var.label or node.name)
        if resolved.imported and var.network:
            return "%s_%s" % (_san(var.network), name)
        return name

    def _index_axis(self, checked: Checked, index_iri: str) -> int:
        """Position of an index IRI inside a checked node's index list."""
        try:
            return checked.indices.index(index_iri)
        except ValueError:
            raise VarError(
                "codegen: index %s not in node indices %s"
                % (index_iri, checked.indices)
            )

    def _align(self, src: str, c: Checked, result: List[str],
               dense: bool = False) -> str:
        """Lay an element-wise operand out on the result's axes.

        numpy and julia broadcast by *position*, the checker by index
        identity: permute the operand's axes into result order and
        insert singletons for result axes it lacks (leading ones are
        implicit in numpy, trailing ones in julia).  Matlab's
        MultiDimVar aligns by label, sparse operands keep scipy's own
        broadcasting — pass ``dense=True`` after densifying one.
        """
        ops = c.indices
        if (not ops or ops == result
                or (self._is_sparse(c) and not dense)
                or self.target not in ("python", "julia")):
            return src
        perm = [ops.index(i) for i in result if i in ops]
        if perm != list(range(len(ops))):
            if self.target == "python":
                src = "np.transpose(%s, (%s))" % (
                    src, ", ".join(str(p) for p in perm))
            else:
                src = "permutedims(%s, (%s))" % (
                    src, ", ".join(str(p + 1) for p in perm))
        present = [i in ops for i in result]
        if self.target == "python":
            while present and not present[0]:
                present.pop(0)
            if all(present):
                return src
            if not re.fullmatch(r"\w+", src):
                src = "(%s)" % src
            return "%s[%s]" % (
                src, ", ".join(":" if p else "None" for p in present))
        while present and not present[-1]:
            present.pop()
        if all(present):
            return src
        dims, k = [], 0
        for p in present:
            if p:
                k += 1
                dims.append("size(_x, %d)" % k)
            else:
                dims.append("1")
        return "(_x -> reshape(_x, %s))(%s)" % (", ".join(dims), src)

    def _index_name(self, iri: str) -> str:
        return self.space.index_alias(iri)

    def _tex_index(self, iri: str) -> str:
        """Index alias escaped for math-mode LaTeX."""
        return tex_escape(self._index_name(iri))

    def _ml_labels(self, iris: List[str]) -> str:
        """Matlab cell array of index labels, e.g. ``{'N','t'}``."""
        return "{%s}" % ",".join(
            "'%s'" % self._index_name(iri) for iri in iris)

    def _is_sparse(self, c: Checked) -> bool:
        """True when the subtree's emitted value is a scipy.sparse
        array — python only; lets mixed sparse/dense operators emit
        the right call shape."""
        if self.target != "python":
            return False
        node = c.node
        if isinstance(node, Var):
            return self._var_name(node) in self.sparse
        if isinstance(node, Group):
            return self._is_sparse(c.children[0])
        if isinstance(node, IndexPreservingProduct):
            # sparse × anything stays sparse (nonzero pattern only
            # shrinks).
            return any(self._is_sparse(x) for x in c.children)
        if isinstance(node, Add):
            # sparse ± sparse stays sparse; a dense partner densifies.
            return all(self._is_sparse(x) for x in c.children)
        if isinstance(node, UFunc):
            return (node.name in self._SPARSE_UFUNCS
                    and self._is_sparse(c.children[0]))
        return False

    # -- dispatch -------------------------------------------------------------

    def render(self, c: Checked) -> str:
        node = c.node
        ch = c.children

        if isinstance(node, Var):
            var = self.space.resolve(node.name).variable
            # A variable with a pre-bound ``promo:value`` (universal
            # constants) renders as the literal in code targets — never
            # as its own LHS symbol though (ADR-008).
            if (self.target in ("python", "matlab", "julia")
                    and getattr(var, "value", None)
                    and node.name != self.lhs):
                return var.value
            return self._var_name(node)

        if isinstance(node, Number):
            # Machinery-derived literal — renders as the target
            # language's numeric literal in every dialect.
            return node.value

        if isinstance(node, Group):
            inner = self.render(ch[0])
            if self.target == "latex":
                return r"\left( %s \right)" % inner
            return "( %s )" % inner

        if isinstance(node, Add):
            left, right = self.render(ch[0]), self.render(ch[1])
            lf, rf = False, False
            if self.target == "python":
                # sparse ± dense is unsupported by scipy — densify
                # the sparse operand.
                ls, rs = (self._is_sparse(x) for x in ch)
                if ls and not rs:
                    left = "%s.toarray()" % left
                    lf = True
                elif rs and not ls:
                    right = "%s.toarray()" % right
                    rf = True
            # Same-set different-order operands are legal — lay each on
            # the result's axes (permute for python/julia; matlab and
            # latex bind by name/order already).
            return "%s %s %s" % (
                self._align(left, ch[0], c.indices, dense=lf),
                node.op,
                self._align(right, ch[1], c.indices, dense=rf),
            )

        if isinstance(node, Expand):
            left, right = self.render(ch[0]), self.render(ch[1])
            if self.target == "python":
                return "np.multiply.outer(%s, %s)" % (left, right)
            if self.target == "matlab":
                # einsum with no reduce labels: disjoint index sets give a
                # pure outer product.
                return "einsum(%s, %s)" % (left, right)
            if self.target == "julia":
                return "%s * transpose(%s)" % (left, right)
            return r"%s \otimes %s" % (left, right)

        if isinstance(node, IndexPreservingProduct):
            left, right = self.render(ch[0]), self.render(ch[1])
            if self.target == "python":
                ls, rs = (self._is_sparse(x) for x in ch)
                if ls and rs:
                    return "%s.multiply(%s)" % (left, right)
                # sparse × dense: scipy.sparse.multiply can't broadcast
                # >2-D partners — densify the sparse and lay it out on
                # the result's axes, then plain np.multiply.
                if ls:
                    return "np.multiply(%s, %s)" % (
                        self._align("%s.toarray()" % left, ch[0],
                                    c.indices, dense=True),
                        self._align("np.asarray(%s)" % right, ch[1],
                                    c.indices))
                if rs:
                    return "np.multiply(%s, %s)" % (
                        self._align("np.asarray(%s)" % left, ch[0],
                                    c.indices),
                        self._align("%s.toarray()" % right, ch[1],
                                    c.indices, dense=True))
                return "%s * %s" % (self._align(left, ch[0], c.indices),
                                     self._align(right, ch[1], c.indices))
            if self.target == "matlab":
                # einsum with no reduce labels: shared indices become
                # element-wise "pages", disjoint ones outer-product.
                return "einsum(%s, %s)" % (left, right)
            if self.target == "julia":
                return "%s .* %s" % (self._align(left, ch[0], c.indices),
                                      self._align(right, ch[1], c.indices))
            return r"%s \circ %s" % (left, right)

        if isinstance(node, Power):
            base, exp = self.render(ch[0]), self.render(ch[1])
            if self.target in ("python", "julia"):
                base = self._align(base, ch[0], c.indices)
                exp = self._align(exp, ch[1], c.indices)
            if self.target == "python":
                return "%s ** %s" % (base, exp)
            if self.target == "matlab":
                return "power(%s, %s)" % (base, exp)
            if self.target == "julia":
                return "%s .^ %s" % (base, exp)
            return "{%s}^{%s}" % (base, exp)

        if isinstance(node, Instantiate):
            # ``lhs := inst(proto)`` — declares lhs as an instance of
            # proto: a bound-value slot filled at instantiation, not a
            # computed assignment (ADR-008).
            proto = self.render(ch[0])
            lhs_name = self._var_name(Var(self.lhs)) if self.lhs else "x"
            if self.target == "latex":
                return (r"%s := \mathrm{inst}\left( %s \right)"
                        % (lhs_name, proto))
            if self.target == "matlab":
                return ("%s = []; %% parameter: instance of %s"
                        % (lhs_name, proto))
            if self.target == "julia":
                return ("%s = nothing  # parameter: instance of %s"
                        % (lhs_name, proto))
            return ("%s = None  # parameter: instance of %s"
                    % (lhs_name, proto))

        if isinstance(node, Integral):
            body, var, lo, hi = (self.render(x) for x in ch)
            if self.target == "python":
                # quad_vec takes scalar or vector integrands and
                # yields (value, error) — [0] takes the value; its
                # internal norm can't read sparse arrays, so a
                # sparse-typed body is densified.
                if self._is_sparse(ch[0]):
                    body = "(%s).toarray()" % body
                return ("scipy.integrate.quad_vec(lambda %s: %s, "
                        "np.asarray(%s).item(), "
                        "np.asarray(%s).item())[0]"
                        % (var, body, lo, hi))
            if self.target == "matlab":
                # 'ArrayValued': the fun receives a scalar per call
                # and may return an array; _mdv_value unwraps a
                # MultiDimVar body to its doubles (helper emitted at
                # file end by the dialect).
                return ("integral(@(%s) _mdv_value(%s), %s, %s, "
                        "'ArrayValued', true)"
                        % (var, body, lo, hi))
            if self.target == "julia":
                # quadgk returns (I, E) — [1] takes I; vector-valued
                # integrands are supported natively.
                return ("quadgk(%s -> %s, %s, %s)[1]"
                        % (var, body, lo, hi))
            return r"\int_{%s}^{%s} %s \, d%s" % (lo, hi, body, var)

        if isinstance(node, Product):
            index_iri = self.space.get_index(node.index.name)
            body = self.render(ch[0])
            axis = self._index_axis(ch[0], index_iri)
            if self.target == "python":
                return "np.prod(%s, axis=%d)" % (body, axis)
            if self.target == "matlab":
                return "reducemult(%s, %s)" % (
                    body, self._ml_labels([index_iri]))
            if self.target == "julia":
                return ("dropdims(prod(%s, dims=%d), dims=%d)"
                        % (body, axis + 1, axis + 1))
            return r"\prod_{%s} %s" % (self._tex_index(index_iri), body)

        if isinstance(node, Root):
            body = self.render(ch[0])
            lhs = self._var_name(Var(self.lhs)) if self.lhs else "x"
            if self.target == "python":
                return "scipy.optimize.fsolve(lambda %s: %s, x0)" % (lhs, body)
            if self.target == "matlab":
                return "fzero(@(%s) %s, x0)" % (lhs, body)
            if self.target == "julia":
                return "nlsolve(%s -> %s, x0)" % (lhs, body)
            return r"%s = 0" % body

        if isinstance(node, MaxMin):
            a, b = self.render(ch[0]), self.render(ch[1])
            if self.target == "python":
                fn = "np.maximum" if node.which == "max" else "np.minimum"
                return "%s(%s, %s)" % (fn, a, b)
            if self.target == "matlab":
                return "%s(%s, %s)" % (node.which, a, b)
            if self.target == "julia":
                return "%s.(%s, %s)" % (node.which, a, b)
            return r"\%s\left( %s, %s \right)" % (node.which, a, b)

        if isinstance(node, Piecewise):
            # Eager sign-mask selection (R-EQ-19): both branches are
            # evaluated fully — the selection is elementwise.  The
            # operands' children order is [cond, below, above]; the
            # runtime forms take the positive branch first.
            cond, below, above = (self.render(x) for x in ch)
            if self.target == "python":
                cond = self._align(cond, ch[0], c.indices)
                below = self._align(below, ch[1], c.indices)
                above = self._align(above, ch[2], c.indices)
                return "np.where((%s) >= 0, %s, %s)" % (cond, above, below)
            if self.target == "matlab":
                # Runtime helper — emitted at file end by the dialect
                # (masked arithmetic on the operands' values, rewrapped
                # with the non-scalar operand's labels).
                return "promo_piecewise(%s, %s, %s)" % (cond, below, above)
            if self.target == "julia":
                cond = self._align(cond, ch[0], c.indices)
                below = self._align(below, ch[1], c.indices)
                above = self._align(above, ch[2], c.indices)
                return "ifelse.((%s) .>= 0, %s, %s)" % (cond, above, below)
            return (r"\begin{cases} %s & %s < 0 \\[2pt] %s & %s \geq 0 "
                    r"\end{cases}" % (below, cond, above, cond))

        if isinstance(node, TotalDiff):
            x, y = self.render(ch[0]), self.render(ch[1])
            if self.target == "python":
                return "total_diff(%s, %s)" % (x, y)
            if self.target == "matlab":
                return "totalDiff(%s, %s)" % (x, y)
            if self.target == "julia":
                return "total_diff(%s, %s)" % (x, y)
            return r"\frac{\mathrm{d} %s}{\mathrm{d} %s}" % (x, y)

        if isinstance(node, ParDiff):
            x, y = self.render(ch[0]), self.render(ch[1])
            if self.target == "python":
                return "par_diff(%s, %s)" % (x, y)
            if self.target == "matlab":
                return "parDiff(%s, %s)" % (x, y)
            if self.target == "julia":
                return "par_diff(%s, %s)" % (x, y)
            return r"\frac{\partial %s}{\partial %s}" % (x, y)

        if isinstance(node, ReduceSum):
            index_iri = self.space.get_index(node.index.name)
            # §40 contraction fast-path: ``reduceSum(a * b, i)`` where
            # the operands share exactly ``{i}`` is the classical
            # product contraction — emit the dedicated contraction
            # form (matmul / einsum label-set / \sum a b) instead of
            # a literal elementwise-then-sum.
            if isinstance(ch[0].node, IndexPreservingProduct) \
                    and len(ch[0].children) == 2:
                l, r = ch[0].children
                if (l.index_set() & r.index_set()) == {index_iri}:
                    return self._render_contraction(l, r, index_iri)
            body = self.render(ch[0])
            axis = self._index_axis(ch[0], index_iri)
            if self.target == "python":
                return "np.sum(%s, axis=%d)" % (body, axis)
            if self.target == "matlab":
                return "reducesum(%s, %s)" % (
                    body, self._ml_labels([index_iri]))
            if self.target == "julia":
                return ("dropdims(sum(%s, dims=%d), dims=%d)"
                        % (body, axis + 1, axis + 1))
            return r"\sum_{%s} %s" % (self._tex_index(index_iri), body)

        if isinstance(node, UFunc):
            arg = self.render(ch[0])
            if node.name == "inv":
                if self.target == "latex":
                    return r"{%s}^{-1}" % arg
                if self.target in ("matlab", "julia"):
                    # Elementwise reciprocal — "/" is mrdivide / matrix
                    # inverse in both runtimes.
                    return "1 ./ %s" % arg
                return "1 / %s" % arg
            if self.target == "python":
                return "%s(%s)" % (_UFUNC_PY.get(node.name, "np." + node.name), arg)
            if self.target == "matlab":
                return "%s(%s)" % (_UFUNC_ML.get(node.name, node.name), arg)
            if self.target == "julia":
                return "%s.(%s)" % (_UFUNC_JL.get(node.name, node.name), arg)
            tex = _UFUNC_TEX.get(node.name)
            if tex:
                return r"%s\left( %s \right)" % (tex, arg)
            if node.name == "sqrt":
                return r"\sqrt{%s}" % arg
            if node.name == "abs":
                return r"\left| %s \right|" % arg
            return r"\mathrm{%s}\left( %s \right)" % (node.name, arg)

        if isinstance(node, Call):
            args = ", ".join(self.render(x) for x in ch)
            name = node.name.name
            if self.target == "latex":
                return r"\mathrm{%s}\left( %s \right)" % (name, args)
            return "%s(%s)" % (_san(name), args)

        raise VarError("codegen: unknown node type %s" % type(node).__name__)

    # -- contraction (reduceSum over an index-preserving product) ---------

    def _render_contraction(
            self, left: Checked, right: Checked, reduced_iri: str) -> str:
        l_src, r_src = self.render(left), self.render(right)

        if self.target == "latex":
            return r"\sum_{%s} %s \, %s" % (
                self._tex_index(reduced_iri), l_src, r_src)

        # Contraction over the shared index: axis = its position inside each
        # operand's (sorted) index list.
        li = self._index_axis(left, reduced_iri)
        ri = self._index_axis(right, reduced_iri)
        if self.target == "matlab":
            # Label-based contraction: einsum(op1, op2, {'N'}).
            return "einsum(%s, %s, %s)" % (
                l_src, r_src, self._ml_labels([reduced_iri]))
        if self.target == "julia":
            # The matrix·vector pattern (2-D · 1-D over the shared
            # trailing/leading axis) is plain ``*``; anything else
            # defers to a ``contract`` runtime helper (1-based axes).
            if (len(left.indices) == 2 and len(right.indices) == 1
                    and li == 1 and ri == 0):
                return "%s * %s" % (l_src, r_src)
            return ("contract(%s, %s, (%d,), (%d,))"
                    % (l_src, r_src, li + 1, ri + 1))
        # python — ``@`` is the sparse-safe contraction (scipy sparse
        # supports it on either operand); it applies when the reduced
        # axis is the left operand's last and the right operand's
        # first (or second-to-last for ≥2-D, matching @ semantics).
        if (li == len(left.indices) - 1
                and ri == (len(right.indices) - 2
                           if len(right.indices) >= 2 else 0)):
            return "%s @ %s" % (l_src, r_src)
        # Off-axis / higher-order contractions keep tensordot — it
        # densifies sparse operands explicitly.
        if self._is_sparse(left):
            l_src = "(%s).toarray()" % l_src
        if self._is_sparse(right):
            r_src = "(%s).toarray()" % r_src
        return ("np.tensordot(%s, %s, axes=([%d], [%d]))"
                % (l_src, r_src, li, ri))


def render(
    checked: Checked,
    space: CompileSpace,
    target: str,
    lhs: Optional[str] = None,
    names: Optional[Dict[str, str]] = None,
    sparse: Optional[Iterable[str]] = None,
) -> str:
    """Render a checked expression tree to ``target`` source code."""
    return Renderer(space, target, lhs=lhs, names=names,
                    sparse=sparse).render(checked)
