/** Regenerate `docs/ProMo expression syntax.pdf` — railway diagrams of
 *  the expression grammar, printed headlessly.
 *
 *  Usage:
 *      node scripts/regen_syntax_pdf.mjs
 *
 *  Requires chromium on PATH (snap or system).  The grammar rules are
 *  DUPLICATED from apps/equation-editor/src/components/SyntaxDiagram.tsx
 *  — keep them in sync when the grammar changes (the in-app modal is the
 *  same rendering pipeline).
 */

import rr from 'railroad-diagrams'
import { writeFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { homedir } from 'node:os'
import { join } from 'node:path'

const { Diagram, Sequence, Choice, ZeroOrMore, Terminal: T, NonTerminal: NT } = rr

// --- rules duplicated from SyntaxDiagram.tsx — edit BOTH on grammar changes ---

// Equation -> 'Instantiate' '(' Identifier ')' | Expression
const equationRule = () =>
  Diagram(
    Choice(
      0,
      Sequence(T('Instantiate'), T('('), NT('identifier'), T(')')),
      NT('expression'),
    ),
  ).toString()

// Expression -> Factor ( INFIX Factor )*
const expressionRule = () =>
  Diagram(
    Sequence(
      NT('factor'),
      ZeroOrMore(
        Sequence(
          Choice(0, T('+'), T('-'), T('*'), T(':'), T('^')),
          NT('factor'),
        ),
      ),
    ),
  ).toString()

// Factor -> '(' Expression ')' | Integral | Product | Root | MaxMin
//         | piecewise | TotalDiff | ParDiff | reduceSum | UFunc | Function
//         | Identifier
const factorRule = () =>
  Diagram(
    Choice(
      0,
      Sequence(T('('), NT('expression'), T(')')),
      Sequence(
        T('Integral'), T('('), NT('expression'), T('::'), NT('var'),
        T('in'), T('['), NT('var'), T(','), NT('var'), T(']'), T(')'),
      ),
      Sequence(T('Product'), T('('), NT('expression'), T(','), NT('index'), T(')')),
      Sequence(T('Root'), T('('), NT('expression'), T(')')),
      Sequence(
        Choice(0, T('max'), T('min')), T('('),
        NT('expression'), T(','), NT('expression'), T(')'),
      ),
      Sequence(T('TotalDiff'), T('('), NT('expression'), T(','), NT('expression'), T(')')),
      Sequence(T('ParDiff'), T('('), NT('expression'), T(','), NT('expression'), T(')')),
      Sequence(T('reduceSum'), T('('), NT('expression'), T(','), NT('index'), T(')')),
      Sequence(
        T('piecewise'), T('('),
        NT('expression'), T(','), NT('expression'), T(','), NT('expression'), T(')'),
      ),
      Sequence(NT('ufunc'), T('('), NT('expression'), T(')')),
      Sequence(
        NT('function'), T('('), NT('expression'),
        ZeroOrMore(Sequence(T(','), NT('expression'))), T(')'),
      ),
      NT('identifier'),
    ),
  ).toString()

// --- end of duplicated rules ---

const PRINT_CSS = `
svg.railroad-diagram { background-color: hsl(30,20%,95%); }
svg.railroad-diagram path { stroke-width: 3; stroke: black; fill: rgba(0,0,0,0); }
svg.railroad-diagram text { font: bold 14px monospace; text-anchor: middle; }
svg.railroad-diagram text.label { text-anchor: start; }
svg.railroad-diagram text.comment { font: italic 12px monospace; }
svg.railroad-diagram rect { stroke-width: 3; stroke: black; fill: hsl(120,100%,90%); }
body { font-family: sans-serif; padding: 24px; }
h2 { font-size: 18px; margin: 0 0 12px; }
h3 { font-size: 13px; color: #555; margin: 16px 0 4px; }
p.note { font-size: 12px; color: #666; max-width: 560px; }
`

const FOOTNOTE =
  'Identifiers are <code>label</code> or <code>network!label</code>; no ' +
  'numeric literals. <code>Instantiate</code> is only valid as the whole ' +
  'right-hand side.'

const rules = [
  { name: 'equation', svg: equationRule() },
  { name: 'expression', svg: expressionRule() },
  { name: 'factor', svg: factorRule() },
]

const sections = rules.map((r) => `<h3><code>${r.name}</code></h3>${r.svg}`).join('')
const html =
  '<!doctype html><html><head><meta charset="utf-8">' +
  '<title>ProMo expression syntax</title>' +
  `<style>${PRINT_CSS}</style></head><body>` +
  `<h2>ProMo expression syntax</h2>${sections}` +
  `<p class="note">${FOOTNOTE}</p>` +
  '</body></html>'

// Scratch under HOME: snap-confined chromium cannot read /tmp.
const htmlPath = join(homedir(), 'promo-syntax-scratch.html')
writeFileSync(htmlPath, html)

const out = process.argv[2] ?? 'docs/ProMo expression syntax.pdf'
const chromium =
  process.env.CHROMIUM ??
  ['chromium', 'chromium-browser', 'google-chrome'].find((cmd) => {
    try {
      execFileSync('which', [cmd], { stdio: 'pipe' })
      return true
    } catch {
      return false
    }
  })
if (!chromium) {
  console.error('no chromium binary found — set CHROMIUM')
  process.exit(1)
}
execFileSync(chromium, [
  '--headless', '--disable-gpu', '--no-sandbox',
  `--print-to-pdf=${out}`, '--no-pdf-header-footer', htmlPath,
], { stdio: 'inherit' })
console.log(`wrote ${out}`)
