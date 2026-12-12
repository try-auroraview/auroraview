# AI Agent & CDP Integration

The [MCP integration guide](../mcp/index.md) maps Python tools and CDP operations
to the independent [MCP adapter](https://github.com/try-auroraview/auroraview-mcp).
Use [auroraview-ai](https://github.com/try-auroraview/auroraview-ai) for AI providers.
See the [former server guide](https://github.com/try-auroraview/auroraview/blob/c3f4ba27/docs/guide/ai-agent-cdp.md)
for historical configurations. The examples below concern an existing CDP endpoint.

## Using with browser-use

[browser-use](https://github.com/browser-use/browser-use) is an AI-powered browser automation library that can connect to AuroraView via CDP.

### Installation

```bash
pip install browser-use
```

### Configuration

```python
from browser_use import Agent
from langchain_openai import ChatOpenAI

# Configure browser to connect to AuroraView's CDP
agent = Agent(
    task="Interact with the AuroraView application",
    llm=ChatOpenAI(model="gpt-4o"),
    browser_config={
        "cdp_url": "http://127.0.0.1:9222",  # AuroraView CDP endpoint
    }
)

async def main():
    result = await agent.run()
    print(result)
```

### Example: Automated Testing

```python
import asyncio
from browser_use import Agent, Browser
from browser_use.browser.browser import BrowserConfig
from langchain_openai import ChatOpenAI

async def test_auroraview_app():
    """Test AuroraView application using browser-use."""
    
    # Connect to running AuroraView instance
    browser = Browser(config=BrowserConfig(
        cdp_url="http://127.0.0.1:9222",
        headless=False,
    ))
    
    agent = Agent(
        task="""
        1. Click on the 'Gallery' button
        2. Find and click on 'API Demo'
        3. Fill the input with 'Hello AuroraView'
        4. Click the submit button
        5. Verify the response shows in the output area
        """,
        llm=ChatOpenAI(model="gpt-4o"),
        browser=browser,
    )
    
    result = await agent.run()
    return result

asyncio.run(test_auroraview_app())
```

## Using with chrome-devtools MCP

The [chrome-devtools MCP server](https://github.com/anthropics/anthropic-quickstarts/tree/main/mcp-chrome-devtools) provides direct CDP access for AI assistants.

### Configuration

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

### Usage with AuroraView

1. **Start your AuroraView application with CDP enabled:**

```python
from auroraview import AuroraView

app = AuroraView(
    html="<h1>My App</h1>",
    debug=True,
    devtools_port=9222,
)
app.run()
```

2. **Use chrome-devtools MCP tools:**

```
# Available tools
- navigate_page: Navigate to a URL
- take_screenshot: Capture the page
- click: Click on elements
- fill: Fill form inputs
- evaluate_script: Execute JavaScript
- list_pages: List available pages
- take_snapshot: Get accessibility tree
```

3. **Example AI interaction:**

```
User: Take a screenshot of my AuroraView app running on port 9222

AI: I'll connect to your AuroraView instance and take a screenshot.

[Uses chrome-devtools MCP to:]
1. list_pages - Find the AuroraView page
2. select_page - Select it
3. take_screenshot - Capture and return the image
```

## Using with Playwright MCP

[Playwright MCP](https://github.com/microsoft/playwright-mcp) is Microsoft's official MCP server that provides browser automation capabilities using Playwright.

### Features

- **Fast and lightweight** - Uses Playwright's accessibility tree instead of pixel-based input
- **LLM-friendly** - No vision models needed, operates purely on structured data
- **Deterministic tool application** - Avoids ambiguity common in screenshot-based approaches

### Configuration

**Basic configuration:**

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

**Connect to AuroraView CDP endpoint:**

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

**With configuration file:**

Create `playwright-mcp-config.json`:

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

Then use:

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

### Available Tools

| Tool | Description |
|------|-------------|
| `browser_navigate` | Navigate to a URL |
| `browser_click` | Click on an element |
| `browser_type` | Type text into inputs |
| `browser_snapshot` | Get page accessibility snapshot |
| `browser_evaluate` | Execute JavaScript |
| `browser_tabs` | Manage browser tabs |

### Example Usage

```
User: Navigate to the Gallery page and click on the "Cookie Demo" sample

AI: I'll use Playwright to navigate and interact with the page.

[Uses playwright MCP to:]
1. browser_snapshot - Get current page structure
2. browser_click - Click on Gallery link
3. browser_snapshot - Get updated structure
4. browser_click - Click on Cookie Demo
```

## CDP API Reference

### Discovery Endpoints

```bash
# Get browser version info
curl http://127.0.0.1:9222/json/version

# List all pages/targets
curl http://127.0.0.1:9222/json/list

# Get protocol info
curl http://127.0.0.1:9222/json/protocol
```

### WebSocket Connection

```javascript
// Connect to page debugger
const ws = new WebSocket("ws://127.0.0.1:9222/devtools/page/<pageId>");

// Send CDP command
ws.send(JSON.stringify({
    id: 1,
    method: "Page.navigate",
    params: { url: "https://example.com" }
}));

// Receive response
ws.onmessage = (event) => {
    const response = JSON.parse(event.data);
    console.log(response);
};
```

### Supported CDP Domains

| Domain | Description | Key Methods |
|--------|-------------|-------------|
| **Page** | Page navigation & lifecycle | `navigate`, `reload`, `captureScreenshot` |
| **Runtime** | JavaScript execution | `evaluate`, `callFunctionOn` |
| **DOM** | DOM inspection & manipulation | `getDocument`, `querySelector`, `setNodeValue` |
| **Network** | Network monitoring | `enable`, `setRequestInterception` |
| **Console** | Console message handling | `enable`, `clearMessages` |
| **Input** | Input event simulation | `dispatchMouseEvent`, `dispatchKeyEvent` |
| **Accessibility** | Accessibility tree | `getFullAXTree`, `queryAXTree` |

## Host integration

The [shared tool contract](./dcc-mcp.md) keeps scheduling and scene access
in the host adapter. Review [host ownership](../design/ecosystem-migration.md)
before selecting a renderer or a dispatcher.

## Debugging Tips

### 1. Verify CDP is Running

```bash
# Check if CDP is available
curl -s http://127.0.0.1:9222/json/version | jq

# Expected output:
{
  "Browser": "Chrome/xxx.x.xxxx.xxx",
  "Protocol-Version": "1.3",
  "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/browser/..."
}
```

### 2. Monitor CDP Traffic

```python
import asyncio
import websockets
import json

async def monitor_cdp():
    uri = "ws://127.0.0.1:9222/devtools/page/<pageId>"
    async with websockets.connect(uri) as ws:
        # Enable console
        await ws.send(json.dumps({
            "id": 1,
            "method": "Console.enable"
        }))
        
        # Listen for events
        while True:
            msg = await ws.recv()
            print(json.loads(msg))

asyncio.run(monitor_cdp())
```

### 3. Use Chrome DevTools

Open `chrome://inspect` in Chrome browser and connect to your AuroraView instance for full DevTools access.

### 4. Common Issues

| Issue | Solution |
|-------|----------|
| CDP connection refused | Ensure `debug=True` and correct port |
| Page not found | Wait for WebView to fully load |
| Permission denied | Check firewall settings |
| WebSocket closed | Check for port conflicts |

## Security Considerations

1. **CDP is not secured by default** - Only enable in development or trusted environments
2. **Use authentication** - Consider adding token-based auth for production
3. **Limit exposed APIs** - Only expose necessary backend methods
4. **Network isolation** - Bind CDP to localhost only

```python
# Secure configuration
app = AuroraView(
    debug=os.getenv("DEBUG", "false").lower() == "true",
    devtools_port=9222,
    devtools_host="127.0.0.1",  # Only localhost
)
```

## Next Steps

- [RFC 0008: AI Agent Integration](/rfcs/0008-ai-agent-integration) - Full specification
- [RFC 0001: MCP Server](/rfcs/0001-auroraview-mcp-server) - MCP implementation details
- [Headless Testing Guide](/guide/headless-testing) - Automated testing without UI
- [Gallery Examples](/guide/gallery) - Interactive demos
