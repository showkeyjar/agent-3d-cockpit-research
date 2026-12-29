/* test_p4_apparatus_ui.js — P4 真人装置层：两份采集工具与 progress-report@1 绑定回归
 * 纯前端 file://，零模型槽；验证：
 *   1. 真实宿主快照通过 Python 与浏览器 JS 逐字段同指纹
 *   2. 粘贴合法报告绑定成功，绝不自动填写主观量表
 *   3. 绑定字段写入记录与 CSV，裸载荷与 {progress_report} 包装均可
 *   4. 非法契约拒绝绑定，不污染记录
 *   5. 「下一位被试」清空绑定状态；0 JS 错误
 */
const { resolveChromePath } = require('./chrome_helper');
const { chromium } = require('playwright-core');
const { execFileSync } = require('child_process');
const path = require('path');

const EXE = resolveChromePath();
const ROOT = 'D:/code/ai/agent-3d-cockpit-research';
const PY = 'D:/tools/Python312/python.exe';
const BIND_JS = require('./p4-report-bind.js');

let pass = 0, fail = 0;
const check = (name, ok, extra='') => {
  console.log(`  ${ok?'✅':'❌'} ${name}${extra?'  '+extra:''}`);
  ok?pass++:fail++;
};

function realReport(){
  return JSON.parse(execFileSync(PY, [ROOT+'/tools/p4_apparatus.py', 'snapshot'], {encoding:'utf8'}));
}
function pyDigest(report){
  const code = 'import sys,json;sys.path.insert(0,r"'+ROOT+'/tools");import p4_apparatus as p;' +
               'print(json.dumps(p.extract_report_digest(json.load(sys.stdin))))';
  return JSON.parse(execFileSync(PY, ['-c', code], {input: JSON.stringify(report), encoding:'utf8'}));
}
async function newPage(browser, file){
  const page = await browser.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e)));
  await page.goto('file:///' + ROOT + '/tools/' + file, {waitUntil:'load'});
  return {page, errs};
}
async function pick(page, name, value){
  await page.locator(`input[name="${name}"][value="${value}"]`).evaluate(el=>{
    el.checked = true;
    const lbl = el.closest('label'); if(lbl) lbl.classList.add('on');
  });
}

(async()=>{
  const report = realReport();
  const expected = pyDigest(report);
  const browser = await chromium.launch({ executablePath: EXE, headless:true });
  try {
    console.log('\n=== 1 跨语言同指纹（真实会话快照） ===');
    check('JS 与 Python 摘要逐字段一致',
      JSON.stringify(BIND_JS.extractReportDigest(report)) === JSON.stringify(expected),
      'fp=' + expected.report_fp);

    console.log('\n=== 2 m-instrument.html 绑定与零自动填分 ===');
    {
      const {page, errs} = await newPage(browser, 'm-instrument.html');
      await page.evaluate(()=>localStorage.clear());
      await page.check('#consentChk'); await page.click('#btnStart');
      await page.click('[data-arm="B"]'); await page.click('#btnToSurvey');
      const before = await page.$$eval('#scrSurvey input[type=radio]:checked', els=>els.length);
      check('绑定前主观量表零选中', before===0);
      await page.fill('#reportJson', JSON.stringify({progress_report: report}));
      await page.click('#btnBindReport');
      const status = await page.textContent('#reportBindStatus');
      check('{progress_report} 包装绑定成功', status.includes(expected.report_fp), status.trim().slice(0,110));
      const after = await page.$$eval('#scrSurvey input[type=radio]:checked', els=>els.length);
      check('绑定后仍零自动填分', after===0);

      for(let i=1;i<=7;i++) await pick(page, 's'+i, 5);
      for(let i=1;i<=3;i++) await pick(page, 'f'+i, 6);
      for(const k of ['fp_noticed','found_product','named_step','recited_evidence','took_result']) await pick(page,k,1);
      await page.click('#btnSubmit');
      const rec = await page.evaluate(()=>JSON.parse(localStorage.getItem('m-exp-records')||'[]')[0]);
      check('M2 记录含全部 11 个客观字段',
        BIND_JS.DIGEST_KEYS.every(k=>rec[k]===expected[k]));
      check('M2 主观分数未被客观侧覆盖', rec.s5===5 && rec.f1===6 && rec.arm==='B');
      const csv = await page.evaluate(()=>window.toCSV(JSON.parse(localStorage.getItem('m-exp-records')||'[]')));
      const header = csv.replace(/^\uFEFF/,'').split('\n')[0].split(',');
      const row = csv.trim().split('\n')[1].split(',');
      check('M2 CSV 含 report_fp 且值对齐',
        header.includes('report_fp') && row[header.indexOf('report_fp')]===expected.report_fp);
      await page.click('#btnNext');
      check('下一位被试清空报告绑定',
        (await page.inputValue('#reportJson'))==='' && (await page.textContent('#reportBindStatus')).includes('未绑定'));
      check('M2 页面 0 JS 错误', errs.length===0, errs.join('|'));
      await page.close();
    }

    console.log('\n=== 3 rq5-instrument.html 绑定与 ≥7 轮门槛 ===');
    {
      const {page, errs} = await newPage(browser, 'rq5-instrument.html');
      await page.evaluate(()=>window.__rq5.clear());
      await page.check('#consentChk'); await page.click('#btnStart');
      await page.click('#btnToObs'); await page.fill('#rounds_done','9'); await page.click('#btnToSurvey');
      const before = await page.$$eval('#scrSurvey input[type=radio]:checked', els=>els.length);
      check('绑定前 r 量表零选中', before===0);
      await page.fill('#reportJson', JSON.stringify(report));
      await page.click('#btnBindReport');
      const status = await page.textContent('#reportBindStatus');
      check('裸 progress-report@1 绑定成功', status.includes(expected.report_fp), status.trim().slice(0,110));
      check('绑定后仍零自动填分',
        (await page.$$eval('#scrSurvey input[type=radio]:checked', els=>els.length))===0);
      for(let i=1;i<=5;i++) await pick(page, 'r'+i, 7);
      await pick(page, 'rq_anchor_recalled', 1); await pick(page, 'rq_thread_used', 0);
      await page.click('#btnSubmit');
      const rec = await page.evaluate(()=>window.__rq5.records[0]);
      check('RQ5 记录含全部 11 个客观字段', BIND_JS.DIGEST_KEYS.every(k=>rec[k]===expected[k]));
      check('RQ5 主观分数与轮数未被覆盖', rec.r5===7 && rec.rounds_done===9);
      const csv = await page.evaluate(()=>window.__rq5.toCSV(window.__rq5.records));
      const header = csv.replace(/^\uFEFF/,'').split('\n')[0].split(',');
      const row = csv.trim().split('\n')[1].split(',');
      check('RQ5 CSV 含 report_fp 且值对齐',
        header.includes('report_fp') && row[header.indexOf('report_fp')]===expected.report_fp);
      // 非法契约
      await page.click('#btnNext');
      await page.check('#consentChk'); await page.click('#btnStart');
      await page.click('#btnToObs'); await page.click('#btnToSurvey');
      await page.fill('#reportJson', JSON.stringify({...report, schema:'progress-report@0'}));
      await page.click('#btnBindReport');
      check('非法契约拒绝绑定且不污染记录',
        (await page.textContent('#reportBindStatus')).includes('未绑定') &&
        (await page.evaluate(()=>window.__rq5.records.length))===1);
      check('RQ5 页面 0 JS 错误', errs.length===0, errs.join('|'));
      await page.close();
    }
  } catch(e){
    check('脚本执行无异常', false, String(e));
  } finally {
    await browser.close();
  }
  console.log(`\n结果：${pass} 通过 / ${fail} 失败`);
  process.exit(fail?1:0);
})();
