# @xidong-ai/dsh-thinking-map

A DSH tool plugin carrying the *portable* parts of the `agent-3d-cockpit` research prototype, instead of maintaining a standalone 3D app nobody installs.

The Three.js scene, uvicorn 8770, WebSocket streaming, watchdog and 35B single-slot dependency stay in the research repo. What ships here are three pure tools: the research conclusion about "what counts as real progress", plus an export that makes thinking structure visible.

## Tools

| Tool | What it does | Input |
|---|---|---|
| `thinking_map_build` | Semantic fork tree + run ledger → Mermaid mindmap + editable Markdown outline + run trace with model-horizon markers | `candidates_json` (required), optional `question`, `groups_json`, `turns_json`, `events_json`, `source` |
| `digest_horizon` | tail=6: which real turns are still in the model digest view, which dropped out and since when, which never enter the digest | `turns_json` (required) |
| `progress_audit` | P1/P2/P3 audit: fake progress (claims done without ack or real tokens), demo runs, synthesized runs, analysis without input data | `trace_json` (required) |

Structured inputs are passed as **JSON array strings** so the plugin does not depend on nested schema DSL features. See each tool's `description` for the exact object shape.

## Install (local development)

From the repository root, in a shell where the `dsh` CLI is available:

```bash
dsh plugin --profile web add ./dsh-plugin
dsh --profile web --dump-config        # verify the thinking-map row loaded
```

Restart the profile. To remove:

```bash
dsh plugin --profile web remove @xidong-ai/dsh-thinking-map
```

Registration is effect-based: disposing the plugin fiber unregisters all three tools. No user state is written.

## Verify

```bash
cd dsh-plugin
node --test test/*.test.js
```

Tests run without the DSH host (an identity function stands in for `defineTool`) and cover horizon computation, Mermaid sanitization, audit rules and the `exec.signal` cancellation contract.

## Boundaries

- All three tools are **read-only projections**: no files, no ledger writes, no session mutation, no new completion signals.
- Facts must come from the caller. The tools never fabricate execution evidence.
- "Present in the ledger / present in the file" is not "the user perceived progress". P4 perceptibility and user benefit are explicitly marked as **【真人】待验** (awaiting human data) in the output.
- Four rounds of presentation-layer iteration produced no gain, and "tests pass ≠ effect holds" — both are design premises of this plugin.

## Provenance

Logic ported from `prototype/index.html` v0.9.56 (`buildMindmapText()`, `digestKeptSeqs()`, `digestDropSeq()`, P1–P4 criteria) into zero-DOM, zero-network pure functions.
