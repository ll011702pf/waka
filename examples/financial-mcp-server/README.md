# A股财报数据 MCP Server（AkShare）

基于 `AkShare` 封装的免费 A 股财报数据 MCP 服务（`streamable-http` 协议），可直接接入 **WAKA**，配合 [financial-a2a-agent](../financial-a2a-agent/README.md) 实现 **“MCP 拉取真实三大表 + A2A 专业深度分析”**。

## 1. 安装依赖并启动

```bash
cd /Users/waka/Downloads/源码/imooc-mas/waka/examples/financial-mcp-server
uv sync
uv run python server.py
```

默认监听：`http://0.0.0.0:8098/mcp`

## 2. 在 WAKA 中接入

打开 WAKA 前端 **设置 → MCP 服务器 → 添加服务器**（或写入 `api/config.yaml`）：

- **名称**：`a-share-finance`
- **传输协议**：`streamable_http`
- **URL**：`http://host.docker.internal:8098/mcp`（WAKA 跑在本地 Docker 时填此地址）

## 3. 提供的工具

1. `search_stock_code(keyword)`：根据公司名称或代码查 A 股 6 位股票代码
2. `get_financial_abstract(symbol, periods)`：获取多期核心财务摘要（营收、归母/扣非净利润、毛利率、净利率、ROE、资产负债率、经营现金流净额等）
3. `get_financial_statement(symbol, statement_type, periods)`：获取利润表、资产负债表或现金流量表明细
