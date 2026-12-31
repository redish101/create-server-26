# 多阶段构建：builder 下载/校验预构建模组并安装 NeoForge，runtime 仅保留 JRE 与已安装的 NeoForge。
# 构建过程只下载官方预构建 JAR，不编译模组源码，也不反编译 Minecraft。
FROM ubuntu:24.04 AS builder

ARG APT_MIRROR=
ARG NEOFORGE_VERSION=21.1.269
ARG NEOFORGE_INSTALLER_SHA256=055acc0e97ab089923f47359a3d1395e11a5e571fe152ace0af1f27745d3696c
ENV DEBIAN_FRONTEND=noninteractive

RUN set -eux; \
    if [ -n "${APT_MIRROR}" ]; then \
      sed -i -E "s#https?://(archive|security)\.ubuntu\.com/ubuntu/?#${APT_MIRROR}#g; s#https?://ports\.ubuntu\.com/ubuntu-ports/?#${APT_MIRROR}#g" /etc/apt/sources.list.d/ubuntu.sources; \
    fi; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl openjdk-21-jre-headless python3; \
    rm -rf /var/lib/apt/lists/*

WORKDIR /tmp/build
COPY scripts/build_mods.py /tmp/build/build_mods.py
COPY mods.lock.json /tmp/build/mods.lock.json

RUN set -eux; \
    mkdir -p /opt/minecraft/mods; \
    python3 /tmp/build/build_mods.py \
      --lockfile /tmp/build/mods.lock.json \
      --output /opt/minecraft/mods

RUN set -eux; \
    curl -fsSL --retry 5 --retry-delay 3 \
      -o /tmp/neoforge-installer.jar \
      "https://maven.neoforged.net/releases/net/neoforged/neoforge/${NEOFORGE_VERSION}/neoforge-${NEOFORGE_VERSION}-installer.jar"; \
    echo "${NEOFORGE_INSTALLER_SHA256}  /tmp/neoforge-installer.jar" | sha256sum -c -; \
    cd /opt/minecraft; \
    java -jar /tmp/neoforge-installer.jar --installServer; \
    rm -f /tmp/neoforge-installer.jar /opt/minecraft/installer.log; \
    test -f "/opt/minecraft/libraries/net/neoforged/neoforge/${NEOFORGE_VERSION}/unix_args.txt"

FROM ubuntu:24.04 AS runtime

ARG APT_MIRROR=
ARG NEOFORGE_VERSION=21.1.269
ENV DEBIAN_FRONTEND=noninteractive

RUN set -eux; \
    if [ -n "${APT_MIRROR}" ]; then \
      sed -i -E "s#https?://(archive|security)\.ubuntu\.com/ubuntu/?#${APT_MIRROR}#g; s#https?://ports\.ubuntu\.com/ubuntu-ports/?#${APT_MIRROR}#g" /etc/apt/sources.list.d/ubuntu.sources; \
    fi; \
    apt-get update; \
    apt-get install -y --no-install-recommends bash openjdk-21-jre-headless; \
    rm -rf /var/lib/apt/lists/*

LABEL org.opencontainers.image.title="Create Server 26" \
      org.opencontainers.image.description="Minecraft 1.21.1 / NeoForge 21.1.269 / Create 6.0.10 server"

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    HOME=/data \
    NEOFORGE_VERSION=${NEOFORGE_VERSION} \
    JVM_OPTS="-Xms4G -Xmx4G -XX:+UseG1GC -XX:+DisableExplicitGC -XX:MaxTenuringThreshold=1" \
    EULA=false \
    MOTD="Create Server 26 | NeoForge 1.21.1" \
    ENABLE_RCON=false \
    RCON_PORT=25575 \
    RCON_PASSWORD=

WORKDIR /opt/minecraft
COPY --from=builder --chown=1000:1000 /opt/minecraft /opt/minecraft
COPY --chown=1000:1000 config/server.properties.reference /opt/minecraft/reference/server.properties.reference
COPY --chown=1000:1000 config/user_jvm_args.txt /opt/minecraft/reference/user_jvm_args.txt
COPY scripts/entrypoint.sh /usr/local/bin/entrypoint.sh

RUN set -eux; \
    chmod 0755 /usr/local/bin/entrypoint.sh; \
    mkdir -p /data/world /data/config /data/logs /data/crash-reports /data/defaultconfigs /data/local /data/debug; \
    cd /opt/minecraft; \
    for name in world config logs crash-reports defaultconfigs local debug; do \
      rm -rf "$name"; ln -s "/data/$name" "$name"; \
    done; \
    for name in server.properties eula.txt user_jvm_args.txt ops.json whitelist.json banned-ips.json banned-players.json usercache.json; do \
      ln -sfn "/data/$name" "$name"; \
    done; \
    chown -R 1000:1000 /data /opt/minecraft

USER 1000:1000
VOLUME ["/data"]
EXPOSE 25565 25575
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=5 \
  CMD bash -c 'exec 3<>/dev/tcp/127.0.0.1/25565'

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
