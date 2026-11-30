/**
 * DSH 工具插件入口：@xidong-ai/dsh-thinking-map
 *
 * 宿主（DeepSeek Harness）提供 defineTool；注册是 effect-based，
 * 插件 fiber 卸载时工具自动撤销，不写任何用户状态。
 */
import { defineTool } from '@deepseek-ai/dsh-tools';
import { createTools } from './tools.js';

export const name = 'thinking-map';
export const inject = ['tools'];

export function apply(ctx){
  for (const tool of createTools(defineTool)) ctx.tools.register(tool);
}
