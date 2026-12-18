# AGENTS.md

ZJSearch client workspace (React 19 + TypeScript + Vite). Repo-wide rules live in [../../AGENTS.md](../../AGENTS.md); this file records client-specific conventions only.

## Conventions

### Gotchas

- The run consumer keeps its own recovery policy because `useWireStream` is single-run and `start()` is void, while `useAiSearch` awaits an outcome (`settled` / `error` / `attachError`) from concurrent runs keyed by the watermark Map and needs the 6 s continue-probe vs 300 s run reattach budgets. It rides the package transport (`openWireStream`) and the package keepalive worker (`startKeepaliveWorker`); the policy stays host-side until a per-run headless runner exists.