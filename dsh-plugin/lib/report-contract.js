// progress-report@1 — Python progress_core/report.py 的 Node 逐字镜像。
// 契约：contracts/progress-report@1.schema.json
// 派生计数与宿主内摘要只能由本模块产出，禁止各消费方自行重算。
// 证据边界：只证明信息在账本里、投影算对，P4 / H1-H4 属【真人】待验。
export const REPORT_SCHEMA = 'progress-report@1';

function intOf(value, fallback = 0){
  const n = Number(value);
  return Number.isFinite(n) ? Math.trunc(n) : fallback;
}

export function deriveUnselectedPaths(decisions){
  const out = [];
  if (!Array.isArray(decisions)) return out;
  for (const d of decisions){
    if (!d || typeof d !== 'object' || !Array.isArray(d.rejected)) continue;
    const descByLabel = {};
    if (Array.isArray(d.options)){
      for (const o of d.options){
        if (o && typeof o === 'object' && o.label != null) descByLabel[String(o.label)] = String(o.description || '');
      }
    }
    for (const label of d.rejected){
      const lab = String(label);
      out.push({
        decision_seq: d.seq,
        round: d.round,
        question: String(d.question || ''),
        label: lab,
        description: descByLabel[lab] || '',
      });
    }
  }
  return out;
}

export function deriveSummary(report){
  const audit = report && typeof report.audit === 'object' && report.audit ? report.audit : {};
  const horizon = report && typeof report.horizon === 'object' && report.horizon ? report.horizon : {};
  const auditSummary = audit.summary && typeof audit.summary === 'object' ? audit.summary : {};
  return {
    decisions: Array.isArray(report?.decisions) ? report.decisions.length : 0,
    unselected_paths: Array.isArray(report?.unselected_paths) ? report.unselected_paths.length : 0,
    kept: Array.isArray(horizon.kept_seqs) ? horizon.kept_seqs.length : 0,
    dropped: Array.isArray(horizon.dropped) ? horizon.dropped.length : 0,
    verdict: String(audit.verdict || 'unknown'),
    fail: intOf(auditSummary.fail),
    warn: intOf(auditSummary.warn),
    runs: Array.isArray(report?.runs) ? report.runs.length : 0,
  };
}

export function buildReport(profile, { audit, horizon, provenance, decisions = [], evidence = [], runs = [], note = null } = {}){
  const decList = Array.isArray(decisions) ? decisions : [];
  const evList = Array.isArray(evidence) ? evidence : [];
  const runList = Array.isArray(runs) ? runs : [];
  const prov = Object.assign({}, provenance || {});
  if (!prov.contract) prov.contract = 'progress-core@1';
  if (!prov.core_version) prov.core_version = '1.0.0';
  prov.read_only = true;
  const report = {
    schema: REPORT_SCHEMA,
    profile: String(profile),
    provenance: prov,
    audit: audit && typeof audit === 'object' ? audit : {},
    horizon: horizon && typeof horizon === 'object' ? horizon : {},
    decisions: decList,
    unselected_paths: deriveUnselectedPaths(decList),
    evidence: evList,
    runs: runList,
    summary: {},
    note: note || '统一只读进展报告：宿主内摘要、常驻 3D 窗口与 ICE 控制台共用同一载荷与同一计数口径；只证明信息在账本里、投影算对，P4 可感知性与 H1-H4 属【真人】待验。',
  };
  report.summary = deriveSummary(report);
  return report;
}

export function renderSummaryMd(report){
  const s = report.summary || deriveSummary(report);
  const prov = report.provenance || {};
  return [
    '# 进展报告 · ' + String(prov.host || '?') + ' · ' + String(report.profile || '?'),
    '- 决策 ' + String(s.decisions) + ' · 未选之路 ' + String(s.unselected_paths)
      + ' · 视野内 ' + String(s.kept) + ' · 已掉出 ' + String(s.dropped),
    '- 审计 ' + String(s.verdict) + '（fail ' + String(s.fail) + ' / warn ' + String(s.warn) + '）'
      + ' · 3D 节点 ' + String(s.runs),
    '- 数据源：' + String(prov.source || '?') + '（只读投影，不新增完成信号；P4 属【真人】待验）',
  ].join('\n');
}

export function postmessagePayload(report){
  return { type: 'ice:progress-report', report };
}
