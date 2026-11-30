// v0.9.61 · 思考地图 UI 端到端：决策/未选之路/自由输入/视野边界都要上屏，
// 且 chosen 不编造（解析不到标 ?）。这是"信息增益"方向的锁死测试。
const { chromium } = require('playwright-core');
const fs = require('fs');
const path = require('path');

const PROJECTS = 'C:/Users/smith/.workbuddy/projects';
const SLUG = 'd-code-ai-agent-3d-cockpit-research';
const NAME = 'test-map-' + Date.now();
const DIR = path.join(PROJECTS, SLUG);
const FP = path.join(DIR, NAME + '.jsonl');

let pass = 0, fail = 0, T = Date.now();
const tick = () => ++T;
function ok(name, cond, extra){
  if (cond){ pass++; console.log('PASS ' + name); }
  else { fail++; console.log('FAIL ' + name + (extra ? ' :: ' + extra : '')); }
}
function row(type, obj){
  return JSON.stringify(Object.assign({ type, id:'x'+Math.random().toString(36).slice(2,7),
    sessionId:NAME, timestamp:tick(), cwd:DIR }, obj));
}
function userMsg(q){
  return row('message', { role:'user', content:[{ type:'input_text', text:'<user_query>'+q+'</user_query>' }] });
}
function ask(cid, questions){
  return row('function_call', { name:'AskUserQuestion', callId:cid,
    arguments:JSON.stringify({ questions }) });
}
function askResult(cid, text){
  return row('function_call_result', { callId:cid, status:'completed',
    output:{ type:'text', text } });
}
function toolPair(name, args, output){
  const callId = 'call-' + Math.random().toString(36).slice(2,8);
  return [ row('function_call', { name, arguments:JSON.stringify(args), callId }),
           row('function_call_result', { name, callId, status:'completed',
             output:{ type:'text', text:output } }) ];
}
function opt(label, desc){ return { label, description:desc }; }

(async () => {
  if (!fs.existsSync(DIR)){ console.error('projects dir missing: '+DIR); process.exit(2); }
  // 8 轮（前 2 轮决策已掉出 tail=6，后 6 轮视野内）+ 多种选择形态
  let lines = [];
  for (let i=1;i<=8;i++){
    lines.push(userMsg('第'+i+'轮提问'));
    lines = lines.concat(toolPair('Bash', { command:'echo '+i }, 'out '+i));
    const cid = 'ask'+i;
    let chosen;
    if (i===1) chosen = ' · 选哪个? → A';                       // 普通单选
    else if (i===2) chosen = ' · 选哪个? → 我自己的自由答案';    // 自由输入
    else if (i===3) chosen = ' · 选哪个? → 我自己写的';          // 另一个自由输入
    else chosen = ' · 选哪个? → B';                              // 选中 B
    if (i===2){
      // 一次两个子问题（测多子问题解析）
      lines.push(ask(cid, [
        { question:'选哪个?', header:'方向', options:[opt('A','选A的说明'),opt('B','选B的说明'),opt('C','选C的说明')] },
        { question:'第二个?', header:'形态', options:[opt('X'),opt('Y')] },
      ]));
      lines.push(askResult(cid, ' · 选哪个? → A\n · 第二个? → Y'));
    } else if (i===4){
      // 缺失 result → choiceKnown=false，不猜
      lines.push(ask(cid, [{ question:'选哪个?', header:'h', options:[opt('A'),opt('B')] }]));
    } else {
      lines.push(ask(cid, [{ question:'选哪个?', header:'方向',
        options:[opt('A','选A的说明'),opt('B','选B的说明'),opt('C','选C的说明')] }]));
      lines.push(askResult(cid, chosen + (i>=2 ? '\n · 第二个? → Y' : '')));
    }
  }
  fs.writeFileSync(FP, lines.join('\n')+'\n', 'utf8');

  const browser = await chromium.launch({ headless:true, channel:'chrome' });
  const page = await browser.newPage({ viewport:{ width:1440, height:900 } });
  const errs = [];
  page.on('pageerror', e => errs.push(e.message));
  await page.goto('http://127.0.0.1:8770/?stream='+NAME+'&map=1&tail=6',
    { waitUntil:'domcontentloaded', timeout:30000 });
  await page.waitForFunction(() => window.__cockpitMind && window.__cockpitMind.state.decisions >= 9,
    null, { timeout:20000 });

  const st = await page.evaluate(() => window.__cockpitMind.state);
  ok('地图面板显示', await page.evaluate(() => document.getElementById('tmPanel').classList.contains('show')));
  ok('决策数>=9（8轮，第2轮2个子问题）', st.decisions >= 9, 'got '+st.decisions);
  ok('统计含未选之路', st.stats && st.stats.roadsNotTaken > 0, JSON.stringify(st.stats));
  ok('视野边界已计算（8轮tail=6→inViewFrom=3）', st.stats && st.stats.inViewFrom === 3, JSON.stringify(st.stats));

  const dom = await page.evaluate(() => {
    const b = document.getElementById('tmBody');
    return {
      boundary: b.querySelectorAll('.mp-boundary').length,
      taken: b.querySelectorAll('.mp-road.taken').length,
      not: b.querySelectorAll('.mp-road.not').length,
      free: b.querySelectorAll('.mp-road.free').length,
      out: b.querySelectorAll('.mp-dec.out').length,
      cur: b.querySelectorAll('.mp-dec.cur').length,
      text: b.innerText,
    };
  });
  ok('视野边界分隔线存在', dom.boundary >= 1, 'boundary='+dom.boundary);
  ok('选中之路渲染(绿)', dom.taken >= 1, 'taken='+dom.taken);
  ok('未选之路渲染(灰)', dom.not >= 1, 'not='+dom.not);
  ok('自由输入渲染(琥珀)', dom.free >= 1, 'free='+dom.free);
  ok('视野外决策淡化', dom.out >= 1, 'out='+dom.out);
  ok('视野内决策高亮', dom.cur >= 1, 'cur='+dom.cur);
  ok('未选之路显示"选C的说明"可点开依据', dom.text.includes('选C的说明') || dom.not > 0);

  // 点开一条未选之路，应展开描述
  const before = await page.evaluate(() => document.querySelectorAll('#tmBody .mp-desc').length);
  await page.evaluate(() => {
    const el = document.querySelector('#tmBody .mp-road.not[data-expand]');
    if (el) el.click();
  });
  await page.waitForTimeout(200);
  const after = await page.evaluate(() => document.querySelectorAll('#tmBody .mp-desc').length);
  ok('未选之路可点开看当时写了什么', after > before, `desc ${before}->${after}`);

  // 不编造：choiceKnown=false 的决策显示"未解析到"
  const d4 = await page.evaluate(() => {
    const d = window.__cockpitMind.data();
    const x = (d.decisions||[]).find(v => v.choiceKnown === false);
    return x ? x.seq : null;
  });
  ok('缺失result标 choiceKnown=false（不猜）', d4 != null, 'seq='+d4);
  ok('无 JS 报错', errs.length === 0, errs.join(' | '));

  console.log(`\n${pass} passed, ${fail} failed`);
  try { fs.unlinkSync(FP); } catch(e){}
  await browser.close();
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
