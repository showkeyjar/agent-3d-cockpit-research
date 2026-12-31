# @xidong-ai/dsh-thinking-map

A DSH tool plugin carrying the *portable* parts of the `agent-3d-cockpit` research prototype, instead of maintaining a standalone 3D app nobody installs.

The Three.js scene, uvicorn 8770, WebSocket streaming, watchdog and 35B single-slot dependency stay in the research repo. What ships here are pure capabilities: the research conclusion about "what counts as real progress", plus an export that makes thinking structure visible.

**Dual-face plugin (v0.3.1)**: the host half registers the five tools below and mirrors each finished DSH turn as a read-only `runs@1` projection into 8770's `replay/dsh-current.json`; the client half (`lib/client.js`) registers a persistent "方法地图" right-sidebar tab that auto-opens on session mount and follows the conversation (2D method outline by default, 3D spatial replay on demand, host-theme adaptive). No per-turn trigger, no separate window, no writes to the session or ledger.

## Tools (one zero-input entry + one explicit-ledger entry + three atomic)

**Zero-input first**: `session_report_auto` reads the current DSH session log directly (`session.v*.jsonl.zstd`, decompressed with DSH's built-in Node 24 `node:zlib.zstdDecompressSync`) and returns the intent thread, tail=6 horizon, real tool P1 evidence and honesty boundary — no JSON export or paste required. `session_report` remains for explicit ledgers; the three atomic tools stay for single-purpose use.

| Tool | What it does | Input |
|---|---|---|
| **`session_report_auto`** | **【recommended · zero-input】** current DSH session → intent thread + tail=6 horizon + P1 tool evidence + honesty boundary | all optional: `session_id`, `cwd`, `tail_intents` |
| **`session_report`** | explicit ledger → P1/P2/P3 audit + tail=6 horizon + Mermaid mindmap + outline + run trace | `runs_json` (required, envelope or bare array), optional `question`, `candidates_json`, `groups_json`, `source` |
| `thinking_map_build` | Semantic fork tree + run ledger → Mermaid mindmap + editable Markdown outline + run trace with model-horizon markers | `candidates_json` (required), optional `question`, `groups_json`, `turns_json`, `events_json`, `source` |
| `digest_horizon` | tail=6: which real turns are still in the model digest view, which dropped out and since when, which never enter the digest | `turns_json` (required) |
| `progress_audit` | P1/P2/P3 audit: fake progress (claims done without ack or real tokens), demo runs, synthesized runs, analysis without input data | `trace_json` (required) |

Structured inputs are passed as **JSON array strings** so the plugin does not depend on nested schema DSL features. See each tool's `description` for the exact object shape. `session_report`'s `runs_json` is the prototype's "Export runs .json" content. There is no ledger-persist tool on the DSH side (that gap is WorkBuddy-specific), so `session_report` displays without writing.

## Install (local development)

`dsh` is not on PATH; run the official plugin CLI through DSH's bundled Electron in Node mode (Windows PowerShell, from the repo root):

```powershell
$env:DSH_HOME = "C:/Users/smith/.dsh"
$env:ELECTRON_RUN_AS_NODE = "1"
& "D:/tools/Programs/DSH NEXT/DSH NEXT.exe" --expose-internals "D:/tools/Programs/DSH NEXT/resources/app.asar/lib/plugin-cli.js" desktop add "./dsh-plugin"
```

bash / Git Bash equivalent:

```bash
DSH_HOME=C:/Users/smith/.dsh ELECTRON_RUN_AS_NODE=1 "D:/tools/Programs/DSH NEXT/DSH NEXT.exe" --expose-internals "D:/tools/Programs/DSH NEXT/resources/app.asar/lib/plugin-cli.js" desktop add ./dsh-plugin
```

> A leading `DSH_HOME=... cmd` assignment is bash syntax; PowerShell rejects it ("not recognized as a cmdlet") — use `$env:DSH_HOME = ...`.
> The installer `pnpm link`s the local directory (~1 minute, safe while DSH is running) and writes `dependencies` (`link:`) plus `dsh.profile.bundles` in the profile's `package.json`. **A full DSH restart is required for the plugin to actually load.**

Remove:

```powershell
$env:DSH_HOME = "C:/Users/smith/.dsh"
$env:ELECTRON_RUN_AS_NODE = "1"
& "D:/tools/Programs/DSH NEXT/DSH NEXT.exe" --expose-internals "D:/tools/Programs/DSH NEXT/resources/app.asar/lib/plugin-cli.js" desktop remove @xidong-ai/dsh-thinking-map
```

Registration is effect-based: disposing the plugin fiber unregisters everything (tools and session bridge). No user state is written.

## Verify

```bash
cd dsh-plugin
node --test test/*.test.js
```

Tests run without the DSH host (an identity function stands in for `defineTool`) and cover horizon computation, Mermaid sanitization, audit rules, `session_report` aggregation, DSH session auto-projection and the `exec.signal` cancellation contract (22/22 on both Node 22 and DSH's Node 24). `workbuddy-mcp/test_report_consistency.py` also diffs this plugin's `full-report.js` against WorkBuddy's `full_report.py` on the same ledger (structured field-by-field + body verbatim, 5/5) to prevent drift across hosts.

## Boundaries

- All five tools are **read-only projections**: no files, no ledger writes, no session mutation, no new completion signals.
- `session_report_auto` reads facts directly from DSH session logs (`user/message`, `tool/call`, `tool/result`, `assistant/message`), filters `<system-reminder>` and background notifications, keeps `source` as user/tool/assistant without pretending to be `llm`; other tools take facts from the caller and never fabricate execution evidence.
- "Present in the ledger / present in the file" is not "the user perceived progress". P4 perceptibility and user benefit are explicitly marked as **【真人】待验** (awaiting human data) in the output.
- Four rounds of presentation-layer iteration produced no gain, and "tests pass ≠ effect holds" — both are design premises of this plugin.

## Provenance

Logic ported from `prototype/index.html` v0.9.56 (`buildMindmapText()`, `digestKeptSeqs()`, `digestDropSeq()`, P1–P4 criteria) into zero-DOM, zero-network pure functions.
