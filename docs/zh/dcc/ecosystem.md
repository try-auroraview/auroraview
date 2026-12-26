# AuroraView 与 DCC Buddy 的宿主覆盖

同一套助手前端可以复用 Web SDK。各软件仍负责自己的窗口、主线程和场景操作。
宿主没有合适的内嵌接口时，可以在独立窗口读取 DCC Buddy 服务发布的项目资料。

## 哪些软件能接入

2026 年 12 月 26 日的核对以
[DCC Buddy 宿主目录](https://github.com/dcc-mcp/dcc-mcp-core/blob/a84ea09a6ed7f01ba38499345ad9a7cf1ba829f0/dcc-mcp-catalog.yml)
为准。只统计公开、未归档、标有 adapter 的宿主仓库。严格大于 5 星的有 10 个，
另外纳入指定的 Godot 和 Unity。Unreal 已在这 10 个里面。mGear 归入 Maya，
基础库和插件集合不单独计数。Nuke 继续保留已有接入。

| 宿主 | GitHub 星数 | 可复用的部分 | 仍需验证的部分 |
| --- | ---: | --- | --- |
| [Maya](https://github.com/try-auroraview/auroraview-maya) | 102 | 独立 Qt 适配包，宿主调度 | 交互模式的回调、焦点、关闭重开 |
| [Blender](https://github.com/try-auroraview/auroraview-blender) | 95 | 定时器、浮窗、可选离屏渲染 | 各版本的输入法、多窗口、资源回收 |
| [Houdini](https://github.com/try-auroraview/auroraview-houdini) | 20 | Qt Python Panel | 授权宿主中的父子窗口、场景回调清理 |
| [SpeedTree](https://github.com/dcc-mcp/dcc-mcp-speedtree) | 17 | 独立窗口读取服务上下文 | 授权 Modeler、导出任务与只读模式的区分 |
| [Photoshop](https://github.com/dcc-mcp/dcc-mcp-photoshop) | 16 | 独立窗口，保留 UXP 通信 | 活动文档切换、UXP 权限和宿主版本 |
| [ZBrush](https://github.com/dcc-mcp/dcc-mcp-zbrush) | 15 | 独立窗口，保留专用脚本接口 | 当前工具、子工具和版本支持 |
| [Unreal](https://github.com/try-auroraview/auroraview-unreal) | 15 | 原生 CEF、Slate、游戏线程、Web SDK | 分版本验证 Editor、PIE、打包游戏和实际渲染 |
| [Substance 3D Designer](https://github.com/dcc-mcp/dcc-mcp-substance3d-designer) | 14 | 独立窗口，Qt 面板候选 | 图切换、Qt 版本及停靠面板销毁 |
| [3ds Max](https://github.com/try-auroraview/auroraview-3dsmax) | 13 | 独立 Qt 适配包，兼容 max 别名 | 授权宿主中的焦点、超时取消和重开 |
| [MotionBuilder](https://github.com/dcc-mcp/dcc-mcp-mobu) | 6 | 独立窗口，Qt 面板候选 | 空闲调度、时间线和回调移除 |
| [Godot](https://github.com/dcc-mcp/dcc-mcp-godot) | 5 | 编辑器插件与独立场景树检查窗口 | 原生停靠、运行中的游戏 |
| [Unity](https://github.com/try-auroraview/auroraview-unity) | 2 | Windows x64 编辑器、WebView2、C# 主线程 | 停靠、重载、焦点和可见交互。未覆盖 Player。 |

星数只用于安排验证顺序。独立窗口路线要求目标服务确实发布相应字段。
每个宿主的文档、场景读写和内嵌能力都要单独验收。

### Windows 本机验证范围

| 实际环境 | 已核对内容 |
| --- | --- |
| Maya 2022、2025、2026 | 独立解释器中的原生 Qt 信号、同步读取与清理 |
| Blender 5.2.3 LTS | 后台场景帧事件、订阅解除、宿主数据读取 |
| 3ds Max 2024 | 批处理中的注册、别名、主线程识别和卸载。旧服务 0.2.1 没有上下文端点，可显式读取注册信息。 |
| MotionBuilder 2022、2024 | 两版验证同步导入和原生场景访问。2024 另验证适配器 0.5.1 与 Core 0.22.7 的线程调度、实例匹配和关闭。 |
| Unity 2022.3.62f3c1 | EditMode、DCC Buddy 0.19.0 双包加载和只读命令。WebView2 子窗口与双向通信单独测试。 |
| Godot 4.7.2 | 无界面编辑器连接独立的 Rust 窗口，读取并刷新六个真实节点。 |
| Unreal 4.18、4.26、5.5、5.7、5.8、5.9 | 各版编译 Editor 和 Game 插件。5.9 额外运行 Development、Shipping 打包游戏，使用无渲染模式。 |

上述批处理和编译检查不覆盖可见面板。Houdini、SpeedTree、Photoshop、ZBrush、
Substance 3D Designer 本轮验证到安装与服务入口加载，保留真机验收项。

## 如何判断当前能力

```sh
vx python -m auroraview hosts --ecosystem --host godot
vx python -m auroraview hosts --host maya --probe
vx just audit-host-routes
vx just test-host-routes
```

第一条命令离线查询接入方式，`catalogued` 只表示清单中有记录。第二条在实际
Python 进程探测适配器。第三条用本机 GitHub CLI 重新核对星数、宿主目录和缺项，
不会安装插件。最后一条验证服务、路由和生命周期。

## 助手如何读取上下文

可信应用指定正在运行的本机服务。页面只能调用 `host.context`，不能指定端口或执行任意工具。
把独立窗口放在宿主 UI 线程之外，只对可信前端公开文档名。

```python
from auroraview.dcc_mcp import Companion

with Companion(server, "godot").bind(view):
    view.show()  # 独立阻塞窗口，保持绑定到窗口关闭。
```

```javascript
import { createAuroraView } from '@auroraview/sdk'

const client = await createAuroraView().whenReady({ timeoutMs: 5000 })
const context = await client.call('host.context', {})
```

每次读取前后均核对服务实例和回环地址，服务重启后需要重新绑定。
服务发布的上下文可能滞后。要编辑场景，应通过[显式注册的工具](../guide/dcc-mcp)
在宿主线程再次核对文档和对象身份，并按宿主规则实现撤销。

连接另一个进程时，向 `Companion.from_registry` 提供可信的本机清单读取函数
和完整实例 ID。可参考[只打印摘要的示例](https://github.com/try-auroraview/auroraview/blob/main/examples/dcc_buddy_context.py)。

```python
reader = Companion.from_registry(inventory, "3dsmax", instance_id)
legacy = Companion.from_registry(inventory, "3dsmax", instance_id, registry_only=True)
```

默认读取失败会报错。对于没有上下文接口的老版本，可以明确选择第二种方式，
返回值标有 `metadata_source=registry`。注册信息可能滞后，不能用来确认场景编辑。
实例消失、重名、进程更换或服务不可用时，读取会中止。

## 选择依赖版本

`vx just audit-host-routes --published` 会额外读取 PyPI 元数据，核对
`uv.lock` 中的 Core 版本。2026 年 12 月 26 日核对时，12 个目标中有 10 个
发布包允许 Core 0.22.7。
[Houdini 0.45.0](https://pypi.org/project/dcc-mcp-houdini/0.45.0/) 和
[Unreal 0.3.19](https://pypi.org/project/dcc-mcp-unreal/0.3.19/) 仍要求 Core
低于 0.21。将这两个已发布版本放在单独的 0.20.x 环境。安装前请以实际包元数据
为准，宿主和前端可以各自保留兼容的解释器与渲染器。

## 让 DCC 面板和助手共用 SDK

[Web SDK](https://github.com/try-auroraview/auroraview-web-sdk) 负责发布 npm 包和宿主注入脚本。
[Gallery](https://github.com/try-auroraview/auroraview-gallery) 的示例列表和 AI 面板都从
`@auroraview/sdk/react` 取得客户端。其他前端可从 `@auroraview/sdk` 调用 `createAuroraView()`。
在应用的锁文件中固定同一发布版本，避免将 SDK 源码复制到宿主仓库。

需要离线加载脚本的 Unity、Unreal 或 Godot 应用可打包公开的 `@auroraview/sdk/browser`。
在 Core 仓中运行 `vx just check-sdk-release` 会生成经过校验的
`target/web-sdk/auroraview.js`。它提供 `AuroraViewSDK.createAuroraView()`。
注入事件脚本和浏览器客户端分工不同。前者连接宿主，后者负责请求、订阅和取消。
等连接就绪后再调用宿主明确提供的方法，关闭面板时释放订阅。

[DCC Buddy 宿主](https://github.com/dcc-mcp/dcc-assistant-host) 负责验证文档和实例身份。
助手界面通过受限客户端读取会话。场景权限、主线程调度和窗口生命周期由宿主负责。
不要把通用命令执行接口、会话凭据或服务端口交给页面。

## Godot

安装 Godot 4 并放入 PATH，或给第一条命令传入可执行文件路径。默认测试创建临时工程，
使用官方插件读取六个节点的名称和层级，关闭后验证旧会话失效。现有用户工程保持原样。
显示检查窗口还需要当前构建的 wheel 和指定版本的
[Artwork](https://github.com/dcc-mcp/artwork/tree/29a830a3b32e3745afbcadd706adbb9e85d6ba18)。

```sh
vx just test-godot
vx just check-sdk-release
vx just build-wheel
vx just godot-panel PATH_TO_WHEEL PATH_TO_ARTWORK
```

若希望由 Rust 原生应用承载同一面板，可再执行以下命令。最后一个参数是
`target/release/examples/client` 的实际路径，Windows 下带 `.exe` 后缀。
自定义 Cargo 输出目录或构建目标时请使用对应的产物路径。

```sh
vx just build-companion
vx just godot-panel PATH_TO_WHEEL PATH_TO_ARTWORK godot --native-client PATH_TO_CLIENT
vx just test-companion
```

原生客户端通过子进程管道发送 `host.context` 和 `scene.tree` 两种无参数查询。
读取在工作线程执行，窗口线程保持响应。消息超限或请求编号不匹配时停止读取。

检查窗口独立运行。它只读取场景，保留编辑器的选择顺序和快捷键。
无界面测试通过后，还需分别验证网页渲染、输入与停靠行为。
