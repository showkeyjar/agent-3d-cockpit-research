/**
 * node_emit_report.mjs — 用 DSH 插件的 full-report.js 对同一账本产出结构化结果，供 Python 侧比对。
 *
 * 用法：node node_emit_report.mjs <runs-fixture.json> [question]
 * 输出：JSON 到 stdout：{ structured, markdown(去首行日期) }。
 */
import fs from 'node:fs';
import { buildFullReport } from '../dsh-plugin/lib/full-report.js';

const payload = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const question = process.argv[3] || '';
const r = buildFullReport(payload, { question });
process.stdout.write(JSON.stringify({
  structured: r.structured,
  markdown: r.markdown.split('\n').slice(1).join('\n'),
}, null, 2));
