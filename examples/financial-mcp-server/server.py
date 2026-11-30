#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""A-Share Financial Report MCP Server (Streamable HTTP).

Powered by AkShare, designed to pair with WAKA + financial-a2a-agent:
- MCP fetches real, structured A-share financial statements & ratios.
- A2A agent performs deep financial & risk analysis on the fetched data.
"""

import logging
import os
import re
from typing import Literal

import akshare as ak
import pandas as pd
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("financial-mcp-server")

HOST = os.getenv("MCP_HOST", "0.0.0.0")
PORT = int(os.getenv("MCP_PORT", "8098"))

mcp = FastMCP(
    name="A股财报数据 MCP",
    instructions=(
        "提供中国 A 股上市公司代码查询、财务摘要指标、利润表、资产负债表和现金流量表查询。"
        "建议先通过 search_stock_code 获取 6 位股票代码，再查询具体财务报表数据。"
    ),
    host=HOST,
    port=PORT,
    streamable_http_path="/mcp",
    stateless_http=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=False,
    ),
)


def _normalize_symbol(symbol: str) -> str:
    """Extract 6-digit A-share stock code from inputs like '600519', 'SH600519', '600519.SH'."""
    match = re.search(r"(\d{6})", symbol.strip())
    if not match:
        raise ValueError(f"无效的 A 股股票代码: {symbol}，请提供 6 位数字代码（如 600519）")
    return match.group(1)


def _to_sina_symbol(code: str) -> str:
    """Convert 6-digit A-share code to Sina format (sh600519 / sz000001 / bj830799)."""
    if code.startswith(("6", "9")):
        return f"sh{code}"
    if code.startswith(("4", "8")):
        return f"bj{code}"
    return f"sz{code}"


def _df_to_markdown(df: pd.DataFrame, max_rows: int = 8) -> str:
    """Format DataFrame cleanly as Markdown without overflowing LLM context."""
    if df is None or df.empty:
        return "（无数据）"
    trimmed = df.head(max_rows).fillna("-")
    return trimmed.to_markdown(index=False)


@mcp.tool()
def search_stock_code(keyword: str) -> str:
    """根据公司简称或代码关键词搜索 A 股 6 位股票代码。

    Args:
        keyword: 公司名称关键词或代码片段，例如 "贵州茅台"、"宁德时代"、"600519"
    """
    kw = keyword.strip()
    if not kw:
        return "请提供公司名称或代码关键词。"

    df = ak.stock_info_a_code_name()
    matched = df[
        df["name"].astype(str).str.contains(kw, case=False, na=False)
        | df["code"].astype(str).str.contains(kw, case=False, na=False)
    ]
    if matched.empty:
        return f"未找到匹配 '{kw}' 的 A 股上市公司。"
    return _df_to_markdown(matched[["code", "name"]], max_rows=10)


@mcp.tool()
def get_financial_abstract(symbol: str, periods: int = 6) -> str:
    """获取 A 股上市公司最新多期核心财务摘要指标（营收、归母净利润、扣非净利润、毛利率、净利率、ROE、资产负债率等）。

    Args:
        symbol: 6 位 A 股股票代码，如 "600519"、"300750"
        periods: 返回最近几期报告期数据，默认 6 期，最多 12 期
    """
    code = _normalize_symbol(symbol)
    periods = max(1, min(periods, 12))

    df = ak.stock_financial_abstract(symbol=code)
    if df is None or df.empty:
        return f"未查询到 {code} 的财务摘要数据。"

    # stock_financial_abstract returns columns: ['选项', '指标', '<date1>', '<date2>', ...]
    date_cols = [c for c in df.columns if c not in ("选项", "指标")]
    keep_cols = ["选项", "指标"] + date_cols[:periods]
    subset = df[keep_cols]

    key_metrics = [
        "营业总收入",
        "归母净利润",
        "扣非净利润",
        "销售毛利率",
        "销售净利率",
        "净资产收益率(ROE)",
        "资产负债率",
        "经营现金流量净额",
        "基本每股收益",
    ]
    filtered = subset[subset["指标"].isin(key_metrics)]
    if filtered.empty:
        filtered = subset.head(20)

    return f"### {code} 核心财务摘要（最近 {min(periods, len(date_cols))} 期）\n\n" + _df_to_markdown(
        filtered, max_rows=25
    )


@mcp.tool()
def get_financial_statement(
    symbol: str,
    statement_type: Literal["利润表", "资产负债表", "现金流量表"] = "利润表",
    periods: int = 4,
) -> str:
    """获取 A 股上市公司三大财务报表（利润表 / 资产负债表 / 现金流量表）明细。

    Args:
        symbol: 6 位 A 股股票代码，如 "600519"
        statement_type: 报表类型，可选 "利润表"、"资产负债表"、"现金流量表"
        periods: 返回最近几期报告期数据，默认 4 期，最多 8 期
    """
    code = _normalize_symbol(symbol)
    periods = max(1, min(periods, 8))
    sina_symbol = _to_sina_symbol(code)

    df = ak.stock_financial_report_sina(symbol=sina_symbol, indicator=statement_type)
    if df is None or df.empty:
        return f"未查询到 {code} 的{statement_type}数据。"

    # Keep the most informative columns (up to 14 columns) to keep token usage reasonable
    trimmed = df.head(periods)
    if len(trimmed.columns) > 14:
        trimmed = trimmed.iloc[:, :14]

    return f"### {code} {statement_type}（最近 {len(trimmed)} 期，核心科目）\n\n" + _df_to_markdown(
        trimmed, max_rows=periods
    )


if __name__ == "__main__":
    logger.info("启动 A 股财报数据 MCP Server: http://%s:%s/mcp", HOST, PORT)
    mcp.run(transport="streamable-http")
