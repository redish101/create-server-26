# 机械动力三人联机 · 选型文档

**目标环境**：Minecraft 1.21.1 · NeoForge 21.1.x · Create 6.0.10 · Java 21  
**主机**：ThinkPad L15 Gen 1 · AMD Ryzen 5 PRO 4650U · 7 GB RAM · Ubuntu 24.04  
**设计原则**：服务端激进优化、客户端辅助拉满、**4–5 GB JVM 堆**为硬上限，把 7 GB 总内存的余量留给系统和 JVM 元空间。


## 一、服务端选型

### 1.1 内存与 JVM 预算

7 GB 总内存下，JVM 堆不宜超过 4–5 GB。PaperMC 的实践建议是 `-Xmx` 与 `-Xms` 比物理内存低约 1–1.5 GB，给操作系统和 JVM 堆外内存留出空间。有 NeoForge 1.21.1 整合包在 8 GB 机器上明确建议 `3072–4096 MB` 的 Xmx，并注明“4 GB 足够，得益于 FerriteCore + ModernFix”。

**推荐 `user_jvm_args.txt`**：

```
-Xms4G
-Xmx4G
-XX:+UseG1GC
-XX:+DisableExplicitGC
-XX:MaxTenuringThreshold=1
```

`-Xms` 与 `-Xmx` 设为相同值，避免堆动态扩展带来的启动卡顿。`-XX:+DisableExplicitGC` 阻止模组调用 `System.gc()` 触发全堆回收，在 Create 这类重型模组环境中收益明显。

若实际运行后 `spark` 或系统 `htop` 显示仍有内存余量，可尝试升至 `-Xmx5G`；若出现 OOM 或系统频繁换页，则回落到 `-Xmx3.5G`，**不要超过 5G**。


### 1.2 第一梯队：通用性能底座（必装）

这组模组构成服务端的性能底座，几乎不触碰 Create 逻辑，兼容风险最低。

| 模组 | 推荐版本 | 核心作用 | 关键配置 / 注意 |
|---|---|---|---|
| **Lithium** | `0.15.4`（`mc1.21.1-0.15.4`） | 优化实体 AI、方块刻、流体、漏斗等原版逻辑 | 0.15.4 已包含对 NeoForge 的 bug 修复；若遇到异常，可用 `lithium-mixin-config.md` 逐项关闭 |
| **FerriteCore** | `7.0.3-neoforge` | 压缩物品/方块状态内存占用 | 无需配置，装上即生效；是 4 GB 堆能跑起来的关键之一 |
| **ModernFix** | `5.27.4+mc1.21.1` 或更新 | 启动加速、动态资源、配方原料去重 | 1.21.1 默认已启用配方原料去重。若遇到注册事件相关异常，可参考社区案例关闭 `mixin.perf.registry_event_progress`；不要盲目开启所有开关 |
| **ScalableLux** | `0.1.0.1+neoforge`（或 `0.2.0+neoforge`） | 以 Starlight 思路重写光照引擎，消除光照瓶颈 | 服务端/客户端通用；0.1.0.1 修复了末地区块错误剔除等问题 |
| **Clumps** | 1.21.1 NeoForge 版本 | 合并经验球，减少实体数量 | 无特殊配置 |
| **spark** | 1.21.1 NeoForge 版本 | 性能采样与诊断 | 出现卡顿时第一手排查工具；轻量，常驻即可 |

> **AllTheLeaks** 若 1.21.1 NeoForge 版本可用，建议一并加入。它修复长期运行中的内存泄漏，对“开一整天服务器”的场景很有价值。若暂时找不到确切的 NeoForge 1.21.1 构建，跳过即可，不影响整体方案。


### 1.3 第二梯队：Create 6.0.10 专用优化（核心收益）

这是激进优化的主战场。以下模组分别拦截 Create 服务端 tick 路径的不同环节，**建议分两批加入**，每批之间用 `/spark` 或模组自带诊断命令观察，再决定是否继续叠加。

#### 第一批：基础收益，优先安装

| 模组 | 推荐版本 | 优化目标 | 关键信息 |
|---|---|---|---|
| **Create: Kinetic Boost** | `1.0.0`（或更新） | 动力学网络同 tick 内 **O(n²) 重复重算** | 成员数 ≥16 时触发合并，小基地行为不变；`/kineticboost stats` 可看合并了多少次重算 |
| **Create: Advanced Optimization** | `1.7`（或 `1.6`） | 大型工厂 TPS、物流、机械手、列车、装置 | **强制锁定 Create 6.0.10**；`/cao status`、`/cao stats`、`/cao diagnose` 提供细粒度诊断。合成基准中，重复型负载 tick 中位数从 2.305 ms 降至 1.058 ms |
| **StellarCreateOptimization** | `1.1.1fix`（或 `1.1.0`） | 溜槽、封装风扇、流体交互等组件的服务端开销 | 面向 Create 6.0.x；与 Sodium/Iris 有客户端渲染集成，但**服务端侧无需客户端装**即可生效 |

#### 第二批：按诊断结果追加

| 模组 | 推荐版本 | 优化目标 | 追加条件 / 风险 |
|---|---|---|---|
| **Create Factory Graph** | 覆盖 Create `[6.0.5, 6.0.11)` 的 jar | 用图结构缓存动力学网络，让休眠的轴/齿轮/传送带段**脱离 ticker** | 对“大量装饰性动力学方块”的场景收益明显；`/factorygraph status` 可验证。若第一批后 tick 时间仍偏高，再追加 |
| **Arcadia Patch Create** | `1.4.5`（或更新） | 空传送带提前返回、流体/溜槽等热点 | 纯服务端，要求 Create 6.0.9+；设计上带有字节码指纹校验和回退机制，**保守性较好** |
| **Create: LazyTick** | `1.21.1-2.6.25-6.0.10` | 空闲机器的无效轮询 | 面向“大量机器在等待输入/输出”的场景；目标 Create 6.0.10。若工厂规模不大，可不装 |
| **Create: Threaded Trains** | `1.21.1-1.0.0` | 列车网络计算放到独立线程 | **仅在铁路网规模较大时考虑**。存在与 MovableTracks 等模组的兼容性报告，以及与 Power Loader 的死锁案例；装前备份，观察是否出现冻结 |

**Create 服务端配置补充**：Create 自身的 `create-server.toml`（位于世界存档的 `serverconfig/` 下）中，`maxBlocksMoved` 默认 2048，`maxAssemblyLength` 默认 128。三人游玩通常不需要改动，但若出现装置组装卡顿，可适度下调 `maxBlocksMoved` 以限制单次装置规模。


### 1.4 服务端模组清单汇总

```
mods/
├── lithium-neoforge-0.15.4+mc1.21.1.jar
├── ferritecore-7.0.3-neoforge.jar
├── modernfix-neoforge-5.27.4+mc1.21.1.jar
├── scalablelux-0.1.0.1+neoforge.jar
├── clumps-<1.21.1-neoforge>.jar
├── spark-<1.21.1-neoforge>.jar
├── kineticboost-1.0.0.jar
├── createadvancedoptimization-1.7.jar
├── stellarcreateoptimization-neoforge-1.21.1-1.1.1fix.jar
├── create_factory_graph-<version>.jar          （第二批）
├── arcadia-patch-create-1.4.5.jar              （第二批）
├── createlazytick-1.21.1-2.6.25-6.0.10.jar    （第二批，可选）
└── create-threaded-trains-1.21.1-1.0.0.jar    （仅在大型铁路网时追加）
```

**不放入服务端**：Sodium、Iris、小地图、JEI、Jade、投影等均为纯客户端模组，不装入服务端 `mods/`。


## 二、客户端选型

客户端模组**不增加服务端 TPS 负担**，目标是让小地图、配方查询、投影对齐、背包整理和渲染帧数全部到位。

### 2.1 小地图与世界地图

| 模组 | 推荐版本 | 说明 |
|---|---|---|
| **Xaero's Minimap** | `neoforge-1.21.1-25.3.5`（或更新） | 最成熟的小地图；路径点、实体雷达、洞穴模式。NeoForge 1.21.1 原生可用 |
| **Xaero's World Map** | 配套 1.21.1 NeoForge 版本 | 与 Minimap 联动，提供全屏世界地图；不是必需，但三人分工建厂时非常实用 |

### 2.2 信息显示与配方

| 模组 | 推荐版本 | 说明 |
|---|---|---|
| **Jade** | `[NeoForge 1.21.1] 15.11.0` 或更新 | 准星指向方块/实体显示详细信息，Create 机器状态、应力、背包内容一目了然；Create 排查离不开 |
| **JEI** | 1.21.1 NeoForge 版本 | Create 配方体系庞大，JEI 是默认必备 |

### 2.3 投影（Litematica 系）

NeoForge 1.21.1 上使用 **Forgematica**（Ray fork 或 CagayakeGirls 维护的版本均可）。

| 项目 | 说明 |
|---|---|
| **Forgematica** | `forgematica-0.4.2+mc1.21.1.jar`（或更新）。渲染 `.litematic` 半透明幽灵方块，支持区域复制/移动/填充/删除、蓝图校验与基于 tick 的任务调度 |
| **MaFgLib** | Forgematica 的**硬依赖**，版本需满足 `mafglib [0.2.6,)`，一并放入 `mods/` |

投影文件 `.litematic` 本身不区分加载器，三位玩家使用同一份文件即可。

### 2.4 客户端性能与渲染

| 模组 | 作用 | 注意 |
|---|---|---|
| **Sodium** | 渲染优化，帧数提升最直接 | 1.21.1 NeoForge 可用 |
| **Iris** | 光影支持 | 不打算用光影可不装；StellarCreateOptimization 与 Sodium/Iris 有渲染集成，装了也不冲突 |
| **ImmediatelyFast** | 即时模式渲染优化 | 可在配置中开启 `experimental_screen_batching` |
| **EntityCulling** | 剔除视野外实体渲染 | 存在边缘情况崩溃报告；若客户端频繁崩溃，优先排查它 |

### 2.5 客户端模组清单汇总

```
mods/
├── xaerominimap-neoforge-1.21.1-25.3.5.jar
├── xaeroworldmap-neoforge-1.21.1-<version>.jar        （可选）
├── Jade-1.21.1-NeoForge-15.11.0.jar
├── jei-1.21.1-neoforge-<version>.jar
├── forgematica-0.4.2+mc1.21.1.jar
├── mafglib-<version>.jar                              （Forgematica 依赖）
├── sodium-neoforge-1.21.1-<version>.jar
├── iris-neoforge-1.21.1-<version>.jar                 （可选，用光影时装）
├── immediatelyfast-neoforge-1.21.1-<version>.jar
└── entityculling-neoforge-1.21.1-<version>.jar
```

若三位玩家都想要背包整理，可额外加 **Inventory Tweaks（Revived/ReFoxed）**；想要手持光源照明可加 **LambDynamicLights**。这些不影响服务端。


## 三、部署顺序与验证

### 3.1 服务端启动前

1. 确认 Java 21：`java -version` 输出应为 21.x。
2. 在 `user_jvm_args.txt` 写入 `-Xms4G -Xmx4G` 及上述 GC 参数。
3. 先只放入**第一梯队 + Create 本体 + Kinetic Boost + Advanced Optimization + StellarCreateOptimization**。
4. 首次启动后，用 `/spark health` 或 `/spark profiler start` 跑一段空闲/轻度建造，记录基线 tick 时间。
5. 在游戏中建造一小片 Create 产线（传送带、溜槽、机械手、简单应力网络），再次采样，确认 tick 时间在可接受范围（MSPT < 25–30 可感知为“基本不卡”）。

### 3.2 第二批模组的加入

在第一批稳定运行、且 `spark` 显示 Create 相关 tick 仍占比较高时，**逐个**加入 Factory Graph → Arcadia Patch Create →（可选）LazyTick。每加一个，重启后做同样场景的采样，对比 tick 时间变化。**不要一次全加**，否则出问题无法定位是哪个模组。

### 3.3 客户端的验证

三位玩家进入后检查：
- 小地图正常渲染，路径点可设置；
- Jade 在指向 Create 方块时显示应力、速度等信息；
- 放置一个 `.litematic` 文件，Forgematica 能正常加载并渲染幽灵方块；
- Sodium 生效（F3 中渲染器信息应显示 Sodium 相关字样）。

### 3.4 已知需要留意的事项

- **Create: Advanced Optimization 锁 6.0.10**：如果日后升级 Create 到 6.0.11 或更高，该模组会拒绝生效或需要同步升级，升级前先看模组页面兼容性说明。
- **Threaded Trains 的线程安全风险**：它不是“装上就必赚”的模组。只有在铁路网明显成为瓶颈时再考虑，且装前备份世界，观察是否有死锁或冻结。
- **ModernFix 与大型世界生成模组**：你的场景不涉及复杂世界生成模组，但若日后加入 Wythers 之类的地形模组，ModernFix 的个别 mixin 可能引发帧率问题，可参考社区配置按需关闭。


**总结**：服务端以 **Lithium + FerriteCore + ModernFix + ScalableLux** 为底座，以 **Kinetic Boost + Advanced Optimization + StellarCreateOptimization** 为 Create 第一波收益，第二批按诊断追加。客户端把 **Xaero's Minimap、Jade、JEI、Forgematica + MaFgLib、Sodium** 配齐，三位玩家即可在 4 GB 堆的约束下获得一个“操作顺手、服务端尽量不卡”的机械动力三人联机体验。

