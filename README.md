# Create Server 26

Minecraft **1.21.1** / **NeoForge 21.1.x** / **Create 6.0.10** 的整合服务端与客户端模组包。仓库包含内置 MCDReforged（MCDR）服务端管理的 Docker 镜像、Docker Compose 参考配置、声明式模组清单，以及发布服务端镜像和客户端压缩包的 GitHub Actions 工作流。

版本目标锁定为 **Minecraft 1.21.1 + NeoForge 21.1.269 + Create 6.0.10 + Java 21**；模组使用的精确版本、下载地址和 SHA-512 哈希均固定在清单中，构建时从官方来源下载，不向仓库提交任何 JAR。

## 目录结构

```text
server/
  Dockerfile                  # 多阶段镜像：下载校验模组 → 安装 NeoForge → 精简 JRE + MCDR 运行
  compose.yaml                # 可直接使用的服务端 Compose 配置
  .env.example                # Compose 环境变量参考
  mods.lock.json              # 服务端模组锁定清单（15 个，含 1 个纯服务端模组）
  config/user_jvm_args.txt    # 参考 JVM 参数
  config/server.properties.reference  # 参考 server.properties 模板
  config/mcdr/config.yml      # MCDR 默认配置模板（首次启动复制到 /data/mcdr）
  config/mcdr/permission.yml  # MCDR 权限配置模板
  scripts/build_mods.py       # 下载并校验预构建模组 JAR
  scripts/entrypoint.sh       # 容器入口：EULA、属性、JVM 参数、RCON，然后启动 MCDR
  scripts/start-neoforge.sh   # MCDR 调用的 NeoForge/Java 启动脚本
client/
  mods.json                   # 客户端模组清单（27 个，4 个可选）
scripts/
  release_version.py          # 计算 YYYYMMDD / YYYYMMDD.N 版本
  build_client_pack.py        # 校验并生成客户端单个 zip
  validate_manifests.py       # 校验两份清单及跨清单一致性
tests/                        # Python 标准库单元测试
.github/workflows/release.yml # 服务端 ghcr + 客户端 Release 的发布流水线
reference.md                  # 原始参考文档
```

## 服务端

### 快速启动（使用已发布镜像）

CI 会把镜像发布到 `ghcr.io/<owner>/<repo>`，同时提供 `:<version>`（例如 `:20261231`、`:20261231.1`）和 `:latest` 标签。首次使用先准备环境变量：

```bash
cd server
cp .env.example .env
# 编辑 .env：至少把 EULA 改为 true，并把 IMAGE 改为实际镜像地址
# 例如 IMAGE=ghcr.io/your-github-username/create-server-26:latest
docker compose pull
docker compose up -d
docker compose logs -f create-server
```

若镜像或 GHCR 包为私有，先执行 `docker login ghcr.io`。首次启动需要生成世界和配置，镜像健康检查的启动宽限期为 180 秒；`docker compose ps` 显示 `healthy` 后可连接 `<宿主机地址>:25565`。

也可以从源码本地构建并启动：

```bash
cd server
docker compose build          # 可选：--build-arg 或 .env 中的 APT_MIRROR 仅用于本地加速 Ubuntu 软件包下载
docker compose up -d
```

镜像构建阶段只做三件事：按 `server/mods.lock.json` 从官方来源下载并校验全部 15 个预构建服务端模组 JAR、下载官方 NeoForge 21.1.269 安装器并校验 SHA-256、安装 NeoForge；不编译任何模组源码，也不反编译 Minecraft。运行阶段保留 JRE、Python 3、NeoForge、模组和 MCDReforged 2.16.3，以 UID/GID `1000:1000` 运行。

### 环境变量（`server/.env`）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `IMAGE` | `ghcr.io/your-github-username/create-server-26:latest` | Compose 使用的镜像地址，占位用户名需替换为实际 GitHub 所有者 |
| `MINECRAFT_PORT` | `25565` | 宿主机端口，映射到容器内 `25565/tcp`；容器内始终监听 25565 |
| `EULA` | `false` | 设为 `true` 才表示同意 [Minecraft EULA](https://aka.ms/MinecraftEULA)；入口会写入 `/data/eula.txt`，未同意则拒绝启动 |
| `JVM_OPTS` | `-Xms4G -Xmx4G -XX:+UseG1GC -XX:+DisableExplicitGC -XX:MaxTenuringThreshold=1` | 以空白分隔的 JVM 参数，每次启动写入 `/data/user_jvm_args.txt` |
| `ENABLE_MCDR` | `true` | 默认通过 MCDReforged 启动并管理服务端；设为 `false` 时回退为直接启动 Java（需新版镜像） |
| `MOTD` | `Create Server 26 \| NeoForge 1.21.1` | 每次启动覆盖 `server.properties` 的 `motd` |
| `ENABLE_RCON` | `false` | RCON 默认关闭；设为 `true` 时必须同时设置非空 `RCON_PASSWORD`，否则拒绝启动 |
| `RCON_PORT` | `25575` | 容器内 RCON 端口（1–65535） |
| `RCON_PASSWORD` | 空 | 启用 RCON 时必须为非空密码；会明文写入 `server.properties` |
| `APT_MIRROR` | 空 | 仅本地构建镜像时可选覆盖 Ubuntu apt 源；CI 留空使用官方源 |

### 端口、RCON 与持久化

- Minecraft 端口默认为宿主机 `25565/tcp` → 容器 `25565/tcp`。
- RCON 默认关闭，Compose 中也默认不映射 25575。启用时在 `.env` 设置 `ENABLE_RCON=true`、非空 `RCON_PASSWORD`，并取消 `server/compose.yaml` 中 `127.0.0.1:${RCON_PORT:-25575}:25575/tcp` 的注释；映射只监听宿主机回环地址，不建议直接暴露到公网。
- 所有可变数据放在 `/data`（Compose 使用命名卷 `minecraft-data`）：世界、`config/`、`logs/`、`crash-reports/`、`defaultconfigs/`、`local/`、`debug/`、`mcdr/`，以及 `server.properties`、`eula.txt`、`user_jvm_args.txt`、`ops.json`、`whitelist.json`、封禁列表和 `usercache.json`。镜像内 `/opt/minecraft` 下这些路径以符号链接指向 `/data`。
- 如改用宿主机目录挂载（例如 `./data:/data`），先创建目录并授予 UID/GID 1000 写权限：`mkdir -p data && sudo chown -R 1000:1000 data`。
- 备份/迁移前先 `docker compose down`，备份整个数据卷（默认项目名由目录名决定，通常为 `server_minecraft-data`，可用 `docker volume ls` 确认）：

  ```bash
  docker run --rm -v server_minecraft-data:/data -v "$PWD":/backup alpine \
    tar czf /backup/minecraft-data.tar.gz -C /data .
  ```

### MCDR 控制台与插件

镜像默认由 [MCDReforged](https://docs.mcdreforged.com/zh-cn/latest/) 2.16.3 包装并启动 NeoForge，`server/compose.yaml` 已开启 `stdin_open: true`：

```bash
docker compose attach create-server
```

- 直接输入 `list`、`op <玩家名>`、`stop` 等命令会转发给 Minecraft 服务端；以 `!!` 开头的命令由 MCDR 处理，例如 `!!MCDR status`、`!!MCDR plugin list`。
- 退出附件会话先按 **Ctrl+P**，再按 **Ctrl+Q**；不要在附件里按 Ctrl+C（会中断服务器）。`docker compose exec create-server bash` 只进入容器 shell，不是服务端控制台。
- 为适配 Docker 日志与附件，默认配置使用 `advanced_console: false`，并在 `enable_mcdr` 开启时以 `forge_handler` 解析 NeoForge 输出；不要同时把 `advanced_console` 改为 `true` 而未给容器分配 TTY。
- MCDR 持久化目录为 `/data/mcdr`：`config.yml`、`permission.yml`、`plugins/`、`config/`（插件配置）与 `logs/`。`config.yml`/`permission.yml` 只在首次启动时从镜像模板复制，之后不会覆盖用户修改；升级默认配置可参考 `server/config/mcdr/config.yml`。
- 插件放到 `/data/mcdr/plugins`（`docker cp` 或挂载），或在容器内执行 `docker compose exec create-server mcdreforged pim download <插件 ID> -o /data/mcdr/plugins`；需要 Python 依赖的插件可执行 `docker compose exec create-server mcdreforged pim pipi /data/mcdr/plugins/<插件文件>`。
- 若某个插件或排障场景需要绕过 MCDR，在 `.env` 设置 `ENABLE_MCDR=false` 后重新创建容器，即回到入口直接启动 Java 的模式。
- 小型主机的离线模式一键配置见 `server/compose.offline.yaml`；它使用 GHCR `latest` 镜像、把数据绑定到同目录 `./data` 并关闭正版验证。只有推送代码触发 CI 发布新镜像后，`latest` 才会包含 MCDR；如需固定版本，把其中的 `latest` 换成具体日期标签。

### 内存、JVM 与配置参考

- 参考宿主机为 7 GB 内存，默认 `-Xms4G -Xmx4G`，JVM 堆硬上限建议不超过 4–5 GB，为操作系统、容器和 JVM 元空间留出空间；不要设置超过 5G 的 `-Xmx`。
- 参考 JVM 参数见 `server/config/user_jvm_args.txt`，与入口默认值一致；实际运行使用 `.env` 的 `JVM_OPTS`（入口会写入数据卷中的 `user_jvm_args.txt`）。
- 参考 `server/config/server.properties.reference` 给出了面向小规模协作的初始配置（3 人上限、视距 8、模拟距离 6、开启正版验证、允许飞行等）。首次启动时复制为 `/data/server.properties`，之后保留数据卷中的手工修改；容器只会在每次启动时强制覆盖 `motd`、`enable-rcon`，以及启用 RCON 时的端口和密码。
- 按参考文档，默认**不修改** Create 的 `serverconfig` 默认值（`maxBlocksMoved=2048`、`maxAssemblyLength=128`）；这些配置由服务端首次启动生成，只有明确诊断出瓶颈并备份世界后才考虑调整。

### 服务端模组清单（15 个）

精确文件名、URL、SHA-512 和选择理由见 `server/mods.lock.json`。

| 模组 | 版本 | 作用 / 备注 |
| --- | --- | --- |
| Create | 6.0.10+mc1.21.1 | 核心玩法；锁定 6.0.10 |
| Lithium | mc1.21.1-0.15.4-neoforge | 通用性能优化 |
| FerriteCore | 7.0.3-neoforge | 内存占用优化，配合 4G 堆 |
| ModernFix | 5.29.2+mc1.21.1 | 通用性能与修复（满足 5.27.4+） |
| ScalableLux | 0.1.0.1+neoforge.1cb1e91 | 光照引擎优化（满足 0.1.0.1+） |
| Clumps | 19.0.0.1 | 合并经验球 |
| spark | 1.10.124-neoforge | 性能采样，`/spark` 诊断 |
| AllTheLeaks | 1.1.16+1.21.1-neoforge | 长期运行内存泄漏修复 |
| Create: Kinetic Boost | 1.0.1 | 动力学网络优化（满足 1.0.0+） |
| Create: Advanced Optimization (CAO) | 1.7 | 锁定 Create 6.0.10；不要单独升级 Create |
| StellarCreateOptimization | 1.1.5 | Create 6.0.x 优化（满足 1.1.1fix/1.1.0） |
| Arcadia Patch Create | 1.4.5 | Create 兼容补丁与优化 |
| Create: LazyTick | 1.21.1-2.6.25-6.0.10 | 空闲机器轮询优化 |
| Create: Threaded Trains | 1.21.1-1.0.0 | 默认启用；存在兼容/死锁风险，见“已知风险” |
| SkinRestorer | 2.11.1+1.21-neoforge | **纯服务端**皮肤管理；离线模式自动拉取正版皮肤，离线玩家可用 `/skin` 设置皮肤；客户端无需安装 |

### 皮肤显示（SkinRestorer）

- 服务端镜像额外内置纯服务端模组 **SkinRestorer 2.11.1+1.21-neoforge**；它不会改变 `online-mode` 或其他登录验证设置。正版验证关闭时，正版玩家进入离线模式服务器后，服务端仍会按名字自动拉取其 Mojang 皮肤。
- **客户端不需要安装 SkinRestorer**，它也不在客户端压缩包中：该模组不注册必需的网络通道，客户端保持原来的 27 个模组即可正常连接。
- 首次启动后会生成 `/data/config/skinrestorer/config.json`，并随 `/data` 持久化；已有配置不会被镜像覆盖。
- 离线玩家想使用自己的皮肤，可在游戏内用 `/skin set ely.by <玩家名>` 或 `/skin set web classic <图片直链>`（`<...>` 为占位符，实际参数可按 Tab 补全；使用图片直链时服务端需能访问该地址）。命令与权限细节以游戏内 `/skin` 补全和 [SkinRestorer 文档](https://modrinth.com/mod/skinrestorer) 为准。

## 客户端

CI 在 GitHub Release（tag `v<version>`）中发布**单个 zip 资源**：`create-server-26-client-<version>.zip`。zip 内部以 `mods/` 为根目录，另附 `README.txt` 说明；不包含启动器、游戏本体、服务器 world/config 或任何游戏配置。

### 安装

1. 使用 Java 21 启动 Minecraft 1.21.1 的 NeoForge 实例（目标 NeoForge 21.1.269，应该兼容 21.1.x）。
2. 从 Releases 下载对应日期的 `create-server-26-client-<version>.zip`，**直接解压到游戏目录 / 实例根目录**（也就是本来就有 `mods/` 的那一层），不要解压到 `mods/` 里面。
3. 启动游戏并连接服务器。

压缩包内包含清单中的全部 27 个模组；`optional: true` 仅用于声明这 4 个模组可按需停用，并不意味着未打包：Iris、Xaero's World Map、Inventory Tweaks: ReFoxed、LambDynamicLights。若要停用某个可选模组，只需从 `mods/` 删除对应 JAR。

### 客户端模组清单

完整字段（名称、版本、来源、文件名、SHA-512、大小、是否可选、是否服务端同版本必需、备注）见 `client/mods.json`。

**与服务器一致的必需模组（14 个）**：Create 6.0.10、Lithium 0.15.4、FerriteCore 7.0.3、ModernFix 5.29.2、ScalableLux 0.1.0.1、Clumps 19.0.0.1、spark 1.10.124、AllTheLeaks 1.1.16、Kinetic Boost 1.0.1、CAO 1.7、Stellar 1.1.5、Arcadia Patch Create 1.4.5、LazyTick 2.6.25-6.0.10、Threaded Trains 1.0.0。这 14 个共用模组在客户端包中保持与服务端完全相同的版本、文件名和哈希，以保证两端功能与网络兼容；因此其中主要是服务端优化的模组也随客户端包提供。服务端另有一个纯服务端模组 SkinRestorer（见“皮肤显示”），客户端包不包含它，也不需要安装。

**客户端专属（13 个）**：

| 模组 | 版本 | 说明 |
| --- | --- | --- |
| Xaero's Minimap | neoforge-1.21.1-26.6.0 | 小地图（满足 25.3.5+） |
| Xaero's World Map | neoforge-1.21.1-1.47.0 | **可选**，全屏世界地图，依赖已满足 |
| Jade | 15.11.0+neoforge | 准星方块/实体信息（Modrinth 标记为 beta） |
| JEI | 19.76.1.484 | 配方查询 |
| MezzConfig | 0.7.6 | JEI 的硬依赖，已随包提供 |
| Forgematica | 0.4.2+mc1.21.1 | 投影（Litematica 系） |
| MaFgLib | 0.4.3+mc1.21.1 | Forgematica 的硬依赖（满足 `[0.4,)`） |
| Sodium | mc1.21.1-0.8.15-neoforge | 渲染优化 |
| Iris Shaders | 1.8.14-beta.1+1.21.1-neoforge | **可选**光影；Sodium 0.8.15 禁止 Iris <1.8.13，因此选用 1.8.14-beta.1 |
| ImmediatelyFast | 1.6.16+1.21.1-neoforge | 渲染优化；可开启 `experimental_screen_batching` |
| EntityCulling | 1.12.3 | 实体剔除；出现偶发崩溃时优先排查本模组 |
| Inventory Tweaks: ReFoxed | 1.21.1-1.4.0 | **可选**背包整理 |
| LambDynamicLights | 4.8.12+1.21.1 | **可选**动态光源；官方通用 JAR 内嵌 NeoForge 运行时，无需 Fabric API |

### 依赖与兼容说明

- 所有模组均针对 Minecraft 1.21.1 / NeoForge 21.1.x；JEI 所需的 MezzConfig 0.7.6 已加入清单。
- Xaero's Minimap 和 Xaero's World Map 自带内嵌的 XaeroLib，不需要单独安装。
- Sodium 0.8.15 与 Iris 1.8.14-beta.1 配对；不要降级到 Iris 1.8.12，否则会被 Sodium 判定为不兼容。
- 发布包内每个 JAR 都由 `scripts/build_client_pack.py` 按 `client/mods.json` 的 SHA-512 与大小逐一校验，并生成可复现的单 zip。

## 已知风险与使用提示

- **Threaded Trains**：参考文档指出仅大型铁路网需要，存在兼容性/死锁报告。当前按确认默认保留在服务端与客户端中；若出现服务器冻结，先备份世界，再考虑从两端同时移除 `threaded-trains` 并重启。
- **EntityCulling**：客户端若偶发崩溃，优先排查并从客户端 `mods/` 移除它。
- **Iris**：使用 beta 版本是为了匹配锁定的 Sodium 0.8.15；升级或降级前检查二者兼容声明。
- **Stellar / Arcadia**：虽然以服务端优化为主，但仍随客户端包提供，以保证两端版本与功能兼容；清单已固定为相同版本。
- **Factory Graph 未包含**：参考文档将它列为“按诊断追加”的第二批模组；上游仅提供源码、没有预构建 JAR，源码构建会触发 Minecraft 反编译，构建慢且对内存和外部仓库依赖较高。本仓库明确不采用它，服务端与客户端均不包含；如以后需要，应等待上游发布预构建 JAR 后再以锁定哈希的方式加入。
- **配置**：本仓库提供的是模组列表与服务端运维参考，不提供游戏内模组配置；Create 默认 `serverconfig` 保持不变。

## CI 与版本规则

工作流 `.github/workflows/release.yml` 在 **push 到 `main`** 或手动 `workflow_dispatch` 时运行，并用 concurrency 串行执行，避免同日版本竞争：

1. `prepare`：校验清单、运行单测，按 **Asia/Shanghai** 时区日期计算版本。当天首个版本为 `YYYYMMDD`，后续为 `YYYYMMDD.1`、`YYYYMMDD.2` …（从已有 tag 中取当天最大后缀加一）；同时计算小写 GHCR 镜像名 `ghcr.io/<owner>/<repo>`。
2. `server-image`：构建 `server/Dockerfile` 并推送到 GHCR，标签为 `:<version>` 和 `:latest`，附带 OCI source/version/revision 标签。
3. `client-release`：在服务端镜像成功后下载并校验全部客户端模组，生成单个 zip，并以 tag `v<version>` 创建 GitHub Release，唯一 asset 为 `create-server-26-client-<version>.zip`。

工作流需要 `contents: write` 与 `packages: write` 权限（使用内置 `GITHUB_TOKEN`）。如果组织策略限制默认 token 或 GHCR 包可见性，请在 GitHub 仓库/组织设置中放行，并按需将 GHCR 包设为公开或让部署机登录。

## 本地验证

仓库脚本只依赖 Python 3 标准库（3.11+）：

```bash
python3 scripts/validate_manifests.py
python3 -m unittest discover -s tests -v
bash -n server/scripts/entrypoint.sh
bash -n server/scripts/start-neoforge.sh
docker compose -f server/compose.yaml --env-file server/.env.example config
docker compose -f server/compose.offline.yaml config
# 生成本地客户端包（下载到 build/client-mods，输出到 dist/）
python3 scripts/build_client_pack.py --version 20261231
```
