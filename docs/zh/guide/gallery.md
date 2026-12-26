# Gallery

AuroraView Gallery 是一个综合展示应用，演示了 AuroraView 框架的所有功能和能力。它既是参考实现，也是开发者的测试平台。

## 下载

请在 [Gallery 独立仓库](https://github.com/try-auroraview/auroraview-gallery) 查看发布包和各平台的 CI 构建产物。
首次独立发布前，可以下载 [Core 0.5.25 的历史归档](https://github.com/try-auroraview/auroraview/releases/tag/auroraview-v0.5.25)。

> **注意**：Gallery 是使用 `auroraview-cli` 打包的独立应用程序。它包含所有依赖项，不需要安装 Python。

## 功能概览

Gallery 展示了以下 AuroraView 能力：

### 示例浏览器

按类别浏览和运行示例应用：

- **Getting Started**：快速入门示例和基本用法模式
- **API Patterns**：使用 AuroraView API 的不同方式
- **Window Features**：窗口特效和高级功能
- **DCC Integration**：DCC 特定示例

![Gallery 主界面](/gallery/main.png)

### 类别视图

#### Getting Started

![Getting Started](/gallery/getting_started.png)

#### API Patterns

![API Patterns](/gallery/api_patterns.png)

#### Window Features

![Window Features](/gallery/window_features.png)

### 设置

配置 Gallery 行为和偏好：

![设置](/gallery/settings.png)

### 实时代码查看器

查看和学习任何示例的源代码：

- 语法高亮
- 复制到剪贴板
- 在外部编辑器中打开

### 进程控制台

实时监控运行中的示例：

- stdout/stderr 捕获
- 进程管理（终止、重启）
- 多进程跟踪

### Chrome 扩展支持

在 AuroraView 中测试和开发 Chrome 扩展：

- 扩展安装
- 侧边栏支持
- Chrome API 兼容性测试

### 窗口特效演示

窗口特效的交互式演示：

- 点击穿透模式与交互区域
- 背景模糊（Blur、Acrylic、Mica）
- 实时配置

## 从源码运行

在 Windows 或 macOS 上可以使用已发布的 Python 包。示例列表和 AI 面板共用
[Web SDK](https://github.com/try-auroraview/auroraview-web-sdk) 的 React 接口。Linux 用户请在该仓运行 `vx just pack` 和
`vx just verify-pack`，使用固定的 Linux wheel。

```sh
vx git clone https://github.com/try-auroraview/auroraview-gallery.git
cd auroraview-gallery
vx just install
vx just build
vx just test-sdk
vx uv run --no-project --python 3.11 --with-requirements requirements.txt python main.py
```

## Gallery 架构

Gallery 使用以下技术构建：

- **前端**：React + TypeScript + Tailwind CSS
- **后端**：AuroraView Python API
- **打包**：auroraview-cli pack 系统

```
auroraview-gallery/
├── src/                 # React 前端
│   ├── components/      # UI 组件
│   ├── hooks/           # 自定义 React hooks
│   └── data/            # 示例定义
├── backend/             # Python 后端
│   ├── samples.py       # 示例管理
│   ├── extension_api.py # 扩展支持
│   └── process_api.py   # 进程管理
├── main.py              # 入口点
└── auroraview.pack.toml # Pack 配置
```

## 示例类别

### 基础示例

| 示例 | 描述 |
|------|------|
| Hello World | 最小 WebView 示例 |
| Load URL | 加载外部网站 |
| Load HTML | 加载内联 HTML 内容 |
| Transparent Window | 透明背景演示 |

### API 示例

| 示例 | 描述 |
|------|------|
| JS to Python | 从 JavaScript 调用 Python |
| Python to JS | 从 Python 执行 JavaScript |
| Event System | 双向事件通信 |
| Async Calls | 异步 API 模式 |

### UI 示例

| 示例 | 描述 |
|------|------|
| Custom Titlebar | 无边框窗口与自定义标题栏 |
| Context Menu | 自定义右键菜单 |
| System Tray | 系统托盘集成 |
| Multi-Window | 多窗口管理 |

### 高级示例

| 示例 | 描述 |
|------|------|
| File Dialog | 原生文件对话框 |
| Clipboard | 剪贴板操作 |
| Window Effects | 点击穿透和毛玻璃效果 |
| Child Windows | 父子窗口关系 |

## 贡献示例

要向 Gallery 添加新示例：

1. 在 Gallery 的 `examples/` 下添加示例，也可以设置 `AURORAVIEW_EXAMPLES_DIR` 指向本地示例目录。
2. 检查 `backend/samples.py` 的发现规则。
3. 在 Gallery 仓运行 `vx just test-source` 和 `vx just test-sdk`。
4. 在负责该示例的仓库提交 PR。

示例元数据格式：

```python
{
    "id": "my-sample",
    "name": "My Sample",
    "description": "此示例演示的功能描述",
    "category": "basic",  # basic, api, ui, dcc, advanced
    "tags": ["tag1", "tag2"],
    "file": "examples/my_sample.py",
}
```

## 键盘快捷键

| 快捷键 | 操作 |
|--------|------|
| `Ctrl+R` | 重新加载当前页面 |
| `Ctrl+Shift+I` | 打开开发者工具 |
| `Ctrl+Q` | 退出 Gallery |
| `Escape` | 关闭模态框/面板 |

## 故障排除

### Gallery 无法启动

1. 确保已安装 WebView2 Runtime（Windows）
2. 检查端口 5173 是否可用（开发模式）
3. 尝试使用 `--debug` 标志运行

### 示例运行失败

1. 检查 Python 路径配置
2. 验证示例文件存在
3. 查看进程控制台中的错误

### 扩展无法加载

1. 确保扩展 manifest 有效
2. 检查扩展权限
3. 安装扩展后重启 Gallery
