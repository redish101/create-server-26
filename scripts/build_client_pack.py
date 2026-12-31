#!/usr/bin/env python3
"""按 client/mods.json 下载、校验并打包单个客户端整合包 zip。"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

USER_AGENT = "create-server-26-client-pack/1.0"
CHUNK_SIZE = 1 << 20
RETRIES = 5
SHA512_RE = re.compile(r"^[0-9a-f]{128}$")
VERSION_RE = re.compile(r"^[0-9]{8}(?:\.[0-9]+)?$")
CATEGORIES = {"server-required", "client-core", "client-optional", "client-dependency"}
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


class ChecksumError(ValueError):
    """Raised when a downloaded file does not match the pinned hash/size."""


def validate_manifest(manifest: dict) -> list[dict]:
    """Validate the declarative client manifest and return its mod entries."""
    if not isinstance(manifest, dict):
        raise ValueError("客户端清单根节点必须是 JSON 对象")
    expected_header = {"schemaVersion": 1, "minecraft": "1.21.1", "neoforge": "21.1.269", "java": 21}
    for key, expected in expected_header.items():
        if manifest.get(key) != expected:
            raise ValueError(f"清单字段 {key} 应为 {expected!r}，实际为 {manifest.get(key)!r}")
    mods = manifest.get("mods")
    if not isinstance(mods, list) or not mods:
        raise ValueError("清单缺少非空的 mods 列表")

    seen_ids: set[str] = set()
    seen_filenames: set[str] = set()
    for index, mod in enumerate(mods):
        prefix = f"mods[{index}]"
        if not isinstance(mod, dict):
            raise ValueError(f"{prefix} 必须是对象")
        for key in ("id", "name", "version", "filename", "url", "sha512", "category"):
            if not isinstance(mod.get(key), str) or not mod[key]:
                raise ValueError(f"{prefix}.{key} 必须是非空字符串")
        mod_id = mod["id"]
        prefix = f"mods[{index}] ({mod_id})"
        if mod_id in seen_ids:
            raise ValueError(f"重复的模组 id: {mod_id}")
        seen_ids.add(mod_id)
        filename = mod["filename"]
        if Path(filename).name != filename or not filename.endswith(".jar") or filename in (".", ".."):
            raise ValueError(f"{prefix}.filename 必须是不含路径的 .jar 文件名: {filename!r}")
        if filename in seen_filenames:
            raise ValueError(f"重复的模组文件名: {filename}")
        seen_filenames.add(filename)
        if not SHA512_RE.fullmatch(mod["sha512"]):
            raise ValueError(f"{prefix}.sha512 必须是 128 位小写十六进制")
        size = mod.get("size")
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise ValueError(f"{prefix}.size 必须是正整数")
        parsed = urllib.parse.urlparse(mod["url"])
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(f"{prefix}.url 必须是 HTTP(S) URL")
        category = mod["category"]
        if category not in CATEGORIES:
            raise ValueError(f"{prefix}.category 非法: {category!r}")
        if not isinstance(mod.get("optional"), bool) or not isinstance(mod.get("serverRequired"), bool):
            raise ValueError(f"{prefix} 的 optional/serverRequired 必须是布尔值")
        if mod["optional"] is not (category == "client-optional"):
            raise ValueError(f"{prefix} 的 optional 必须且只能与 client-optional 分类对应")
        if mod["serverRequired"] is not (category == "server-required"):
            raise ValueError(f"{prefix} 的 serverRequired 必须且只能与 server-required 分类对应")
        if not isinstance(mod.get("modIds"), list) or not mod["modIds"] or not all(
            isinstance(item, str) and item for item in mod["modIds"]
        ):
            raise ValueError(f"{prefix}.modIds 必须是非空字符串列表")
        if not isinstance(mod.get("source"), dict):
            raise ValueError(f"{prefix}.source 必须是对象")
    return mods


def file_sha512(path: Path) -> str:
    digest = hashlib.sha512()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_verified(
    url: str,
    destination: Path,
    expected_sha512: str,
    expected_size: int | None = None,
    *,
    attempts: int = RETRIES,
) -> None:
    """Download a file, verify SHA-512/size, and install it atomically."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if file_sha512(destination) == expected_sha512 and (
            expected_size is None or destination.stat().st_size == expected_size
        ):
            return
        destination.unlink()
    partial = destination.with_name(destination.name + ".part")
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as out:
                shutil.copyfileobj(response, out, CHUNK_SIZE)
            actual_hash = file_sha512(partial)
            if actual_hash != expected_sha512:
                raise ChecksumError(f"SHA-512 校验失败: {url}: 期望 {expected_sha512}, 实际 {actual_hash}")
            if expected_size is not None and partial.stat().st_size != expected_size:
                raise ChecksumError(
                    f"大小校验失败: {url}: 期望 {expected_size}, 实际 {partial.stat().st_size}"
                )
            partial.replace(destination)
            return
        except ChecksumError:
            partial.unlink(missing_ok=True)
            raise
        except Exception as exc:  # noqa: BLE001 - retry transient network errors
            last_error = exc
            partial.unlink(missing_ok=True)
            if attempt == attempts:
                break
            delay = 2**attempt
            print(
                f"[retry {attempt}/{attempts - 1}] {url}: {exc}；{delay}s 后重试",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)
    raise RuntimeError(f"下载失败: {url}: {last_error}") from last_error


def collect_mods(manifest: dict, cache_dir: Path) -> list[dict]:
    mods = validate_manifest(manifest)
    cache_dir.mkdir(parents=True, exist_ok=True)
    for mod in mods:
        destination = cache_dir / mod["filename"]
        download_verified(mod["url"], destination, mod["sha512"], mod["size"])
        print(f"[ok] {mod['id']}: {mod['filename']} ({mod['version']})", flush=True)
    return mods


def render_readme(manifest: dict, version: str) -> str:
    mods = validate_manifest(manifest)
    lines = [
        "Create Server 26 客户端整合包",
        f"版本: {version}",
        "Minecraft 1.21.1 / NeoForge 21.1.269 / Java 21",
        "",
        "安装方式",
        "1. 安装 Minecraft 1.21.1、NeoForge 21.1.269 客户端，并使用 Java 21 启动。",
        "2. 关闭游戏后，将本压缩包中的 mods/ 目录解压到游戏目录（.minecraft 或对应实例目录），",
        "   与已有 mods 目录合并。覆盖同名文件前请先备份原有的 mods 目录。",
        "3. 启动游戏并进入服务器。服务端与客户端的模组版本必须一致。",
        "",
        f"本包包含清单中的全部 {len(mods)} 个模组（含标记为“可选”的模组）；不需要可选的模组时，",
        "可删除下列对应 jar，但不要删除与服务器版本一致的必需模组。本包不包含任何游戏 config 文件。",
        "",
        "模组清单",
    ]
    for mod in mods:
        if mod["optional"]:
            label = "可选，已包含"
        elif mod["serverRequired"]:
            label = "与服务器一致的必需模组"
        elif mod["category"] == "client-dependency":
            label = "客户端依赖"
        else:
            label = "客户端核心"
        lines.append(f"- [{label}] {mod['name']} {mod['version']} -> mods/{mod['filename']}")
    lines.extend(
        [
            "",
            "注意：Create 与各 Create 优化模组的精确版本见上表，不要单独升级其中某一个。",
            "",
        ]
    )
    return "\n".join(lines)


def _add_bytes(archive: zipfile.ZipFile, name: str, data: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=ZIP_TIMESTAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = (0o100644 & 0xFFFF) << 16
    archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)


def build_zip(manifest: dict, version: str, cache_dir: Path, output_zip: Path) -> list[dict]:
    """Download/verify all mods and write a deterministic zip with mods/ at its root."""
    if not VERSION_RE.fullmatch(version):
        raise ValueError(f"非法版本号: {version!r}")
    mods = collect_mods(manifest, cache_dir)
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    temp_zip = output_zip.with_name(output_zip.name + ".tmp")
    try:
        with zipfile.ZipFile(temp_zip, "w") as archive:
            _add_bytes(archive, "README.txt", render_readme(manifest, version).encode("utf-8"))
            for mod in sorted(mods, key=lambda item: item["filename"]):
                _add_bytes(archive, f"mods/{mod['filename']}", (cache_dir / mod["filename"]).read_bytes())
        temp_zip.replace(output_zip)
    finally:
        temp_zip.unlink(missing_ok=True)
    return mods


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=root / "client" / "mods.json")
    parser.add_argument("--version", required=True, help="发布日期版本，例如 20261231 或 20261231.1")
    parser.add_argument("--output-dir", type=Path, default=Path("dist"))
    parser.add_argument("--cache-dir", type=Path, default=Path("build") / "client-mods")
    parser.add_argument("--github-output", type=Path, help="追加 zip=/路径 与 mod_count= 的 GitHub Output 文件")
    args = parser.parse_args(argv)

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    output_zip = args.output_dir / f"create-server-26-client-{args.version}.zip"
    mods = build_zip(manifest, args.version, args.cache_dir, output_zip)
    print(f"[done] {output_zip} ({output_zip.stat().st_size} bytes, {len(mods)} mods)", flush=True)
    if args.github_output is not None:
        with args.github_output.open("a", encoding="utf-8") as handle:
            handle.write(f"zip={output_zip}\nmod_count={len(mods)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
