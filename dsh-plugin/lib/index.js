/**
 * DSH 工具插件入口：@xidong-ai/dsh-thinking-map（dual-face 的 host 半身）
 *
 * 宿主（DeepSeek Harness）提供 defineTool；注册是 effect-based，
 * 插件 fiber 卸载时工具与会话桥自动撤销，不写用户状态。
 * 浏览器侧面板见 ./client.js（由 dsh.client + exports["./client"] 自动发现）。
 */
import { defineTool } from '@deepseek-ai/dsh-tools';
import { createTools } from './tools.js';
import { attachSessionSync } from './host-sync.js';

export const name = 'thinking-map';
export const inject = ['tools'];

const DEFAULT_REPLAY_DIR = 'C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/replay';

export function apply(ctx){
  for (const tool of createTools(defineTool)) ctx.tools.register(tool);
  // 每轮结束把真实 DSH 会话投影到 8770 的只读 replay/ 通道，供右侧栏常驻面板跟随；
  // 目录不存在或 8770 未启动时静默 no-op，不影响五个只读工具。
  const replayDir = process.env.COCKPIT_REPLAY_DIR || DEFAULT_REPLAY_DIR;
  ctx.effect(() => attachSessionSync(ctx, { replayDir }), 'thinking-map: session sync');
}
