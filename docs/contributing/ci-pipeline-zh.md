# CI 流水线架构

## 如何选择检查

`pr-checks.yml` 为每个 PR 和每次主分支推送计算一次检查范围。用
`vx just ci-route` 预览本地相对 `origin/main` 的任务列表。
用 `vx just test-ci-routing` 验证路由和合并门禁，无需编译原生代码。

`scripts/ci/route_changes.py` 从 PR 的共同祖先或推送前后的提交计算差异。
重命名同时考虑旧路径和新路径，混合改动取并集。共享 CI 输入、工作区锁文件、
未知输入、空差异或无法读取差异时，执行该事件的全部检查。

| 变更 | PR 检查 |
| --- | --- |
| README、站点以外的译文、`assets/images/` 里的说明图片 | 仓库链接和包身份 |
| VitePress 页面、配置、站点资源和示例源码 | 构建一次站点，包含示例生成 |
| Rust 包 | 按 Cargo 清单追踪下游，包括可选依赖和平台依赖。只改测试时检查所属包。 |
| Python 包 | Python、wheel、兼容性和相关宿主测试 |
| Web SDK 锁定文件（`.auroraview-sdk-version`、`.auroraview-sdk-assets.json`） | 全量 PR 检查并触发 `verify-sdk-release.yml` |
| Gallery | 前端构建、浏览器测试和打包冒烟测试 |

每个 PR 都会运行 **Commit Lint** 和 **PR Ready**。后者核对计划和实际结果，
意外跳过、失败或取消都会阻止通过。宿主和 ABI 专项工作流继续按各自的输入触发。
主分支推送复用同一套路由选择 Pages、Rust 包和 DCC 检查。
手动全测和实际发布保留各自的运行矩阵。

## 制品复用

PR 从主分支恢复 Cargo 下载缓存。构建目录和虚拟环境只保留在当前运行器上。
DCC 测试复用本次 PR 的 Linux wheel。只有主分支 Pages 部署上传站点。
发布前会核对源码树与所需 wheel 制品，独立校验已发布的 `@auroraview/sdk`，
并独立构建缺少的制品。

## 发布工作流

发布流程由 `.github/workflows/release.yml` 处理，管理以下内容：

1. **版本管理**: 使用 `release-please` 自动化版本升级和变更日志生成
2. **Wheel 构建**: 为所有支持的平台构建平台特定的 wheel
3. **包发布**: 发布 Python wheel 到 PyPI，并验证独立 Web SDK 的发布结果
4. **GitHub 发布**: 创建包含 CLI 二进制文件和 Gallery 可执行文件的发布资源

release-please 同步更新 `Cargo.toml`、`pyproject.toml` 和 `Cargo.lock` 中的工作区版本。
独立维护版本的 contract、workspace-hack crate 保留自身版本，发布 PR 继续使用严格的
Cargo 锁文件检查。

### 支持的平台

| 平台 | 架构 | Python Wheel | PyPI 上传 | GitHub 发布 |
|------|------|-------------|-----------|-------------|
| Windows | x64 (amd64) | ✅ 是 | ✅ 是 | ✅ 是 |
| macOS | universal2 (x64+ARM64) | ✅ 是 | ✅ 是 | ✅ 是 |
| Linux | x86_64 | ✅ 是 | ❌ 否 | ✅ 是 |
| Windows | ARM64 | ❌ 否 | ❌ 否 | 仅 CLI/Gallery |
| Linux | ARM64 | ❌ 否 | ❌ 否 | 仅 CLI/Gallery |

**为什么没有 ARM64 Python wheel？**

- **Linux ARM64**：`wry` 依赖 `webkit2gtk`，需要原生 ARM64 系统库（`libwebkit2gtk-4.1-dev`）。从 x86_64 交叉编译需要完整的 ARM64 sysroot 及这些库，极其复杂且不可靠。`pkg-config` 在没有正确配置交叉编译 sysroot 的情况下无法解析 ARM64 库路径。
- **Windows ARM64**：`maturin` 需要与目标架构匹配的 Python 解释器来确定正确的 wheel 文件名和 ABI 标签。GitHub Actions 运行器仅提供 x86_64 Python 解释器。
- **解决方法**：ARM64 用户可以从源码构建（`pip install .`，需要 Rust 工具链），或使用 CLI/Gallery ARM64 二进制文件（纯 Rust 构建，不依赖 Python）。

注意：Linux x86_64 wheel 不会上传到 PyPI，因为它们需要系统库（webkit2gtk）并使用非标准平台标签。Linux 用户应从 GitHub 发布页面安装或从源代码构建。

### NPM 发布

依据 RFC 0020，`@auroraview/sdk` 由独立仓库
[auroraview-web-sdk](https://github.com/try-auroraview/auroraview-web-sdk) 发布。
npm Trusted Publisher 归属于该仓库的 `release.yml` 和 `npm` environment。
SDK 与 Core 独立维护版本，Core 的 release-please 不再修改 SDK 包版本。

Core 在 `.auroraview-sdk-version` 固定版本，在 `.auroraview-sdk-assets.json`
记录独立仓提交、npm 包 SHA-512 和 GitHub 归档 SHA-256。升级时同步更新两份文件
（或运行 `python scripts/ci/fetch_sdk_assets.py --version <v> --write-pin`）。
上传 Core Release 附件前，`verify-sdk-release.yml` 运行 `vx just check-sdk-release`
和 `vx just check-sdk-assets`。该检查通过 `gh` 下载归档，逐字节核对 Rust 嵌入的
八份脚本，禁用安装脚本后从公开 registry 安装 npm 包，验证签名和构建来源，再用独立
的 Node 消费脚本（`scripts/ci/check_sdk_consumer.mjs`）测试 ESM/CJS、信号和浏览器包。
整个过程不使用 npm 写入凭据。

离线复验前请先缓存工具，并在线运行前两条命令。将 `VERSION` 替换为固定版本，
将 `DIR` 替换为同一个已有目录。

```sh
vx gh release download sdk-vVERSION --repo try-auroraview/auroraview-web-sdk --pattern sdk-assets-vVERSION.tar.gz --dir DIR
vx npm@24.22.3 pack @auroraview/sdk@VERSION --ignore-scripts --registry=https://registry.npmjs.org/ --pack-destination DIR
vx --cache-mode offline just check-sdk-artifacts DIR
```

离线模式校验固定摘要并执行相同的消费测试，跳过 npm 在线签名复核。
如需对比外部 SDK 构建产物，可在第三条命令末尾加上 `--compare-dist <dir>`，
逐字节对比外部 dist 目录与已安装发布包。Node VM 测试不覆盖原生 CEF。

### macOS Intel Gallery

x64 Gallery 使用原生 `macos-15-intel` runner。cryptography 49+ 等 Python 依赖已不再
提供 Intel macOS wheel，改由原生 runner 使用架构校验后的静态 OpenSSL 编译扩展，
保证便携产物不依赖构建机器上的 Homebrew 安装。

### PyPI 发布

Python 包作为 `auroraview` 发布到 PyPI。关键注意事项：

1. **文件大小限制**: PyPI 对每个文件有 100MB 限制。源代码分发包（sdist）通常由于捆绑的资源而超过此限制，因此它们仅单独构建用于 GitHub 发布。
2. **平台标签**: 只有 Windows 和 macOS 的 wheel 会上传到 PyPI。Linux wheel 使用非标准标签并被排除。
3. **ABI3 支持**: Python 3.8+ 使用 abi3（稳定 ABI），每个平台只需一个 wheel。Python 3.7 需要单独的非 abi3 构建；CI 为 Linux/Windows 发布专用 `cp37` wheel，macOS 3.7 用户应从源码构建。

## 故障排除

### 检查范围异常

将 `vx just ci-route` 与 Detect Changes 的结果对照。检查工作区清单中的依赖关系，
修改规则后运行路由测试。

### NPM 发布失败，返回 404

错误：`404 Not Found - PUT https://registry.npmjs.org/@auroraview%2fsdk`

发包归属为 `try-auroraview/auroraview-web-sdk` 的 `release.yml`、`npm` environment，
应检查该仓库的 npm Trusted Publisher。Core 不应添加第二套发包授权或发布旧 SDK 副本。
如果是 Core 的验证任务失败，检查 `.auroraview-sdk-version` 固定版本、registry 可用性、
npm 签名、构建来源及包仓库元数据。

### PyPI 发布失败，提示"文件太大"

错误：`400 File too large. Limit for project 'auroraview' is 100 MB`

**解决方案**：
- 对于包含 Rust 代码和资源的源代码分发包（sdist），这是预期的
- CI 工作流会自动将 sdist 从 PyPI 上传中排除
- sdist 单独构建并仅上传到 GitHub 发布
- 需要源代码的用户可以从 GitHub 发布页面下载

### ARM64 构建失败

ARM64 Python wheel 构建已从 CI 中移除，原因是根本性的交叉编译限制：

- **Linux ARM64**：`wry`/`webkit2gtk` 在没有完整 ARM64 sysroot 的情况下无法交叉编译。`pkg-config` 报错 "not been configured to support cross-compilation"，因为 x86_64 运行器上没有 ARM64 开发库。
- **Windows ARM64**：`maturin` 找不到匹配的 Python 解释器。错误："Need a Python interpreter to compile for Windows without PyO3's generate-import-lib feature"。即使启用 `generate-import-lib`，maturin 仍需要解释器来生成 wheel 打包元数据。

CLI 和 Gallery 的 ARM64 二进制文件（纯 Rust，无 Python 依赖）仍通过交叉编译构建，可在 GitHub Releases 中获取。
