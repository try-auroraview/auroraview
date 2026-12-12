# AuroraView MCP integration

Choose the interface by the operation you need.

| Operation | Owner | Entry point |
| --- | --- | --- |
| Inspect an existing panel | Core | `auroraview.dcc_mcp.AuroraViewAdapter` |
| Share a host operation with a panel and an agent | [MCP contracts](https://github.com/try-auroraview/auroraview-mcp) | `auroraview_mcp.Tool` and `ToolSet` |
| Connect a Rust client to a running CDP endpoint | [CDP adapter](https://github.com/try-auroraview/auroraview-mcp/tree/main/src/adapter) | `CdpAdapterConfig` and `CdpAuroraViewAdapter` |
| Serve tools and manage discovery | [DCC-MCP Core](https://github.com/loonghao/dcc-mcp-core) | The host's service or gateway |

Core no longer ships a standalone `McpServer`. The former Python server examples
and AG-UI endpoint belong to the [historical implementation](https://github.com/try-auroraview/auroraview/blob/c3f4ba27/docs/mcp/index.md).
The `auroraview_dcc_mcp` compatibility import and the native Core
`auroraview.dcc_mcp` panel adapter have different responsibilities.

## Share an existing service

Follow the [shared tool guide](../guide/dcc-mcp.md) to declare schemas and
attach a tool set. Keep scene access on the host's execution thread. Dispose
the subscriptions owned by the panel when it closes and leave any borrowed
service running. See [view routing](./view-service-lifecycle.md) for invalidation.

## Verify the adapter

Run these commands in the independent MCP checkout.

~~~sh
vx just test-offline
vx just test-integration
vx cargo test --locked --all-targets
~~~

The CDP adapter advertises snapshot support. Check the host's actual capabilities
before invoking a tool. Gateway startup and diagnostics skills are tracked in
[Core #364](https://github.com/try-auroraview/auroraview/issues/364).
