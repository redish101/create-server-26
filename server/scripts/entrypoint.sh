#!/usr/bin/env bash
# Create Server 26 容器入口：首次启动准备配置、校验 EULA、应用关键环境变量，再交由 MCDR 启动 NeoForge。
set -Eeuo pipefail

MC_DIR="${MC_DIR:-/opt/minecraft}"
DATA_DIR="${DATA_DIR:-/data}"
REFERENCE_DIR="$MC_DIR/reference"
SERVER_PROPERTIES="$DATA_DIR/server.properties"
EULA_FILE="$DATA_DIR/eula.txt"
JVM_ARGS_FILE="$DATA_DIR/user_jvm_args.txt"
MCDR_DIR="$DATA_DIR/mcdr"
MCDR_CONFIG="$MCDR_DIR/config.yml"
MCDR_PERMISSION="$MCDR_DIR/permission.yml"
MCDR_TEMPLATE_DIR="$REFERENCE_DIR/mcdr"

DEFAULT_JVM_OPTS="-Xms4G -Xmx4G -XX:+UseG1GC -XX:+DisableExplicitGC -XX:MaxTenuringThreshold=1"
JVM_OPTS="${JVM_OPTS:-$DEFAULT_JVM_OPTS}"
MOTD="${MOTD:-Create Server 26 | NeoForge 1.21.1}"
EULA="${EULA:-false}"
ENABLE_MCDR="${ENABLE_MCDR:-true}"
ENABLE_RCON="${ENABLE_RCON:-false}"
RCON_PORT="${RCON_PORT:-25575}"
RCON_PASSWORD="${RCON_PASSWORD:-}"
NEOFORGE_VERSION="${NEOFORGE_VERSION:-21.1.269}"

mkdir -p "$DATA_DIR"/{world,config,logs,crash-reports,defaultconfigs,local,debug}
if [ ! -f "$SERVER_PROPERTIES" ]; then
  cp "$REFERENCE_DIR/server.properties.reference" "$SERVER_PROPERTIES"
  echo "[entrypoint] 已根据参考模板创建 $SERVER_PROPERTIES"
fi

set_property() {
  local file="$1" key="$2" value="$3" escaped
  escaped=$(printf '%s' "$value" | sed -e 's/[\\&|]/\\&/g')
  if grep -q "^${key}=" "$file"; then
    # 用临时文件而不是 sed -i，兼容 GNU sed 与 BSD/macOS sed。
    sed "s|^${key}=.*|${key}=${escaped}|" "$file" > "${file}.tmp"
    mv "${file}.tmp" "$file"
  else
    printf '%s=%s\n' "$key" "$value" >> "$file"
  fi
}

# 运行时配置以环境变量为准，避免手工编辑被重复覆盖的困惑。
set_property "$SERVER_PROPERTIES" motd "$MOTD"

ENABLE_RCON_LC=$(printf '%s' "$ENABLE_RCON" | tr '[:upper:]' '[:lower:]')
case "$ENABLE_RCON_LC" in
  true|1|yes|on)
    if [ -z "$RCON_PASSWORD" ]; then
      echo "ERROR: ENABLE_RCON=true 时必须设置非空的 RCON_PASSWORD" >&2
      exit 1
    fi
    if ! [[ "$RCON_PORT" =~ ^[0-9]+$ ]] || (( RCON_PORT < 1 || RCON_PORT > 65535 )); then
      echo "ERROR: RCON_PORT 必须是 1-65535 的整数" >&2
      exit 1
    fi
    set_property "$SERVER_PROPERTIES" enable-rcon true
    set_property "$SERVER_PROPERTIES" rcon.port "$RCON_PORT"
    set_property "$SERVER_PROPERTIES" rcon.password "$RCON_PASSWORD"
    echo "[entrypoint] RCON 已启用（容器端口 ${RCON_PORT}）"
    ;;
  *)
    set_property "$SERVER_PROPERTIES" enable-rcon false
    ;;
esac

EULA_LC=$(printf '%s' "$EULA" | tr '[:upper:]' '[:lower:]')
case "$EULA_LC" in
  true|1|yes|on)
    set_property "$EULA_FILE" eula true
    ;;
esac
if [ ! -f "$EULA_FILE" ]; then
  printf 'eula=false\n' > "$EULA_FILE"
fi
if ! grep -qi '^eula=true$' "$EULA_FILE"; then
  echo "ERROR: 需要同意 Minecraft EULA 后才能启动。" >&2
  echo "       请在 server/.env 中设置 EULA=true，或在持久化卷 $DATA_DIR 中提供 eula=true。" >&2
  echo "       https://aka.ms/MinecraftEULA" >&2
  exit 1
fi

# JVM_OPTS 以空白分隔参数；写入 /data/user_jvm_args.txt 并交由 NeoForge 的 unix_args 启动。
if [ -z "${JVM_OPTS//[[:space:]]/}" ]; then
  echo "ERROR: JVM_OPTS 不能为空" >&2
  exit 1
fi
read -r -a jvm_args <<< "$JVM_OPTS"
printf '%s\n' "${jvm_args[@]}" > "$JVM_ARGS_FILE"

BUNDLED_ARGS="libraries/net/neoforged/neoforge/${NEOFORGE_VERSION}/unix_args.txt"
if [ ! -f "$MC_DIR/$BUNDLED_ARGS" ]; then
  echo "ERROR: 找不到 NeoForge 启动参数文件 $MC_DIR/$BUNDLED_ARGS" >&2
  exit 1
fi

echo "[entrypoint] Minecraft 1.21.1 / NeoForge ${NEOFORGE_VERSION} / Java 21"
echo "[entrypoint] JVM_OPTS=${JVM_OPTS}"

ENABLE_MCDR_LC=$(printf '%s' "$ENABLE_MCDR" | tr '[:upper:]' '[:lower:]')
case "$ENABLE_MCDR_LC" in
  true|1|yes|on)
    mkdir -p "$MCDR_DIR"/{plugins,config,logs}
    if [ ! -f "$MCDR_CONFIG" ]; then
      cp "$MCDR_TEMPLATE_DIR/config.yml" "$MCDR_CONFIG"
      echo "[entrypoint] 已根据模板创建 $MCDR_CONFIG（之后保留用户修改）"
    fi
    if [ ! -f "$MCDR_PERMISSION" ]; then
      cp "$MCDR_TEMPLATE_DIR/permission.yml" "$MCDR_PERMISSION"
    fi
    if ! command -v mcdreforged >/dev/null 2>&1; then
      echo "ERROR: ENABLE_MCDR=true 但镜像中找不到 mcdreforged；请使用包含 MCDR 的新镜像，或设置 ENABLE_MCDR=false" >&2
      exit 1
    fi
    echo "[entrypoint] 已启用 MCDR（持久化目录 ${MCDR_DIR}）"
    cd "$MCDR_DIR"
    exec mcdreforged start --config "$MCDR_CONFIG" --permission "$MCDR_PERMISSION"
    ;;
  false|0|no|off)
    echo "[entrypoint] ENABLE_MCDR=false，直接启动 NeoForge"
    ;;
  *)
    echo "ERROR: ENABLE_MCDR 必须是 true 或 false，当前值：${ENABLE_MCDR}" >&2
    exit 1
    ;;
esac

cd "$MC_DIR"
exec java @user_jvm_args.txt "@${BUNDLED_ARGS}" nogui
