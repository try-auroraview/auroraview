# AI Agent 与 CDP 集成

[独立 MCP 仓库](https://github.com/try-auroraview/auroraview-mcp) 维护 Rust CDP 适配器与 Python 工具契约。
AI 提供商和运行时由 [auroraview-ai](https://github.com/try-auroraview/auroraview-ai) 维护。
旧版服务的配置可查阅[历史文档](https://github.com/try-auroraview/auroraview/blob/c3f4ba27/docs/zh/guide/ai-agent-cdp.md)。
以下示例需要已经运行的 CDP 端点。

## 与 browser-use 配合使用

[browser-use](https://github.com/browser-use/browser-use) 是一个 AI 驱动的浏览器自动化库，可以通过 CDP 连接到 AuroraView。

### 安装

```bash
pip install browser-use
```

### 配置

```python
from browser_use import Agent
from langchain_openai import ChatOpenAI

# 配置浏览器连接到 AuroraView 的 CDP
agent = Agent(
    task="与 AuroraView 应用交互",
    llm=ChatOpenAI(model="gpt-4o"),
    browser_config={
        "cdp_url": "http://127.0.0.1:9222",  # AuroraView CDP 端点
    }
)

async def main():
    result = await agent.run()
    print(result)
```

### 示例：自动化测试

```python
import asyncio
from browser_use import Agent, Browser
from browser_use.browser.browser import BrowserConfig
from langchain_openai import ChatOpenAI

async def test_auroraview_app():
    """使用 browser-use 测试 AuroraView 应用。"""
    
    # 连接到运行中的 AuroraView 实例
    browser = Browser(config=BrowserConfig(
        cdp_url="http://127.0.0.1:9222",
        headless=False,
    ))
    
    agent = Agent(
        task="""
        1. 点击 'Gallery' 按钮
        2. 找到并点击 'API Demo'
        3. 在输入框中填写 'Hello AuroraView'
        4. 点击提交按钮
        5. 验证输出区域显示响应
        """,
        llm=ChatOpenAI(model="gpt-4o"),
        browser=browser,
    )
    
    result = await agent.run()
    return result

asyncio.run(test_auroraview_app())
```

## 与 chrome-devtools MCP 配合使用

[chrome-devtools MCP 服务器](https://github.com/anthropics/anthropic-quickstarts/tree/main/mcp-chrome-devtools) 为 AI 助手提供直接的 CDP 访问。

### 配置

```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "vx",
      "args": [
        "npx@20",
        "chrome-devtools-mcp@latest",
        "--browser-url=http://127.0.0.1:9222"
      ]
    }
  }
}
```

### 与 AuroraView 配合使用

1. **启动启用 CDP 的 AuroraView 应用：**

```python
from auroraview import AuroraView

app = AuroraView(
    html="<h1>My App</h1>",
    debug=True,
    devtools_port=9222,
)
app.run()
```

2. **使用 chrome-devtools MCP 工具：**

```
# 可用工具
- navigate_page：导航到 URL
- take_screenshot：截取页面
- click：点击元素
- fill：填充表单输入
- evaluate_script：执行 JavaScript
- list_pages：列出可用页面
- take_snapshot：获取可访问性树
```

3. **AI 交互示例：**

```
用户：截取我在 9222 端口运行的 AuroraView 应用的截图

AI：我将连接到您的 AuroraView 实例并截图。

[使用 chrome-devtools MCP：]
1. list_pages - 查找 AuroraView 页面
2. select_page - 选择它
3. take_screenshot - 截取并返回图片
```

## 与 Playwright MCP 配合使用

[Playwright MCP](https://github.com/microsoft/playwright-mcp) 是微软官方的 MCP 服务器，使用 Playwright 提供浏览器自动化能力。

### 特性

- **快速且轻量** - 使用 Playwright 的可访问性树，而非基于像素的输入
- **对 LLM 友好** - 不需要视觉模型，完全基于结构化数据操作
- **确定性的工具应用** - 避免了基于截图方法中常见的歧义

### 配置

**基本配置：**

```json
{
  "mcpServers": {
    "playwright": {
      "command": "npx",
      "args": ["@playwright/mcp@latest"]
    }
  }
}
```

**连接到 AuroraView CDP 端点：**

```json
{
  "mcpServers": {
    "playwright": {
      "command": "npx",
      "args": [
        "@playwright/mcp@latest",
        "--cdp-endpoint=http://127.0.0.1:9222"
      ]
    }
  }
}
```

**使用配置文件：**

创建 `playwright-mcp-config.json`：

```json
{
  "browser": {
    "cdpEndpoint": "http://127.0.0.1:9222",
    "cdpTimeout": 30000
  },
  "capabilities": ["core"],
  "network": {
    "allowedOrigins": ["*"]
  }
}
```

然后使用：

```json
{
  "mcpServers": {
    "playwright": {
      "command": "npx",
      "args": [
        "@playwright/mcp@latest",
        "--config=playwright-mcp-config.json"
      ]
    }
  }
}
```

### 可用工具

| 工具 | 描述 |
|------|------|
| `browser_navigate` | 导航到 URL |
| `browser_click` | 点击元素 |
| `browser_type` | 在输入框中输入文本 |
| `browser_snapshot` | 获取页面可访问性快照 |
| `browser_evaluate` | 执行 JavaScript |
| `browser_tabs` | 管理浏览器标签页 |

### 使用示例

```
用户：导航到 Gallery 页面并点击 "Cookie Demo" 示例

AI：我将使用 Playwright 来导航和交互。

[使用 playwright MCP：]
1. browser_snapshot - 获取当前页面结构
2. browser_click - 点击 Gallery 链接
3. browser_snapshot - 获取更新后的结构
4. browser_click - 点击 Cookie Demo
```

## CDP API 参考

### 发现端点

```bash
# 获取浏览器版本信息
curl http://127.0.0.1:9222/json/version

# 列出所有页面/目标
curl http://127.0.0.1:9222/json/list

# 获取协议信息
curl http://127.0.0.1:9222/json/protocol
```

### WebSocket 连接

```javascript
// 连接到页面调试器
const ws = new WebSocket("ws://127.0.0.1:9222/devtools/page/<pageId>");

// 发送 CDP 命令
ws.send(JSON.stringify({
    id: 1,
    method: "Page.navigate",
    params: { url: "https://example.com" }
}));

// 接收响应
ws.onmessage = (event) => {
    const response = JSON.parse(event.data);
    console.log(response);
};
```

### 支持的 CDP 域

| 域 | 描述 | 关键方法 |
|----|------|----------|
| **Page** | 页面导航和生命周期 | `navigate`, `reload`, `captureScreenshot` |
| **Runtime** | JavaScript 执行 | `evaluate`, `callFunctionOn` |
| **DOM** | DOM 检查和操作 | `getDocument`, `querySelector`, `setNodeValue` |
| **Network** | 网络监控 | `enable`, `setRequestInterception` |
| **Console** | 控制台消息处理 | `enable`, `clearMessages` |
| **Input** | 输入事件模拟 | `dispatchMouseEvent`, `dispatchKeyEvent` |
| **Accessibility** | 可访问性树 | `getFullAXTree`, `queryAXTree` |

## 宿主集成

接入面板与 Agent 时，请参考[共享工具契约](./dcc-mcp.md)。场景读写与主线程调度由各宿主适配器负责。

## 调试技巧

### 1. 验证 CDP 是否运行

```bash
# 检查 CDP 是否可用
curl -s http://127.0.0.1:9222/json/version | jq

# 预期输出：
{
  "Browser": "Chrome/xxx.x.xxxx.xxx",
  "Protocol-Version": "1.3",
  "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/browser/..."
}
```

### 2. 监控 CDP 流量

```python
import asyncio
import websockets
import json

async def monitor_cdp():
    uri = "ws://127.0.0.1:9222/devtools/page/<pageId>"
    async with websockets.connect(uri) as ws:
        # 启用控制台
        await ws.send(json.dumps({
            "id": 1,
            "method": "Console.enable"
        }))
        
        # 监听事件
        while True:
            msg = await ws.recv()
            print(json.loads(msg))

asyncio.run(monitor_cdp())
```

### 3. 使用 Chrome DevTools

在 Chrome 浏览器中打开 `chrome://inspect`，连接到您的 AuroraView 实例以获得完整的 DevTools 访问。

### 4. 常见问题

| 问题 | 解决方案 |
|------|----------|
| CDP 连接被拒绝 | 确保 `debug=True` 且端口正确 |
| 找不到页面 | 等待 WebView 完全加载 |
| 权限被拒绝 | 检查防火墙设置 |
| WebSocket 关闭 | 检查端口冲突 |

## 安全注意事项

1. **CDP 默认不安全** - 仅在开发环境或受信任的环境中启用
2. **使用身份验证** - 考虑为生产环境添加基于令牌的认证
3. **限制暴露的 API** - 仅暴露必要的后端方法
4. **网络隔离** - 将 CDP 仅绑定到 localhost

```python
# 安全配置
app = AuroraView(
    debug=os.getenv("DEBUG", "false").lower() == "true",
    devtools_port=9222,
    devtools_host="127.0.0.1",  # 仅 localhost
)
```

## 下一步

- [RFC 0008：AI Agent 集成](/rfcs/0008-ai-agent-integration) - 完整规范
- [RFC 0001：MCP 服务器](/rfcs/0001-auroraview-mcp-server) - MCP 实现细节
- [Headless 测试指南](/guide/headless-testing) - 无界面自动化测试
- [Gallery 示例](/guide/gallery) - 交互式演示
