# ProMo14 — agent bootstrap

**Read `docs/rules.md` first** — the normative extract: numbered,
enforceable rules (`R-ONT-1`…`R-PROC-7`) citable in reviews, tests
and commits.  Then `docs/agent-primer.md` for the *how to think*:
the reasoning patterns, epistemics, and imported reflexes to
suppress.  Then `docs/design-principles.md` for the *why*: the
suite's global ideas and deliberate deviations from mainstream
modelling — symbolic-only equations, semantics-in-ontology, the
three-layer token model, artefact-line graph architecture.  The
rationale lives in the principles doc; enforcement lives in the
rules, the ontology, and the test suite.

## Environment

- Python via `uv` (`.venv`, 3.13): `uv run pytest backend/ -x -q`
- Node via nvm — not on PATH: `source ~/.nvm/nvm.sh` first
- Services: `./dev.sh start|stop|status|save|wipe-restart [service]`
- Persist in-memory store → `data/*.trig`: `POST /api/ontology/save`
  or `./dev.sh save`

## Machine independence

The user works on more than one computer.  **Everything an agent or
the user needs to resume work lives in the git repository** — rules,
primer, principles, session handoffs.  Agent-side memory systems are
per-machine caches only: session state, rulings, and queue position
must land in the repo docs at every milestone (the handoff practice),
never only in memory.  A fresh clone on any machine plus the startup
chain above must be sufficient context.

## Hard rules

- `data/*.trig` is serialized persistence — **APIs only, never
  hand-edit**.  In-memory store; Save/POST /save persists.
- **Save before touching `backend/`** — any write under `backend/`
  triggers the uvicorn reload, which rebuilds the store from `.trig`
  and discards un-saved mutations.  Order: store mutations → save →
  backend edits.  (Same for `dev.sh restart`/`wipe-restart`.)
- Semantics lives in the ontology (`promo#` vocabulary = types only,
  instance IRIs under `{graphIRI}#`).  Extend the ontology, never
  special-case code.  No OWL — RDFS only.
- Equations are purely symbolic (no numeric literals); instantiation
  carries literal numbers only.  Computed values → `initialise`-class
  equations.
- After any frontend source edit, rebuild the dist before the user
  refreshes: `npm run build -w @promo/<app>` (source nvm first on
  machines that have it; hub serves `apps/*/dist`, not Vite sources).
- Writes need `?graph=` on `editable_param` endpoints; reads take
  lenient `graph_param` and resolve across the artefact's scope.
- Memory is the crash-recovery channel — update it at intra-session
  milestones (rulings in dialogue, implementation complete but
  uncommitted, observed user authoring, plan/queue changes), never
  only at commit time.  A crash should leave memory at most one
  milestone stale.

## House style

- Minimal upstream fixes over downstream workarounds; root cause first.
- Regression test for every semantic rule that's been ruled.
- Commit messages: conventional (`feat(scope): …`).

## Design review

Run `.devin/workflows/design-review.md` on a regular cadence (~weekly
or every ~10 semantic commits): audits the repo against `rules.md`
and `design-principles.md`, keeps both refined and mutually
consistent, and realigns the living docs.

## Docs

`docs/README.md` is the tier map — **records are append-only**
(banner when superseded), **living docs carry current truth**,
**guidance docs never contradict the living tier**.  Rulings land
twice: `design-principles.md` plus the living docs they touch, in the
same commit.
