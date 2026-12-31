#!/usr/bin/env python3
"""Download and verify the pinned prebuilt server mods for the Docker build."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

USER_AGENT = "create-server-26-server-builder/1.0"
CHUNK_SIZE = 1 << 20
RETRIES = 5


def file_digest(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_verified(
    url: str,
    destination: Path,
    expected_hash: str,
    *,
    algorithm: str = "sha512",
    expected_size: int | None = None,
) -> None:
    """Download with retries, verify hash/size, then atomically install the file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if file_digest(destination, algorithm) == expected_hash and (
            expected_size is None or destination.stat().st_size == expected_size
        ):
            print(f"[skip] {destination.name} 已存在且校验通过", flush=True)
            return
        destination.unlink()

    partial = destination.with_name(destination.name + ".part")
    last_error: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as out:
                shutil.copyfileobj(response, out, CHUNK_SIZE)
            actual_hash = file_digest(partial, algorithm)
            if actual_hash != expected_hash:
                raise ValueError(
                    f"{algorithm} 校验失败: {url}: 期望 {expected_hash}, 实际 {actual_hash}"
                )
            if expected_size is not None and partial.stat().st_size != expected_size:
                raise ValueError(
                    f"大小校验失败: {url}: 期望 {expected_size}, 实际 {partial.stat().st_size}"
                )
            partial.replace(destination)
            print(f"[ok] {destination.name} ({destination.stat().st_size} bytes)", flush=True)
            return
        except Exception as exc:  # noqa: BLE001 - retry network and checksum errors alike
            last_error = exc
            partial.unlink(missing_ok=True)
            if attempt == RETRIES:
                break
            delay = 2**attempt
            print(
                f"[retry {attempt}/{RETRIES - 1}] {url}: {exc}；{delay}s 后重试",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)
    raise RuntimeError(f"下载失败: {url}: {last_error}") from last_error


def build_all(lockfile: Path, output_dir: Path) -> None:
    lock = json.loads(lockfile.read_text(encoding="utf-8"))
    mods = lock.get("mods")
    if not isinstance(mods, list) or not mods:
        raise ValueError("mods.lock.json 缺少非空的 mods 列表")
    output_dir.mkdir(parents=True, exist_ok=True)

    filenames: set[str] = set()
    for mod in mods:
        filename = mod["filename"]
        if Path(filename).name != filename or not filename.endswith(".jar") or filename in filenames:
            raise ValueError(f"非法或重复的模组文件名: {filename}")
        filenames.add(filename)
        if "build" in mod:
            raise ValueError(f"服务端模组 {mod['id']} 不支持源码构建，请提供预构建 JAR")
        download = mod.get("download")
        if not isinstance(download, dict):
            raise ValueError(f"服务端模组 {mod['id']} 缺少 download 配置")
        download_verified(
            download["url"],
            output_dir / filename,
            download["sha512"],
            algorithm="sha512",
            expected_size=download.get("size"),
        )
    print(f"[done] 共准备 {len(mods)} 个服务端模组", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lockfile", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build_all(args.lockfile, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
