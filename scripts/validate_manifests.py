#!/usr/bin/env python3
"""校验 server/mods.lock.json 与 client/mods.json 的结构、锁定版本和跨清单一致性。"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_client_pack import validate_manifest  # noqa: E402

EXPECTED_HEADER = {"schemaVersion": 1, "minecraft": "1.21.1", "neoforge": "21.1.269", "java": 21}
SERVER_IDS = [
    "create", "lithium", "ferritecore", "modernfix", "scalablelux", "clumps", "spark",
    "alltheleaks", "kineticboost", "cao", "stellar", "arcadia", "lazytick", "threaded-trains",
    "skinrestorer",
]
CLIENT_IDS = [
    "create", "lithium", "ferritecore", "modernfix", "scalablelux", "clumps", "spark",
    "alltheleaks", "kineticboost", "cao", "stellar", "arcadia", "lazytick", "threaded-trains",
    "xaeros-minimap", "xaeros-world-map", "jade", "jei", "mezzconfig", "forgematica", "mafglib",
    "sodium", "iris", "immediatelyfast", "entityculling", "inventory-tweaks", "lambdynamiclights",
]
OPTIONAL_IDS = {"xaeros-world-map", "iris", "inventory-tweaks", "lambdynamiclights"}
SERVER_ONLY_IDS = {"skinrestorer"}
SERVER_REQUIRED_IDS = set(CLIENT_IDS) & set(SERVER_IDS)
SERVER_GROUPS = {"create", "performance-base", "create-optimization", "server-utility"}
SHA512_RE = re.compile(r"^[0-9a-f]{128}$")


def _validate_filename(filename: object) -> bool:
    return (
        isinstance(filename, str)
        and filename.endswith(".jar")
        and Path(filename).name == filename
        and filename not in (".", "..")
    )


def validate_server_lock(lock: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(lock, dict):
        return ["server/mods.lock.json 根节点必须是对象"]
    for key, expected in EXPECTED_HEADER.items():
        if lock.get(key) != expected:
            errors.append(f"server/mods.lock.json: {key} 应为 {expected!r}")
    mods = lock.get("mods")
    if not isinstance(mods, list) or not mods:
        return errors + ["server/mods.lock.json 缺少非空的 mods 列表"]

    actual_ids = [mod.get("id") if isinstance(mod, dict) else None for mod in mods]
    if actual_ids != SERVER_IDS:
        errors.append(f"server/mods.lock.json 的模组顺序/集合不符合锁定清单: {actual_ids}")
    filenames: set[str] = set()
    all_mod_ids: set[str] = set()
    for mod in mods:
        if not isinstance(mod, dict):
            errors.append("server/mods.lock.json 的 mods 元素必须是对象")
            continue
        mod_id = mod.get("id", "<missing>")
        prefix = f"server mod {mod_id}"
        filename = mod.get("filename")
        if not _validate_filename(filename):
            errors.append(f"{prefix}: filename 必须是不含路径的 .jar 文件名")
        elif filename in filenames:
            errors.append(f"{prefix}: 重复的 filename {filename}")
        else:
            filenames.add(filename)
        mod_ids = mod.get("modIds")
        if not isinstance(mod_ids, list) or not mod_ids or not all(isinstance(item, str) and item for item in mod_ids):
            errors.append(f"{prefix}: modIds 必须是非空字符串列表")
        elif all_mod_ids.intersection(mod_ids):
            errors.append(f"{prefix}: modIds 与其他模组重复: {sorted(all_mod_ids.intersection(mod_ids))}")
        else:
            all_mod_ids.update(mod_ids)
        for key in ("name", "version", "notes"):
            if not isinstance(mod.get(key), str) or not mod[key]:
                errors.append(f"{prefix}: {key} 必须是非空字符串")
        if mod.get("group") not in SERVER_GROUPS:
            errors.append(f"{prefix}: group 非法: {mod.get('group')!r}")
        expected_server_only = mod_id in SERVER_ONLY_IDS
        if mod.get("serverOnly") is not expected_server_only:
            if expected_server_only:
                errors.append(f"{prefix}: serverOnly 应为 True（纯服务端模组，不进入客户端包）")
            else:
                errors.append(f"{prefix}: serverOnly 应为 False（服务端/客户端共用的预构建下载模组）")
        source = mod.get("source")
        if not isinstance(source, dict):
            errors.append(f"{prefix}: source 必须是对象")
        elif not str(source.get("url", "")).startswith("https://"):
            errors.append(f"{prefix}: source.url 必须使用 https")

        if "build" in mod:
            errors.append(f"{prefix}: 不支持源码构建，所有模组都必须是预构建下载")
        download = mod.get("download")
        if not isinstance(download, dict):
            errors.append(f"{prefix}: 缺少 download 配置")
        else:
            if not str(download.get("url", "")).startswith("https://"):
                errors.append(f"{prefix}: download.url 必须使用 https")
            if not isinstance(download.get("sha512"), str) or not SHA512_RE.fullmatch(download["sha512"]):
                errors.append(f"{prefix}: download.sha512 必须是 128 位小写十六进制")
            size = download.get("size")
            if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
                errors.append(f"{prefix}: download.size 必须是正整数")
    return errors


def validate_repository(repo_root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    try:
        server_lock = json.loads((repo_root / "server" / "mods.lock.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"无法读取 server/mods.lock.json: {exc}"]
    try:
        client_manifest = json.loads((repo_root / "client" / "mods.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"无法读取 client/mods.json: {exc}"]

    errors.extend(validate_server_lock(server_lock))
    try:
        client_mods = validate_manifest(client_manifest)
    except ValueError as exc:
        errors.append(f"client/mods.json: {exc}")
        client_mods = []

    server_mods = [mod for mod in server_lock.get("mods", []) if isinstance(mod, dict)] if isinstance(server_lock, dict) else []
    if len(client_mods) != len(CLIENT_IDS):
        errors.append(f"client/mods.json 应包含 {len(CLIENT_IDS)} 个模组，实际 {len(client_mods)} 个")
    client_ids = [mod["id"] for mod in client_mods]
    if client_ids != CLIENT_IDS:
        errors.append(f"client/mods.json 的模组顺序/集合不符合锁定清单: {client_ids}")
    if {mod["id"] for mod in client_mods if mod["optional"]} != OPTIONAL_IDS:
        errors.append("client/mods.json 的可选模组集合不符合预期")
    if {mod["id"] for mod in client_mods if mod["serverRequired"]} != SERVER_REQUIRED_IDS:
        errors.append("client/mods.json 的 server-required 集合不符合预期")
    for mod in client_mods:
        prefix = f"client mod {mod['id']}"
        if not mod["url"].startswith("https://"):
            errors.append(f"{prefix}: url 必须使用 https")
        if not str(mod["source"].get("url", "")).startswith("https://"):
            errors.append(f"{prefix}: source.url 必须使用 https")
        if not isinstance(mod.get("notes"), str) or not mod["notes"]:
            errors.append(f"{prefix}: notes 必须是非空字符串")

    server_by_id = {mod.get("id"): mod for mod in server_mods}
    client_by_id = {mod["id"]: mod for mod in client_mods}
    for mod_id in sorted(SERVER_ONLY_IDS):
        if mod_id in client_by_id:
            errors.append(f"纯服务端模组 {mod_id} 不应出现在客户端清单中")
    for mod_id in SERVER_IDS:
        if mod_id in SERVER_ONLY_IDS:
            continue
        server_mod = server_by_id.get(mod_id)
        client_mod = client_by_id.get(mod_id)
        if server_mod is None or client_mod is None:
            errors.append(f"服务端模组 {mod_id} 必须同时出现在客户端 server-required 清单中")
            continue
        download = server_mod.get("download") if isinstance(server_mod.get("download"), dict) else {}
        comparisons = {
            "version": (server_mod.get("version"), client_mod.get("version")),
            "filename": (server_mod.get("filename"), client_mod.get("filename")),
            "sha512": (download.get("sha512"), client_mod.get("sha512")),
            "size": (download.get("size"), client_mod.get("size")),
            "modIds": (server_mod.get("modIds"), client_mod.get("modIds")),
        }
        for field, (server_value, client_value) in comparisons.items():
            if server_value != client_value:
                errors.append(f"模组 {mod_id} 在服务端与客户端清单中的 {field} 不一致")
        if client_mod.get("category") != "server-required" or client_mod.get("optional") is not False:
            errors.append(f"客户端模组 {mod_id} 必须标记为 server-required 且非可选")

    server_filenames = {mod.get("filename") for mod in server_mods}
    client_filenames = {mod.get("filename") for mod in client_mods}
    if len(client_filenames) != len(client_mods):
        errors.append("client/mods.json 存在重复 filename")
    if len(server_filenames) != len(server_mods):
        errors.append("server/mods.lock.json 存在重复 filename")
    return errors


def main() -> int:
    errors = validate_repository(ROOT)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    server_lock = json.loads((ROOT / "server" / "mods.lock.json").read_text(encoding="utf-8"))
    client_manifest = json.loads((ROOT / "client" / "mods.json").read_text(encoding="utf-8"))
    optional_count = sum(1 for mod in client_manifest["mods"] if mod["optional"])
    server_only_count = sum(1 for mod in server_lock["mods"] if mod.get("serverOnly"))
    print(
        f"OK: server {len(server_lock['mods'])} mods ({server_only_count} server-only); "
        f"client {len(client_manifest['mods'])} mods ({optional_count} optional, all included)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
