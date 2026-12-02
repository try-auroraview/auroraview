# RFC 0020: Multi-Repository Decomposition, Desktop/DCC Decoupling, and Naming Standardization

- Number: `0020`
- Title: `Multi-Repository Decomposition, Desktop/DCC Decoupling, and Naming Standardization`
- Target canonical location (once approved): `try-auroraview/auroraview/docs/rfcs/0020-multi-repo-split-and-naming-standardization.md`
- Status: `Accepted (2026-12-02)`
- Date: `2026-12-02`
- Baselines:
  - `try-auroraview/auroraview` `origin/main` @ `62310b16` (`auroraview-v0.5.15`)
  - `try-auroraview/auroraview-blender` `origin/main` @ `9f50bc6`
- Related:
  - RFC 0007 (`docs/rfcs/0007-webview-browser-unified-architecture.md`)
  - RFC 0019 (`docs/rfcs/0019-pluggable-backend-and-host-adapter-contract.md`)
  - `docs/design/adapter-contract.md`
  - `docs/design/ecosystem-migration.md`
  - Core PR #516 (`chore/extract-web-sdk`)

---

## §1. 背景与现状量化诊断

### 1.1 单仓体量与资产分布（基于 `origin/main @ 62310b16`）

当前 `try-auroraview/auroraview` 主仓实际承载了内核、多套前端/浏览器子系统、桌面外壳、CLI 打包器、AI/MCP 服务以及 4 个嵌套子包，体量与耦合度已明显超出单一 WebView 核心的维护边界：

- **Rust Workspace**：根 `Cargo.toml` 包含 **27 个成员 crate + 1 个根包（`auroraview` / `_core`，`src/` 下 75 个文件）**，合计 **28 个 crate**。
- **子包目录 `packages/`**：
  - `packages/auroraview-sdk`：118 个文件（`try-auroraview/auroraview-web-sdk` 已独立建仓，但 Core 主仓仍保留副本）
  - `packages/auroraview-offscreen`：29 个文件（`0.1.0.dev0`，尚未纳入发布流）
  - `packages/auroraview-dcc-mcp`：16 个文件（停留在 `auroraview-dcc-mcp-v0.1.0-preview.2`）
  - `packages/auroraview-ai`：13 个文件
- **上层演示、Python 与辅助目录**：
  - `gallery/`：85 个文件（`try-auroraview/auroraview-gallery` 已独立建仓，但主仓仍残留完整源码与打包配置）
  - `python/auroraview/`：111 个文件
  - `docs/`：172 个文件
  - `tests/`：150 个文件
  - `.github/workflows/`：21 条独立工作流

### 1.2 桌面应用线与 DCC 宿主线的结构性冲突

将桌面端全套产品与 DCC 宿主嵌入能力强行绑在同一套编译与发版节奏上，已经暴露出四个直接痛点：

1. **事件循环与渲染模型完全不同**：
   - 桌面/浏览器端假定 AuroraView 独占或主导事件循环，可自由启用系统托盘、原生菜单、多标签浏览器和独立二进制分发。
   - DCC 宿主（Blender、Maya、Houdini、Nuke、Unreal 等）永远由**宿主掌握主线程**（如 Qt loop、`bpy.app.timers`、GameThread），只需要极窄的主线程调度、表面托管、IPC 桥接与重试安全的清理契约。
2. **环境与分发约束冲突**：
   - DCC 内置 Python 跨越 `3.7`–`3.13`；例如 Blender Extensions 审核严格要求**零隐式下载、最小外部依赖、明确权限与独立许可证清单**。
   - 桌面端追求全功能打包，却与 DCC 轻量化需求背道而驰。
3. **发版节奏相互拖累**：
   - 桌面/AI 上游更新频繁（如 `auroraview-v0.5.15` 主要由 `genai` 0.5→0.6 与 Groq 适配驱动发版）。
   - 单一 `release.yml` 同时捆绑 Python wheels、CLI 二进制与 Gallery 二进制；例如 `auroraview-v0.5.14` 发布流程失败，导致 GitHub Release 缺少 macOS wheel 与 CLI/Gallery 产物。
4. **实测编译与依赖耦合过重**：
   - 根 `pyproject.toml` 构建每个 Python wheel 时默认同时打开 `runtime-desktop` 与 `runtime-dcc`，并在 `python-bindings` feature 中强绑定 `telemetry-python` 与 `sentry-python`。
   - 根 `Cargo.toml` 无条件链接 `tray-icon`、`muda`、`ctrlc`。
   - `crates/auroraview-core/Cargo.toml` 硬依赖 `auroraview-plugins`（进而拉入 `auroraview-extensions`），导致即便是纯嵌入式/无插件宿主也被迫编入插件与扩展系统。
   - 另一方面，多个重模块（`auroraview-ai-agent`、`auroraview-mcp`、`auroraview-offscreen`、`auroraview-dcc-mcp`）对 `auroraview-core` crate 实际上是**零代码依赖**，却一直被绑在主仓 `Cargo.lock` 与 CI 中。

---

## §2. 全组织命名标准化规范

为消除历史缩写、命名碰撞和跨语言不一致问题，在 `try-auroraview` 组织内执行统一的**全称、扁平、跨语言一致**命名标准：

### 2.1 命名通则

- **GitHub 仓库 / Cargo Crate / PyPI 发行包**：统一使用 `auroraview-<canonical-name>`（kebab-case）。**一律使用全称，禁止使用缩写。**
- **Python 导入模块 / Rust `[lib] name`**：统一使用 `auroraview_<canonical_name>`（snake_case）。
- **npm 包**：统一使用 `@auroraview/<name>`（例如 `@auroraview/sdk`、`@auroraview/agent-ui`）。
- **宿主标识 `HostAdapter.id`**：必须与仓库后缀 `<canonical-name>` 完全一致（例如 `"unreal"`、`"3dsmax"`、`"blender"`）。

### 2.2 显式标准化与更名映射表

| 历史/现状标识 | 标准化目标 | 规范细节与过渡策略 |
| --- | --- | --- |
| `crates/auroraview-ue` | **`auroraview-unreal`** | 迁入已有仓 `try-auroraview/auroraview-unreal`；Crate 命名为 `auroraview-unreal`，Rust lib 与 Python 模块为 `auroraview_unreal`，`HostAdapter.id = "unreal"`。**全面废止 `ue` 缩写。** |
| `max`（`thread_dispatcher/backends/max.py`、`MaxHostAdapter`） | **`auroraview-3dsmax`** | 新建/统一为 `try-auroraview/auroraview-3dsmax`；模块为 `auroraview_3dsmax`，`HostAdapter.id = "3dsmax"`（与 `dcc-mcp-3dsmax` 保持一致）。迁移期内保留已弃用的 `"max"` 别名并输出 deprecation 警告。 |
| `packages/auroraview-sdk` | **`auroraview-web-sdk`** | Core 内源码下线，统一归口已有仓 `try-auroraview/auroraview-web-sdk`；对外 npm 包维持 `@auroraview/sdk`。 |
| `crates/auroraview-ai-agent` + `packages/auroraview-ai` | **`auroraview-ai`** | 收敛至 `try-auroraview/auroraview-ai`（AI Agent Rust/Python 能力），与已有纯前端组件仓 `try-auroraview/auroraview-agent-ui`（`@auroraview/agent-ui`）明确区分。 |
| `packages/auroraview-dcc-mcp` vs `crates/auroraview-mcp` vs `python/auroraview/dcc_mcp/` | 统一归口 **`auroraview-mcp`**（复用 `dcc-mcp-core` 框架与 SDK） | 将原 `packages/auroraview-dcc-mcp`（纯 Python `ToolSet`/`BackendSession` 契约）与精简后的 `crates/auroraview-mcp`（基于 `dcc-mcp-protocols` 的 CDP `DccAdapter`）合并至单一仓库 `try-auroraview/auroraview-mcp`，不再手写 `rmcp`/OAuth/mDNS/AG-UI 重复服务端；保留 `auroraview_dcc_mcp` 兼容导入垫片，原过渡仓库 `auroraview-dcc-mcp` 已归档重定向。 |

---

## §3. 目标四层架构与依赖防火墙

拆分后的组织仓库按**严格单向依赖的 4 层结构**组织：上层消费下层公开契约，同层互不耦合，底层永远不反向依赖上层产品或具体 DCC 宿主。

```mermaid
flowchart TD
    subgraph L4["Layer 4: DCC 与引擎宿主适配层 (独立仓库与发布节奏)"]
        BL["auroraview-blender (Native Web Editor / Sidebar / Floating)"]
        MY["auroraview-maya"]
        HD["auroraview-houdini"]
        NK["auroraview-nuke"]
        UR["auroraview-unreal (原 auroraview-ue)"]
        UN["auroraview-unity (UPM / C# 协议客户端)"]
        MX["auroraview-3dsmax (原 max)"]
    end

    subgraph L3["Layer 3: 桌面应用 / CLI / AI / 展示产品层 (独立仓库)"]
        DK["auroraview-desktop (Desktop / Browser / 9 Feature Crates / Plugins)"]
        CL["auroraview-cli (CLI / Pack / Protect)"]
        AI["auroraview-ai (AI Agent Rust + Python)"]
        GL["auroraview-gallery"]
        AU["auroraview-agent-ui (React 组件库)"]
    end

    subgraph L2["Layer 2: 可插拔渲染引擎层 (按宿主形态二选一)"]
        AV["auroraview (瘦身 Core: Rust WebView / IPC / Dispatcher / Qt)"]
        OF["auroraview-offscreen (纯 Python 传输 + Portable Electron Bundle)"]
    end

    subgraph L1["Layer 1: 共享契约 / Web SDK / MCP 适配层"]
        WK["auroraview-web-sdk (@auroraview/sdk + event_bridge.js)"]
        CT["auroraview-contract (零依赖 Rust Traits, v1.x)"]
        MC["auroraview-mcp (dcc-mcp-core CDP DccAdapter + Python ToolSet/BackendSession)"]
    end

    BL --> OF
    BL -. "可选 Floating 路线" .-> AV
    BL -. "可选后端契约" .-> MC
    MY --> AV
    HD --> AV
    NK --> AV
    MX --> AV
    UR --> AV
    UN --> WK

    DK --> AV
    CL --> AV
    GL --> DK
    AI --> WK
    MC -. "CDP WebSocket" .-> AV
    AU --> WK

    AV --> CT
    AV --> WK
    OF --> WK
    MC -. "协议对齐" .-> WK
```

### 依赖方向防火墙不变量

1. **Core 永不反向导入宿主**：`auroraview` Core 不得在源码或依赖中硬编码 `bpy`、`maya`、`hdefereval`、`nuke`、`pymxs`、`unreal` 等宿主模块或枚举；所有宿主发现通过 `HostRegistry` 与外部注册机制完成。
2. **`auroraview-contract` 单副本原则**：`auroraview-contract` 保持空 `[dependencies]` 与独立 `1.x` 只增不破语义版本；`auroraview-core` 通过 `pub use auroraview_contract as contract;` 重新导出。所有 Rust 宿主或桌面消费仓一律通过 `auroraview_core::contract` 引用 trait，确保进程内只有唯一 `HostAdapter` / `RenderBackend` 类型实例。
3. **`auroraview-offscreen` 零 Rust 依赖**：`auroraview-offscreen` 只依赖标准库纯 Python 传输与 `auroraview-web-sdk` 构建产物（`event_bridge.js`），不依赖 `auroraview` Rust 扩展或 `auroraview-core`。
4. **纯 Python 契约零原生捆绑**：`BackendSession` / `Connection` 与 `Tool` / `ToolSet` 下沉到 `auroraview-dcc-mcp` 后，Blender/Unreal/Unity 接入后端时无需安装带有 WebView 二进制的 `auroraview` 主包。

---

## §4. 全量模块归属与迁出清单

下表覆盖 `try-auroraview/auroraview` `origin/main` 中的全部 28 个 workspace crate、4 个 `packages/*`、`gallery/` 以及 `python/auroraview/` 全部子树：

### 4.1 Rust Workspace（28 个 Crate）与前端/应用目录

| 当前路径 | 包 / Crate 名 | 目标仓库 | 目标产物 / 新名称 | 分发渠道 | 迁移波次 |
| --- | --- | --- | --- | --- | --- |
| `crates/auroraview-contract` | `auroraview-contract` | `auroraview`（保留） | `auroraview-contract`（独立 `1.x`） | crates.io | Wave 2 |
| `crates/auroraview-signals` | `auroraview-signals` | `auroraview`（保留） | `auroraview-signals` | crates.io | Wave 2 |
| `crates/auroraview-assets` | `auroraview-assets` | `auroraview`（保留） | `auroraview-assets` | crates.io | Wave 2 |
| `crates/auroraview-core` | `auroraview-core` | `auroraview`（保留并解除 `plugins` 硬依赖） | `auroraview-core` | crates.io | Wave 2 |
| `src/` + 根 `Cargo.toml` | `auroraview`（`_core`） | `auroraview`（保留并瘦身） | `auroraview`（轻量内核） | PyPI / GitHub Releases | Wave 3 |
| `crates/auroraview-dcc` | `auroraview-dcc` | `auroraview`（保留底座并去 `DccType` 硬编码） | `auroraview-dcc` | crates.io | Wave 3 |
| `crates/auroraview-telemetry` | `auroraview-telemetry` | `auroraview`（保留但降级为可选 feature） | `auroraview-telemetry` | crates.io | Wave 3 |
| `crates/auroraview-workspace-hack` | `auroraview-workspace-hack` | `auroraview`（随拆仓精简/按需保留） | workspace 内部 crate | 不发布 | Wave 1–3 |
| `packages/auroraview-sdk` | `@auroraview/sdk` | `auroraview-web-sdk`（已有仓） | `@auroraview/sdk`（主仓删除副本） | npm / GitHub Releases | Wave 1 |
| `gallery/` | `auroraview-gallery` | `auroraview-gallery`（已有仓） | `auroraview-gallery`（主仓删除副本） | GitHub Releases | Wave 1 |
| `packages/auroraview-offscreen` | `auroraview-offscreen` | `auroraview-offscreen`（已建仓） | `auroraview-offscreen` + Portable Bundle | PyPI + GitHub Releases | Wave 1 |
| `packages/auroraview-dcc-mcp` | `auroraview-dcc-mcp` | `auroraview-mcp`（已并入并归档过渡仓） | `auroraview-mcp`（含 `BackendSession` 与 `auroraview_dcc_mcp` 兼容垫片） | PyPI + GitHub Releases | Wave 1 |
| `crates/auroraview-ai-agent` + `packages/auroraview-ai` | `auroraview-ai-agent` / `auroraview-ai` | `auroraview-ai`（已建仓） | `auroraview-ai-agent` + `auroraview-ai` | crates.io / PyPI | Wave 1 |
| `crates/auroraview-mcp` | `auroraview-mcp` | `auroraview-mcp`（已建仓并瘦身） | `auroraview-mcp`（复用 `dcc-mcp-core` 框架/SDK） | crates.io / PyPI / Releases | Wave 1 |
| `crates/auroraview-ue` | `auroraview-ue` | `auroraview-unreal`（已有仓） | **`auroraview-unreal`**（重命名标准化） | crates.io / PyPI / Plugin | Wave 2 |
| `crates/auroraview-desktop` | `auroraview-desktop` | `auroraview-desktop`（新建仓） | `auroraview-desktop` | crates.io / PyPI | Wave 2 |
| `crates/auroraview-browser` | `auroraview-browser` | `auroraview-desktop`（新建仓） | `auroraview-browser` | crates.io | Wave 2 |
| `crates/auroraview-tabs` | `auroraview-tabs` | `auroraview-desktop` | `auroraview-tabs` | crates.io | Wave 2 |
| `crates/auroraview-bookmarks` | `auroraview-bookmarks` | `auroraview-desktop` | `auroraview-bookmarks` | crates.io | Wave 2 |
| `crates/auroraview-history` | `auroraview-history` | `auroraview-desktop` | `auroraview-history` | crates.io | Wave 2 |
| `crates/auroraview-downloads` | `auroraview-downloads` | `auroraview-desktop` | `auroraview-downloads` | crates.io | Wave 2 |
| `crates/auroraview-settings` | `auroraview-settings` | `auroraview-desktop` | `auroraview-settings` | crates.io | Wave 2 |
| `crates/auroraview-notifications` | `auroraview-notifications` | `auroraview-desktop` | `auroraview-notifications` | crates.io | Wave 2 |
| `crates/auroraview-devtools` | `auroraview-devtools` | `auroraview-desktop` | `auroraview-devtools` | crates.io | Wave 2 |
| `crates/auroraview-extensions` | `auroraview-extensions` | `auroraview-desktop` | `auroraview-extensions` | crates.io | Wave 2 |
| `crates/auroraview-plugins` + `core/` + `fs/` | `auroraview-plugins` / `-plugin-core` / `-plugin-fs` | `auroraview-desktop` | 同左 | crates.io | Wave 2 |
| `crates/auroraview-testing` | `auroraview-testing` | `auroraview-desktop`（或独立测试套件） | `auroraview-testing` | crates.io | Wave 2 |
| `crates/auroraview-cli` | `auroraview-cli` | `auroraview-cli`（新建仓） | `auroraview-cli` | crates.io / GitHub Releases | Wave 2 |
| `crates/auroraview-pack` | `auroraview-pack` | `auroraview-cli` | `auroraview-pack` | crates.io | Wave 2 |
| `crates/auroraview-protect` | `auroraview-protect` | `auroraview-cli` | `auroraview-protect` | crates.io | Wave 2 |

### 4.2 `python/auroraview/` 子树归属表

| 当前路径 | 核心职责 | 目标仓库 / 处置方式 | 迁移波次 |
| --- | --- | --- | --- |
| `__init__.py`, `api.py`, `child.py`, `py.typed`, `diagnostics.py` | Core 公开入口、子进程与诊断 | 保留在 `auroraview`（去除非核心重模块默认导出） | Wave 3 |
| `core/`（含 `webview.py`、`mixins/`、`signals.py`、`retained_window.py` 等） | 内核 WebView 生命周期、IPC、保留窗口 | 保留在 `auroraview`；`retained_window.py` 剥离 `import bpy` 硬编码 | Wave 3 |
| `adapter/`（`base.py`, `capability.py`, `registry.py`, `backends.py`, `hosts.py`） | 依赖方向防火墙与宿主注册表 | 契约保留在 `auroraview`；`hosts.py` 中具体 DCC 类迁出并标注弃用 | Wave 3 |
| `integration/backend.py` | 纯 Python `BackendSession` / `Connection` | 契约已合并入 `auroraview-mcp`，`auroraview` 保留兼容 re-export shim | Wave 1 |
| `integration/qt/`, `integration/bridge.py`, `integration/framework.py` | Qt 嵌入通用层与宿主集成基类 | 保留在 `auroraview`（供 Maya/Houdini/Nuke/3dsmax 共享） | Wave 3 |
| `integration/browser_extension.py` | 浏览器扩展桥接 | 随浏览器能力评估迁入 `auroraview-desktop` | Wave 2 |
| `browser/`, `ui/`, `features/` | 桌面浏览器界面、多标签/书签/下载/通知封装 | 迁入 `auroraview-desktop`，Core 仅留过渡弃用代理 | Wave 2 |
| `testing/` | CDP/Playwright/桌面测试辅助 | 迁入 `auroraview-desktop`；Host 契约测试另立 `auroraview-host-contract` | Wave 2–3 |
| `utils/thread_dispatcher/backends/{blender,maya,houdini,nuke,max,unreal}.py` | 各宿主具体调度器实现 | 迁入对应 `auroraview-<host>` 仓库（`max` 更名为 `3dsmax`），Core 内保留 deprecation shim | Wave 2–3 |
| `utils/thread_dispatcher/`（`base.py`, `registry.py`, `qt.py`, `fallback.py` 等） | 通用调度注册表与 Qt 基类 | 保留在 `auroraview` | Wave 3 |
| `dcc_mcp/` | 历史面板检查/导航 MCP 适配 | 与 `auroraview-mcp` 明确边界后整理文档并逐步收敛/弃用重叠入口 | Wave 1–3 |
| `telemetry.py`, `__main__.py` | 可选遥测包装与 CLI 入口 | `telemetry.py` 改为可选；`__main__.py` 将打包/重 CLI 委派至 `auroraview-cli` | Wave 2–3 |

### 4.3 对未推送本地分支 `codex/dcc-host-migration`（`da735caa`）的处置说明

本地仓库当前停留在分支 `codex/dcc-host-migration`（包含提交 `da735caa feat: split DCC host integrations` 以及未跟踪目录 `packages/auroraview-agent-ui/`、`examples/cuemesh_sidebar.py`）。其中：
- **不建议直接合入的部分**：`da735caa` 在 Core 主仓内部新建了 `packages/auroraview-blender/`、`packages/auroraview-maya/`、`packages/auroraview-houdini/`、`packages/auroraview-nuke/`、`packages/auroraview-unreal/`、`packages/auroraview-3dsmax/` 6 个子包。由于 `try-auroraview/auroraview-blender`、`-maya`、`-houdini`、`-nuke`、`-unreal` **已经存在独立仓库**，若再在 Core 内生成同名目录会制造第二套事实源与包名冲突。
- **应当摘取复用的部分**：该分支对 `crates/auroraview-contract/src/backend.rs`、`crates/auroraview-core/src/backend/factory.rs`、`crates/auroraview-dcc/src/config.rs` 的契约/弃用推进，以及**删除 `crates/auroraview-ue`**、将 `max` 规范化为 `3dsmax` 的改动思路是有价值的，应在基于最新 `origin/main` 重建的干净分支中按本 RFC 分波次摘取合入。

---

## §5. 三波次无阻塞拆仓执行计划

为避免“一次性大拆导致所有仓都编不过”，严格按依赖拓扑分三波执行：

### Wave 1：零 `auroraview-core` Crate 依赖模块迁出（立即可执行，直接解锁 Blender 上线）

本波涉及的 6 个模块均**不依赖 `auroraview-core` Rust crate**，无需等待 crates.io 发布：

1. **合入 Core PR #516 并清理 `packages/auroraview-sdk/`**
   - 切至消费 `try-auroraview/auroraview-web-sdk` 的已发布制品与 `event_bridge.js`，删除 Core 内 118 个前端源码文件与相关前端 CI 构建步骤。
2. **迁净 `gallery/` 并清理 `build-gallery.yml`**
   - 确认最新变更已同步至 `try-auroraview/auroraview-gallery` 后，从 Core 删除 `gallery/`（85 个文件）及 `release.yml` 中的 Gallery 构建逻辑。
3. **拆出独立仓库 `try-auroraview/auroraview-offscreen`**
   - 使用保留历史记录的拆分方式迁出 `packages/auroraview-offscreen`。
   - 解除 `helper/main.cjs` 与 `justfile` 对 `../../auroraview-sdk/dist/inject/event_bridge.js` 的相对路径硬编码，改为消费 `auroraview-web-sdk` 锁定版本产物。
   - **正式版发版**：去掉 `0.1.0.dev0` 后缀，通过 OIDC 发布纯 Python wheel 到 PyPI；新增 Release workflow 自动采集并校验 Electron 二进制，产出带 `bundle-manifest.json`、`SHA256SUMS` 与 Chromium/FFmpeg 许可证的 `win32-x64` Portable Bundle。
   - **兼容性与协议增强**：在 `_pipes.py` 中基于 Win32 `PeekNamedPipe` / 非阻塞抽象解除 Python 3.12+ 限制，**兼容 Python 3.11（解锁 Blender 4.2 LTS）**；将 `runtime-lock.json` 与 `build_runtime.py` 扩展为多平台清单结构，为后续 macOS / Linux Bundle 铺路。
4. **拆出独立仓库 `try-auroraview/auroraview-ai`**
   - 迁出 `crates/auroraview-ai-agent` 与 `packages/auroraview-ai`（实测零 `auroraview-core` 依赖），让 `genai` 等大模型生态的高频升级彻底脱离 Core。
5. **合并迁出至统一仓库 `try-auroraview/auroraview-mcp`（复用 `dcc-mcp-core` 框架）**
   - 将原 `packages/auroraview-dcc-mcp`（含 `auroraview_dcc_mcp` 兼容导入垫片与 `BackendSession` 契约）与瘦身后的 `crates/auroraview-mcp`（移除手写 `rmcp`/OAuth/mDNS/AG-UI 重复实现，改用 `dcc-mcp-protocols v0.22.2`）统一合并至 **`try-auroraview/auroraview-mcp`**；过渡仓 `auroraview-dcc-mcp` 归档并重定向。
   - 从 Core `Cargo.lock` 彻底甩掉 `rmcp`、`warp`、`axum`、`bcrypt`、`jsonwebtoken` 以及旧版 `dcc-mcp-protocols` git 依赖。

### Wave 2：发布 Rust 底座至 crates.io + 拆离 Rust 消费仓

本波解除其余 Rust crate 的本地 `path = "../..."` 耦合：

1. **切断 `auroraview-core` 对 `auroraview-plugins` 的硬依赖**
   - 修改 `crates/auroraview-core/Cargo.toml`，将 `auroraview-plugins` 设为可选 feature 或将其绑定逻辑上移至 `auroraview-desktop`，使底座依赖收口为最简链条：`auroraview-contract` → `auroraview-signals` / `auroraview-assets` → `auroraview-core`。
2. **发布底座 4 个 Crate 到 crates.io**
   - 优先发布 `auroraview-contract`（`1.0.x`）、`auroraview-signals`、`auroraview-assets`、`auroraview-core`，并在发布后核验 `auroraview_core::contract` 单副本约束。
3. **迁移并标准化 `crates/auroraview-ue` → `try-auroraview/auroraview-unreal`**
   - 将 `crates/auroraview-ue` 迁入 `try-auroraview/auroraview-unreal`，改用 crates.io 上的 `auroraview-core` 与 `auroraview-signals`；同步完成 crate/lib/Python 模块全称重命名（`auroraview-unreal` / `auroraview_unreal`），同时迁出 `thread_dispatcher/backends/unreal.py`。
4. **拆出独立仓库 `try-auroraview/auroraview-desktop`**
   - 迁出 `auroraview-desktop`、`auroraview-browser`、`tabs`/`bookmarks`/`history`/`downloads`/`settings`/`notifications`/`devtools`/`extensions`、`auroraview-plugins`（含 `core`/`fs`）、`auroraview-testing` 以及 `python/auroraview/browser/`、`ui/`、`features/`、`testing/`。
   - 改为依赖 crates.io `auroraview-core` 与 PyPI `auroraview`。
5. **拆出独立仓库 `try-auroraview/auroraview-cli`（含 `pack` / `protect`）**
   - 迁出 `auroraview-cli`、`auroraview-pack`、`auroraview-protect`，建立独立的桌面 CLI/打包器二进制发布工作流，从 Core `release.yml` 彻底解绑。

### Wave 3：Core 最终瘦身、DCC 反向依赖清零与 RFC 0019 收口

1. **瘦身 `auroraview` Python wheel 默认构建**
   - 根 `Cargo.toml` 与 `pyproject.toml` 不再默认启用 `runtime-desktop`、`tray-icon`、`muda`、`ctrlc`、`sentry-python` 与 `telemetry-python`，将上述能力改为显式 optional features，让默认 `auroraview` wheel 体积与编译依赖大幅下降。
2. **解耦 `RetainedWindow` 的宿主退出钩子**
   - 移除 `python/auroraview/core/retained_window.py` 中硬编码的 `import bpy`、`self._blender_host` 与 `_blender_exit_pre` 注册逻辑，抽象为标准宿主生命周期回调接口（由宿主适配器显式注入 `exit_pre` / 重载钩子）。
3. **宿主插件化与契约测试闭环**
   - 在 `auroraview.adapter` 中落地标准外部发现机制（如 `importlib.metadata.entry_points(group="auroraview.hosts")` 配合 `register_host_adapter`）。
   - 将各 DCC 调度器迁回各自仓库（新建 `try-auroraview/auroraview-3dsmax` 承接原 `max.py` 并提供 `"max"` 弃用别名）；对 Core 内置 `DccType`、`adapter/hosts.py` 具体宿主类及 `thread_dispatcher/backends/*` 挂正式 deprecation。
   - 交付 RFC 0019 规划的 **`auroraview-host-contract`** pytest 契约测试插件，覆盖 `set_call_dispatcher`、`set_event_dispatcher`、`request_close`、`wait(0)` 与退出/重载钩子。
4. **文档单一事实源收口**
   - Core 仓库的 `docs/dcc/*.md` 精简为架构说明与宿主仓库索引，将使用手册与版本矩阵迁移至各自 `try-auroraview/auroraview-<host>` 仓库及 `try-auroraview.github.io`。

---

## §6. 与 `auroraview-blender` 线上发布的联动计划

| 阶段 | 解锁前置（来自本 RFC） | `auroraview-blender` 侧配套动作 | 面向用户的里程碑交付 |
| --- | --- | --- | --- |
| **Phase A：Public Preview** | Wave 1 完成 `auroraview-offscreen` PyPI 发版 + `win32-x64` Portable Bundle Release + `auroraview-dcc-mcp` `0.1.0` 发版 | 1. 评审合入 Draft PR #7（`agent/blender-input-contract-20261013`）并清理已合入远端分支<br>2. 统一 `pyproject.toml`、`blender_manifest.toml`、`__init__.py`（`bl_info`）版本号与 Blender `4.2.0` 下限，补全 `[permissions]`<br>3. 清理过期文档（`docs/core-compatibility.md`、`docs/consumer-tools.md`、`docs/native-panels.md`、`CHANGELOG.md`）<br>4. 新增 `.github/workflows/release.yml` 自动产出 **纯原生面板版 ZIP** 与 **含校验后 `auroraview-offscreen` wheel 的 Web Editor 版 ZIP** + `SHA256SUMS`<br>5. 偏好设置面板补充官方 Portable Bundle 下载与校验提示<br>6. 完成 Windows + Blender 5.x 前台键盘 / Ctrl+A / Unicode / 多窗口真机验收 | 发布 **`auroraview-blender v0.1.0-beta.1`**（普通用户可直接下载 Extension ZIP + Portable Bundle 开箱使用） |
| **Phase B：生产 LTS 与扩展商店上架** | Wave 1 补齐 `auroraview-offscreen` Windows Python 3.11 管道支持；Wave 3 瘦身 Core 并解除 `RetainedWindow` 中 `import bpy` 冲突 | 1. 开放 **Windows Blender 4.2 LTS（Python 3.11）** 支持<br>2. 核对并满足 Blender Extensions Platform 审核规则，提交扩展上架<br>3. 明确 `open_editor` 与 `BlenderSession`（`RetainedWindow`）双路线边界与开发模板 | 覆盖主流 LTS 生产环境，确立 `auroraview-dcc-mcp` 后端接入标准 |
| **Phase C：跨平台 GA** | `auroraview-offscreen` 补齐 macOS（arm64/x64）与 Linux（x64）Portable Bundle，并在 `protocol.json` 中补齐剪贴板、IME 组合态、拖拽与高效帧传输 | 完成 Win / macOS / Linux 全平台交互与性能验收 | 摘除 Experimental 标签，发布 **`v1.0.0`**（或稳定 `0.2.0`） |

---

## §7. 多仓治理、CI 复用与验收门禁

为防止拆成多仓后出现 CI 模板复制粘贴、权限碎片化或版本漂移，建立以下 4 项组织级治理规则：

1. **共享工作流下沉至 `try-auroraview/.github`**
   - 沉淀 3 条可复用工作流（`workflow_call`）：
     - `reusable-python-release.yml`：纯 Python / PyPI OIDC Trusted Publishing + `SHA256SUMS` 生成与上传回读校验。
     - `reusable-rust-crate.yml`：Rust workspace check / clippy / crates.io 发布门禁。
     - `reusable-dcc-extension.yml`：Blender Extension ZIP 构建、wheel 字节与成员完整性校验、Manifest 校验。
2. **保留历史的分仓方式**
   - 迁移已有模块到新仓时，统一使用 `git filter-repo`（或等价保留历史方案）提取对应目录与提交历史，并在原仓删除对应路径、在迁移 PR 中记录源 Commit SHA。
3. **独立的 Trusted Publishing 与保护规则**
   - 每个对外发包的仓库单独配置 PyPI / npm / crates.io Trusted Publisher（OIDC），`main` 分支启用强制 PR 检查与语义化版本 Tag 策略。
4. **波次放行门禁（Exit Criteria）**
   - **Wave 1 Gate**：Core 不再包含 `packages/auroraview-offscreen/`、`packages/auroraview-dcc-mcp/`、`packages/auroraview-ai/`、`crates/auroraview-ai-agent/`、`crates/auroraview-mcp/`（以及后续清理的 `packages/auroraview-sdk/` 与 `gallery/`）；`auroraview-offscreen` 与 `auroraview-mcp` 均能在全新虚拟环境中独立构建/安装并通过单测；`auroraview-blender` CI 可直接从 Release 拉取并校验 `auroraview-offscreen` wheel 与 runtime bundle。
   - **Wave 2 Gate**：`auroraview-core` 不再强依赖 `auroraview-plugins`；底座 4 crate 成功发布 crates.io；`auroraview-unreal`、`auroraview-desktop`、`auroraview-cli` 在各自独立仓库通过编译与测试；`auroraview-ue` 名称从活跃源码彻底消失。
   - **Wave 3 Gate**：Core `retained_window.py` 不再包含 `import bpy`；外部宿主可通过 `entry_points` 注册并通过 `auroraview-host-contract` 测试套件；Core 默认 Python wheel 不再强拉桌面托盘与错误上报运行时。

---

## §8. 已确认决策项（Confirmed Decisions）

以下 4 项决策已于 2026-12-02 由仓库所有者审阅确认，作为 Wave 1–3 执行基准：

1. **[已确认] CLI 与打包工具链合并度**：`auroraview-cli`、`auroraview-pack`、`auroraview-protect` 合并迁入单个 **`auroraview-cli`** 仓库，统一承接独立二进制分发工具链。
2. **[已修订并落地] 统一 MCP 仓库并复用 `dcc-mcp-core`**：按所有者 2026-12-02 后续决策，不再拆出两个 MCP 仓库，而是将 Python 契约（原 `packages/auroraview-dcc-mcp` + `BackendSession`）与瘦身后的 Rust CDP `DccAdapter`（移除手写 `rmcp`/OAuth/mDNS/AG-UI 重复实现，改用 `dcc-mcp-protocols v0.22.2`）统一合并至 **`try-auroraview/auroraview-mcp`**；同时提供 `auroraview_dcc_mcp` 兼容导入垫片，原过渡仓 `auroraview-dcc-mcp` 已归档重定向。
3. **[已确认] crates.io 发布前置时机**：Wave 1 完成后即启动底座 4 个 crate（`auroraview-contract`、`auroraview-signals`、`auroraview-assets`、`auroraview-core`）向 crates.io 的首次发布，解锁 Wave 2。
4. **[已确认] RFC 0020 权威落盘位置**：本 RFC 合入 `try-auroraview/auroraview` 的 `docs/rfcs/0020-multi-repo-split-and-naming-standardization.md`（基于 `origin/main` 的干净分支提交），后续在 `try-auroraview/.github` 补充组织仓库全景索引。
