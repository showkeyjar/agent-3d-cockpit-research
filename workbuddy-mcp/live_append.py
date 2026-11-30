#!/usr/bin/env python3
"""live 联动写入通道：助手在 WorkBuddy 对话里每完成一步真实工作，
用本脚本把「带凭据的一步」追加进 live 账本，3D 驾驶舱 ?live=<name> 轮询到即长节点。

诚实边界：
- 只写调用方明确给出的 context/output/source，不读会话、不伪造凭据、不冒充模型执行链。
- source 缺省 'assistant'（助手自己记的一步），不是 'llm'——按项目判据这不是"真实执行轮"，
  3D 里会显示为"不进摘要"灰蓝，这是纪律不是 bug。
- 不新增完成信号、不改执行链；纯粹是对话进展的只读投影数据。

用法：
  python live_append.py --name live-abc123 \\
      --context "诊断出脱节根因" \\
      --output "replay/ 里账本与对话无通道；路由200、渲染正常" \\
      [--source assistant] [--completion achieved] [--status done]
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_LIVE_DIR = "C:/Users/smith/WorkBuddy/2026-11-03-19-18-08/agent-3d-cockpit/replay"
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def append(name, context, output, source, completion, status, directory, ok):
    if not NAME_RE.match(name):
        raise ValueError("name 非法：只允许字母数字-_，1-80 字符")
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    fp = d / (name + ".json")
    if fp.is_file():
        try:
            payload = json.loads(fp.read_text(encoding="utf-8"))
            runs = payload.get("runs", []) if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
        except Exception:
            runs = []
    else:
        runs = []
    seq = max([int(r.get("seq", 0)) for r in runs if isinstance(r, dict)], default=0) + 1
    run = {
        "run_id": "live" + str(seq),
        "seq": seq,
        "status": status,
        "context": context,
        "output": output,
        "exec": {
            "source": source,
            "ok": bool(ok),
            "tokens": None,
            "completion": completion,
            "decorative": False,
            "synthesized": False,
        },
    }
    runs.append(run)
    payload = {"schema": "agent-3d-cockpit/live@1", "note": "助手在对话中写入的进展投影，非模型执行链证据", "runs": runs}
    # 原子写：先写临时文件再替换，避免 3D 轮询读到半截 JSON。
    tmp = fp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, fp)
    return seq


def main():
    ap = argparse.ArgumentParser(description="live 联动写入通道")
    ap.add_argument("--name", required=True, help="live 会话名（对应 ?live=<name>）")
    ap.add_argument("--context", required=True, help="这一步做了什么（问题/动作）")
    ap.add_argument("--output", required=True, help="凭据：真实发生的文件/测试/工具结果")
    ap.add_argument("--source", default="assistant", help="来源标识，默认 assistant（不得冒充 llm）")
    ap.add_argument("--completion", default="achieved", help="达成度 achieved/partial/need_input")
    ap.add_argument("--status", default="done", help="状态 done/failed/interrupted")
    ap.add_argument("--directory", default=DEFAULT_LIVE_DIR, help="live 账本目录")
    ap.add_argument("--not-ok", action="store_true", help="标记该步 exec.ok=false")
    a = ap.parse_args()
    try:
        seq = append(a.name, a.context, a.output, a.source, a.completion, a.status,
                     a.directory, not a.not_ok)
    except Exception as e:
        print("ERROR: " + str(e), file=sys.stderr)
        return 2
    print("appended seq=%d -> %s/%s.json" % (seq, a.directory, a.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
