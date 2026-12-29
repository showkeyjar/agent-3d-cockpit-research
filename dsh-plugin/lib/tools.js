/**
 * tools.js — 五个模型可调用工具的纯定义工厂（session_report_auto 为推荐零入参入口）
 *
 * 为什么用工厂：宿主提供 defineTool（@deepseek-ai/dsh-tools），本地 node --test
 * 没有宿主包。传入一个恒等函数即可在无 DSH 环境下验证工具名、schema 与 execute。
 * 真实注册见 lib/index.js。
 */
import { buildMindmap, digestHorizon, auditProgress, parseJson } from './core.js';
import { buildFullReport } from './full-report.js';
import { buildAutoReport } from './auto_adapter.js';

const textOutput = {
  schema: { type: 'string' },
  render: (_args, value) => [{ type: 'text', text: value }],
};

function guard(exec){
  const signal = exec?.signal;
  if (signal?.aborted) throw signal.reason ?? new Error('aborted');
}

function failMessage(label, err){
  return `${label} 输入错误：${err instanceof Error ? err.message : String(err)}`;
}

export function createTools(defineTool){
  const thinkingMap = defineTool({
    name: 'thinking_map_build',
    description: [
      '把语义分叉树与轮次账本转成一份可编辑的「思考地图」Markdown（Mermaid 脑图 + 大纲 + 轮次轨迹，含 tail=6 模型视野边界）。',
      '只读投影：不写文件、不修改会话、不新增完成信号。适合让用户看到候选方向与被遗忘的上下文。',
    ].join(' '),
    parameters: {
      candidates_json: {
        type: 'string', required: true,
        description: 'JSON 数组字符串：[{label,rationale?,steps?,cluster?}]，来自真实推演候选，不要编造。',
      },
      question: { type: 'string', description: '本轮任务/用户问题，作为脑图根节点。' },
      groups_json: { type: 'string', description: '可选，簇分组 JSON 二维数组 [[0,1],[2]]；不传则每个候选独立成簇。' },
      turns_json: {
        type: 'string',
        description: '可选，轮次 JSON 数组：[{seq,status,source,has_output,completion?,conclusion?,decorative?,synthesized?}]。',
      },
      events_json: { type: 'string', description: '可选，会话事件 JSON 数组：[{kind:"question"|"supplement",text}]。' },
      source: { type: 'string', description: '候选来源标注（llm/fast/local/offline），缺省为 —。' },
    },
    output: textOutput,
    async execute(args, exec){
      guard(exec);
      try {
        const r = buildMindmap({
          question: args.question,
          candidates: parseJson(args.candidates_json, 'candidates_json'),
          groups: args.groups_json ? parseJson(args.groups_json, 'groups_json') : [],
          turns: args.turns_json ? parseJson(args.turns_json, 'turns_json') : [],
          events: args.events_json ? parseJson(args.events_json, 'events_json') : [],
          source: args.source,
        });
        return r.ok ? r.markdown : failMessage('thinking_map_build', new Error(r.error));
      } catch (e){ return failMessage('thinking_map_build', e); }
    },
  });

  const horizon = defineTool({
    name: 'digest_horizon',
    description: [
      '计算哪些真实轮仍在模型会话摘要视野内（tail=6）、哪些轮已从哪一轮起掉出，以及哪些轮不进摘要。',
      '只读派生自调用方给出的轮次事实；"模型忘了什么"可追溯，但不代表用户已感知。',
    ].join(' '),
    parameters: {
      turns_json: {
        type: 'string', required: true,
        description: 'JSON 数组字符串：[{seq,status,source,has_output?,decorative?,synthesized?}]；status/source 必须真实。',
      },
    },
    output: textOutput,
    async execute(args, exec){
      guard(exec);
      try {
        const turns = parseJson(args.turns_json, 'turns_json');
        const r = digestHorizon(turns);
        return [
          '模型视野边界（只读投影，tail=' + r.tail + '）',
          '- 视野内 seq：' + r.kept_seqs.join(', '),
          '- 已掉出：' + (r.dropped.length
            ? r.dropped.map(d => `第${d.seq}轮（第${d.from_seq ?? '?'}轮起）`).join('、')
            : '无'),
          '- 不进摘要 seq：' + r.non_real_seqs.join(', '),
          '- 边界不代表用户已感知；用户侧属【真人】待验。',
        ].join('\n');
      } catch (e){ return failMessage('digest_horizon', e); }
    },
  });

  const audit = defineTool({
    name: 'progress_audit',
    description: [
      '按 P1 真实性 / P2 可核对 / P3 可追溯审计一组执行轮，并标出假进度（无 ack 且无真实 token 却声称完成）、演示模拟、综合终版与"数据分析无输入数据"。',
      'P4 可感知性无法从 trace 判定，会明确标为待验；本工具不宣称用户效果成立。',
    ].join(' '),
    parameters: {
      trace_json: {
        type: 'string', required: true,
        description: 'JSON 数组字符串：[{seq,status,source,has_output,ack?,token_count?,decorative?,synthesized?,completion?,question_kind?,has_input_data?,claimed_completed?}]。',
      },
    },
    output: textOutput,
    async execute(args, exec){
      guard(exec);
      try {
        const r = auditProgress(parseJson(args.trace_json, 'trace_json'));
        const lines = [
          '进展真实性审计：' + r.verdict,
          '- 轮数 ' + r.summary.turns + '，真实轮 ' + r.summary.real_turns
            + '，fail ' + r.summary.fail + ' / warn ' + r.summary.warn + ' / info ' + r.summary.info,
          ...r.findings.map(f => `- [${f.severity}] ${f.code}：${f.evidence}`),
          ...r.notes.map(n => '- 注：' + n),
        ];
        return lines.join('\n');
      } catch (e){ return failMessage('progress_audit', e); }
    },
  });

  const sessionReport = defineTool({
    name: 'session_report',
    description: [
      '【显式账本入口】喂一份浏览器导出的账本，一次拿到整份会话全景报告：P1/P2/P3 进展审计 + tail=6 模型视野边界 + Mermaid 思考地图 + 可编辑大纲 + 轮次轨迹。若不想倒数据，改用零入参 session_report_auto。',
      '原来要记 thinking_map_build / digest_horizon / progress_audit 三个工具名和三种参数、还要手动倒数据；三个原子工具本就从同一份账本分叉，此工具收敛为一个入口。',
      '只读派生自调用方账本：不伪造轮次/候选/凭据；候选缺省不编造。报告固定标注 P4【真人】待验。',
    ].join(' '),
    parameters: {
      runs_json: {
        type: 'string', required: true,
        description: '浏览器「导出 runs .json」内容——exportRuns(\'json\') 整包对象或裸 runs 数组的 JSON 字符串。',
      },
      question: { type: 'string', description: '可选，本轮任务；缺省取账本第一条 context。' },
      candidates_json: { type: 'string', description: '可选，真实推演候选 [{label,rationale?,steps?}]；不提供则不编造候选树。' },
      groups_json: { type: 'string', description: '可选，簇分组二维数组 [[0,1],[2]]。' },
      source: { type: 'string', description: '候选来源标注（llm/fast/local/offline）。' },
    },
    output: textOutput,
    async execute(args, exec){
      guard(exec);
      try {
        const payload = JSON.parse(args.runs_json);
        const r = buildFullReport(payload, {
          question: args.question,
          candidates_json: args.candidates_json,
          groups_json: args.groups_json,
          source: args.source,
        });
        return r.markdown;
      } catch (e){ return failMessage('session_report', e); }
    },
  });

  const sessionReportAuto = defineTool({
    name: 'session_report_auto',
    description: [
      '【推荐零入参入口】自动只读当前 DSH 会话日志（session.v*.jsonl.zstd，Node 原生 zstd 解压），一次产出意图主线、tail=6 视野、真实工具 P1 硬证据与诚实边界。',
      '无需导出或粘贴任何 JSON；不调用 8770 后端、不依赖模型端点、不写会话、不新增完成信号。',
      'DSH 日志无候选树/AskUserQuestion 结构时不编造决策或未选之路；source 为 user/tool/assistant，不冒充 llm。',
    ].join(' '),
    parameters: {
      session_id: { type: 'string', description: '可选，指定 DSH 会话 id；省略则取当前 cwd 最近活跃会话' },
      cwd: { type: 'string', description: '可选，工作目录；省略则使用宿主当前目录' },
      tail_intents: { type: 'number', description: '可选，视野窗口（默认 6）' },
    },
    output: textOutput,
    async execute(args, exec){
      guard(exec);
      try {
        const r = buildAutoReport({
          sessionId: args.session_id,
          cwd: args.cwd,
          tailIntents: args.tail_intents,
        });
        return r.markdown;
      } catch (e){ return failMessage('session_report_auto', e); }
    },
  });

  return [sessionReportAuto, sessionReport, thinkingMap, horizon, audit];
}
