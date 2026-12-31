#!/usr/bin/env python3
"""定时兜底守卫：若今天（北京时间）已有成功的定时运行，则跳过本次，避免重复签到和重复推送。

退出码：
  0 — 继续执行本次签到流程（当天还没有成功运行 / 查询失败时保守放行 / 非定时触发）
  1 — 本次为兜底触发且当天已成功，应跳过后续步骤
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BEIJING = timezone(timedelta(hours=8))


def main() -> int:
    if os.environ.get("GITHUB_EVENT_NAME") != "schedule":
        print("非定时触发（手动运行），守卫放行")
        return 0

    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if not token or not repo:
        print("缺少 GitHub 运行环境变量，守卫放行")
        return 0

    since = os.environ.get("GUARD_SINCE_UTC")
    if not since:
        midnight_bj = datetime.now(BEIJING).replace(hour=0, minute=0, second=0, microsecond=0)
        since = midnight_bj.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    query = urllib.parse.urlencode(
        {
            "event": "schedule",
            "status": "success",
            "branch": os.environ.get("GITHUB_REF_NAME", "main"),
            "created": f">={since}",
            "per_page": 50,
        }
    )
    url = f"https://api.github.com/repos/{repo}/actions/runs?{query}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "workbuddy-checkin-guard",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # 查询失败时宁可多跑一次也不漏跑（签到本身幂等）
        print(f"守卫查询失败（{exc}），为防漏跑继续执行")
        return 0

    runs = [r for r in data.get("workflow_runs", []) if str(r.get("id")) != run_id]
    if runs:
        hit = runs[0]
        print(
            f"今日已有成功的定时运行 #{hit.get('id')}（创建于 {hit.get('created_at')}），"
            "本次兜底跳过，不再重复签到/推送"
        )
        return 1

    print("今日尚无成功的定时运行，本次继续执行")
    return 0


if __name__ == "__main__":
    sys.exit(main())
