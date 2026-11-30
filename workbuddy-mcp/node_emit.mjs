/**
 * node_emit.mjs — 用 DSH 插件的 core.js 对同一 fixture 产出结构化结果，供 Python 侧比对。
 *
 * 用法：node node_emit.mjs <fixture.json>
 * 输出：JSON 到 stdout；markdown 首行日期被剥掉（两侧生成时刻不同，不参与比对）。
 */
import fs from 'node:fs';
import { auditProgress, buildMindmap, digestHorizon } from '../dsh-plugin/lib/core.js';

const fixture = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const map = buildMindmap({
  question: fixture.question,
  source: fixture.source,
  candidates: fixture.candidates,
  groups: fixture.groups,
  turns: fixture.turns,
  events: fixture.events,
});
const out = {
  mindmap: {
    ok: map.ok,
    markdown: map.markdown.split('\n').slice(1).join('\n'),
    mermaid: map.mermaid,
    counts: map.counts,
  },
  horizon: digestHorizon(fixture.turns),
  audit: auditProgress(fixture.trace),
};
process.stdout.write(JSON.stringify(out, null, 2));
