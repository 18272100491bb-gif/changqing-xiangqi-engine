#!/usr/bin/env python3
"""CI 第一步的票据检查。dispatch.py go 会把这个文件和票一起写进引擎仓库；
新 workflow 的第一个 job/第一步跑它，没票就 exit 1，整条 pipeline 不开跑。

说实话它拦的是手滑绕过，不是蓄意拆门——有人把这步删了照样能跑。
那一头靠巡检（30 分钟抓账外活活儿）加每日对账（连跑完的也算）兜底。

用法：python3 dispatch_guard.py <dispatch-id>
  或环境变量 DISPATCH_ID。池子从 CI 环境变量认，票里没这个池子的份也拒绝。
"""
import json, os, sys
from datetime import datetime, timezone
from pathlib import Path

mid = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("DISPATCH_ID", "")).strip()
if not mid:
    sys.exit("拒绝开跑：没报 dispatch ID。先走 dispatch.py go 拿票。")
ticket = Path(__file__).resolve().parent / ".dispatch" / f"{mid}.json"
if not ticket.exists():
    sys.exit(f"拒绝开跑：{mid} 没有门发的票（{ticket} 不存在）。绕过 dispatch.py 触发的活不跑。")
t = json.loads(ticket.read_text())
pool = ("actions" if os.environ.get("GITHUB_ACTIONS") else
        "circleci" if os.environ.get("CIRCLECI") else
        "gitlab" if os.environ.get("GITLAB_CI") else "")
if pool and pool not in (t.get("split") or {}):
    sys.exit(f"拒绝开跑：{mid} 的票上分池是 {t.get('split')}，没有 {pool} 的份。")
age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(t["issued_at"])).total_seconds() / 3600
if age_h > 24 * 7:
    sys.exit(f"拒绝开跑：{mid} 的票是 {age_h:.0f} 小时前发的，过期了，重新走门。")
print(f"票据通过：{mid} {t.get('split')}，{t['issued_at']} 由 {t.get('by')} 在门里领的。")
