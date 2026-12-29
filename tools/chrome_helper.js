// tools/ 下的 Playwright 测试沿用 prototype/chrome_helper.js 的浏览器路径解析，
// 避免在 tools/ 里复制一份实现。
module.exports = require('../prototype/chrome_helper');
