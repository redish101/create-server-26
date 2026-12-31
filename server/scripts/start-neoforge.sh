#!/usr/bin/env bash
# 由 MCDR（以及需要时的入口直启模式）调用：在 NeoForge 目录中启动 Java 服务端进程。
set -Eeuo pipefail

MC_DIR="${MC_DIR:-/opt/minecraft}"
NEOFORGE_VERSION="${NEOFORGE_VERSION:-21.1.269}"
BUNDLED_ARGS="libraries/net/neoforged/neoforge/${NEOFORGE_VERSION}/unix_args.txt"

if [ ! -f "$MC_DIR/$BUNDLED_ARGS" ]; then
  echo "ERROR: 找不到 NeoForge 启动参数文件 $MC_DIR/$BUNDLED_ARGS" >&2
  exit 1
fi

cd "$MC_DIR"
exec java @user_jvm_args.txt "@${BUNDLED_ARGS}" nogui
