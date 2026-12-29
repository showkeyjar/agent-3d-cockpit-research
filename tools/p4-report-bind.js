/* p4-report-bind.js — P4 真人装置层：progress-report@1 只读绑定（Node / 浏览器同源）
 *
 * 与 tools/p4_apparatus.py 逐字镜像：canonicalJson + fnv1a32 + validateReport + extractReportDigest。
 * 只提取有界客观摘要，绝不把宿主会话原文写进 localStorage，也绝不推导任何主观量表分数。
 */
(function (root) {
  const REPORT_SCHEMA = 'progress-report@1';
  const SUMMARY_KEYS = ['decisions', 'unselected_paths', 'kept', 'dropped', 'verdict', 'fail', 'warn', 'runs'];
  const DIGEST_KEYS = [
    'report_contract', 'report_profile', 'report_host', 'report_source', 'report_fp',
    'report_decisions', 'report_unselected', 'report_kept', 'report_dropped',
    'report_verdict', 'report_runs'
  ];

  function asciiJson(v) {
    if (v === null || v === undefined) return 'null';
    const t = typeof v;
    if (t === 'number' || t === 'boolean') return JSON.stringify(v);
    if (t === 'string') {
      return JSON.stringify(v).replace(/[\u0080-\uffff]/g, c =>
        '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
    }
    if (Array.isArray(v)) return '[' + v.map(asciiJson).join(',') + ']';
    if (t === 'object') {
      return '{' + Object.keys(v).filter(k => v[k] !== undefined).sort()
        .map(k => JSON.stringify(k) + ':' + asciiJson(v[k])).join(',') + '}';
    }
    return 'null';
  }

  function fnv1a32(text) {
    let h = 0x811c9dc5;
    for (let i = 0; i < text.length; i++) {
      h ^= text.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return ('00000000' + h.toString(16)).slice(-8);
  }

  function unwrapReport(obj) {
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) throw new Error('报告顶层不是 JSON 对象');
    if (obj.schema === REPORT_SCHEMA) return obj;
    for (const key of ['progress_report', 'report']) {
      const inner = obj[key];
      if (inner && typeof inner === 'object' && inner.schema === REPORT_SCHEMA) return inner;
    }
    throw new Error('缺少 ' + REPORT_SCHEMA + ' 载荷（schema 不匹配，不猜测）');
  }

  function validateReport(obj) {
    const rep = unwrapReport(obj);
    const prov = rep.provenance;
    if (!prov || typeof prov !== 'object') throw new Error('provenance 缺失');
    if (prov.contract !== 'progress-core@1' || prov.read_only !== true) {
      throw new Error('provenance.contract 或 read_only 与 progress-core@1 契约不符');
    }
    const s = rep.summary;
    if (!s || typeof s !== 'object' || SUMMARY_KEYS.some(k => !(k in s))) {
      throw new Error('summary 缺少必要计数字段，拒绝用其它口径重算');
    }
    for (const k of ['decisions', 'unselected_paths', 'kept', 'dropped', 'fail', 'warn', 'runs']) {
      if (!Number.isInteger(s[k]) || s[k] < 0) throw new Error('summary.' + k + ' 必须是非负整数');
    }
    for (const k of ['decisions', 'unselected_paths', 'evidence', 'runs']) {
      if (!Array.isArray(rep[k])) throw new Error(k + ' 必须是数组，不编造候选或轮次');
    }
    const h = rep.horizon;
    if (!h || !Array.isArray(h.kept_seqs)) throw new Error('horizon.kept_seqs 缺失');
    if (s.kept !== h.kept_seqs.length) throw new Error('summary.kept 与 horizon.kept_seqs 长度不一致，拒绝绑定');
    return rep;
  }

  function extractReportDigest(obj) {
    const rep = validateReport(obj);
    const s = rep.summary;
    return {
      report_contract: REPORT_SCHEMA,
      report_profile: String(rep.profile || ''),
      report_host: String(rep.provenance.host || ''),
      report_source: String(rep.provenance.source || ''),
      report_fp: fnv1a32(asciiJson(rep)),
      report_decisions: s.decisions,
      report_unselected: s.unselected_paths,
      report_kept: s.kept,
      report_dropped: s.dropped,
      report_verdict: String(s.verdict),
      report_runs: s.runs
    };
  }

  const api = { REPORT_SCHEMA, SUMMARY_KEYS, DIGEST_KEYS, asciiJson, fnv1a32, unwrapReport, validateReport, extractReportDigest };
  root.P4ReportBind = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
