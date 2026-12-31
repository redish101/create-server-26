#!/usr/bin/env python3
"""计算下一次发布日期版本：YYYYMMDD；同日追加 .1、.2 …"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_TIMEZONE = "Asia/Shanghai"


def today_release_date(timezone: str = DEFAULT_TIMEZONE, now: datetime | None = None) -> str:
    """Return today's YYYYMMDD in the release timezone."""
    zone = ZoneInfo(timezone)
    current = now.astimezone(zone) if now is not None else datetime.now(zone)
    return current.strftime("%Y%m%d")


def next_version(tags: list[str], base_date: str) -> str:
    """Return base_date for its first release, otherwise base_date.<max+1>."""
    if not re.fullmatch(r"[0-9]{8}", base_date):
        raise ValueError(f"日期版本必须为 YYYYMMDD 格式: {base_date!r}")
    datetime.strptime(base_date, "%Y%m%d")  # 校验是真实存在的日期
    pattern = re.compile(rf"^v{re.escape(base_date)}(?:\.([0-9]+))?$")
    used_suffixes: list[int] = []
    for raw_tag in tags:
        match = pattern.match(raw_tag.strip())
        if match:
            used_suffixes.append(int(match.group(1)) if match.group(1) else 0)
    if not used_suffixes:
        return base_date
    return f"{base_date}.{max(used_suffixes) + 1}"


def collect_git_tags(repo: Path) -> list[str]:
    result = subprocess.run(
        ["git", "-C", str(repo), "tag", "--list"],
        check=True,
        capture_output=True,
        text=True,
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."), help="用于读取 Git tags 的仓库路径")
    parser.add_argument("--tags-file", type=Path, help="从文件读取已有 tag（每行一个）；不读取 git")
    parser.add_argument("--today", help="覆盖当天日期（YYYYMMDD），用于测试或手工重算")
    parser.add_argument("--timezone", default=DEFAULT_TIMEZONE, help="确定“今天”的时区")
    parser.add_argument("--github-output", type=Path, help="追加 version= 与 tag= 的 GitHub Output 文件")
    args = parser.parse_args(argv)

    if args.tags_file is not None:
        tags = [line.strip() for line in args.tags_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        tags = collect_git_tags(args.repo)
    base_date = args.today or today_release_date(args.timezone)
    version = next_version(tags, base_date)
    outputs = {"version": version, "tag": f"v{version}"}
    text = "".join(f"{key}={value}\n" for key, value in outputs.items())
    if args.github_output is not None:
        with args.github_output.open("a", encoding="utf-8") as handle:
            handle.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
