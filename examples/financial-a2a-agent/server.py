#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lightweight Chinese Financial Report Analysis A2A Agent Server.

Compatible with WAKA's A2AClientManager:
- Discovery: GET /.well-known/agent-card.json
- Invocation: POST /a2a (JSON-RPC 2.0 method="message/send")
"""

import logging
import os
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import uvicorn
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("financial-a2a-agent")

DEFAULT_SYSTEM_PROMPT = """你是一位资深的中文财报分析专家（熟悉 A 股、港股、美股会计准则与三大财务报表分析）。
当主控 Agent（如 WAKA）向你委派财报分析子任务时，请严格遵循以下规范输出结构化分析报告：

1. **核心结论**：用 2-3 句话给出这家公司当期财务表现的整体定性判断。
2. **三大表与关键指标拆解**：
   - 盈利能力：营收增速、归母净利润增速、扣非净利润、毛利率、净利率、ROE（净资产收益率）。
   - 营运与资产质量：应收账款/存货变化、资产负债率、流动比率/速动比率、有息负债压力。
   - 现金流质量：经营活动现金流净额（OCF）、OCF / 净利润比率（判断“利润含金量”）、自由现金流趋势。
3. **风险排查清单**：重点关注增收不增利、应收账款增速远超营收、存货减值、商誉占比过高、大额资本开支或短债长投等信号。
4. **数据严谨性纪律**：
   - 如果输入中给出了具体财务数据，请直接基于数据进行精确计算和对比；
   - 如果用户只给了公司名或部分数据、缺少完整财报明细，请明确指出缺失哪些科目/年份，并基于已有信息给出分析框架与核查要点，**严禁编造具体财务数字**。

请使用清晰、专业、可直接呈现给决策者或面试官的 Markdown 格式输出。"""


def load_llm_config() -> Dict[str, Any]:
    """Load LLM config from environment variables, falling back to WAKA api/config.yaml."""
    base_url = os.getenv("LLM_BASE_URL", "").strip()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    model_name = os.getenv("LLM_MODEL", "").strip()

    if base_url and api_key and model_name:
        return {
            "base_url": base_url.rstrip("/"),
            "api_key": api_key,
            "model_name": model_name,
        }

    for config_path in (
        Path("/app/config.yaml"),
        Path(__file__).resolve().parents[2] / "api" / "config.yaml",
    ):
        if config_path.exists():
            with config_path.open("r", encoding="utf-8") as f:
                raw = yaml.safe_load(f) or {}
            llm_cfg = raw.get("llm_config", {})
            return {
                "base_url": (base_url or str(llm_cfg.get("base_url", ""))).rstrip("/"),
                "api_key": api_key or str(llm_cfg.get("api_key", "")),
                "model_name": model_name or str(llm_cfg.get("model_name", "")),
            }

    raise RuntimeError(
        "LLM config not found. Set LLM_BASE_URL, LLM_API_KEY, LLM_MODEL "
        "or ensure api/config.yaml exists."
    )


def extract_query_from_params(params: Dict[str, Any]) -> str:
    """Extract user text query from A2A JSON-RPC message/send params."""
    message = params.get("message") or {}
    parts: List[Dict[str, Any]] = message.get("parts") or []
    texts: List[str] = []
    for part in parts:
        if isinstance(part, dict):
            kind = part.get("kind") or part.get("type")
            if kind == "text" and part.get("text"):
                texts.append(str(part["text"]))
    return "\n".join(texts).strip()


async def call_llm(query: str) -> str:
    """Invoke the configured OpenAI-compatible chat completions endpoint."""
    cfg = load_llm_config()
    endpoint = f"{cfg['base_url']}/chat/completions"
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": cfg["model_name"],
        "temperature": 0.3,
        "max_tokens": 4096,
        "messages": [
            {"role": "system", "content": DEFAULT_SYSTEM_PROMPT},
            {"role": "user", "content": query},
        ],
    }

    async with httpx.AsyncClient(timeout=180.0) as client:
        resp = await client.post(endpoint, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    choices = data.get("choices") or []
    if not choices:
        raise ValueError(f"LLM returned empty choices: {data}")
    return choices[0].get("message", {}).get("content", "").strip()


app = FastAPI(title="Chinese Financial Report Analysis A2A Agent", version="1.0.0")


@app.get("/health")
async def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/.well-known/agent-card.json")
async def get_agent_card(request: Request) -> Dict[str, Any]:
    """Return A2A AgentCard matching the caller-reachable base URL."""
    base_url = os.getenv("A2A_PUBLIC_BASE_URL", "").strip().rstrip("/")
    if not base_url:
        base_url = str(request.base_url).rstrip("/")

    return {
        "name": "中文财报分析专家 Agent",
        "description": (
            "专注于A股/港股/美股上市公司财报解读的远程A2A智能体。"
            "擅长利润表/资产负债表/现金流量表三大表拆解、盈利与偿债指标计算、"
            "利润含金量评估及财务造假/经营风险排查。"
        ),
        "url": f"{base_url}/a2a",
        "version": "1.0.0",
        "protocolVersion": "0.2.5",
        "capabilities": {
            "streaming": False,
            "pushNotifications": False,
        },
        "defaultInputModes": ["text"],
        "defaultOutputModes": ["text"],
        "skills": [
            {
                "id": "financial-three-statements",
                "name": "三大财务报表联合分析",
                "description": "对营收、归母/扣非净利润、资产负债结构与经营现金流进行系统性拆解。",
                "tags": ["财报", "三大表", "A股", "财务分析"],
                "examples": [
                    "分析某公司2025年营收增长20%但经营现金流为负的原因及风险",
                ],
            },
            {
                "id": "financial-ratios-dupont",
                "name": "核心财务比率与杜邦拆解",
                "description": "计算毛利率、净利率、ROE、资产负债率、现金流净现比等核心指标并解释变化驱动因素。",
                "tags": ["ROE", "毛利率", "杜邦分析", "净现比"],
                "examples": [
                    "根据给定营收、毛利、净利和净资产数据计算毛利率、净利率和ROE并做杜邦拆解",
                ],
            },
            {
                "id": "financial-risk-screening",
                "name": "财务风险与异常信号排查",
                "description": "识别应收账款异常、存货积压、商誉减值隐患、短债长投等潜在财务风险。",
                "tags": ["风险排查", "排雷", "现金流"],
                "examples": [
                    "排查高应收账款和高存货背景下的回款与减值风险",
                ],
            },
        ],
    }


@app.post("/a2a")
@app.post("/")
async def handle_a2a_jsonrpc(request: Request) -> JSONResponse:
    """Handle A2A JSON-RPC 2.0 requests (message/send)."""
    body: Dict[str, Any] = await request.json()
    req_id: Optional[str] = body.get("id")
    method: str = body.get("method", "")
    params: Dict[str, Any] = body.get("params") or {}

    if method != "message/send":
        return JSONResponse(
            status_code=400,
            content={
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32601,
                    "message": f"Unsupported method: {method}. Only 'message/send' is supported.",
                },
            },
        )

    query = extract_query_from_params(params)
    if not query:
        return JSONResponse(
            status_code=400,
            content={
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32602,
                    "message": "Missing text content in params.message.parts",
                },
            },
        )

    logger.info("收到财报分析 A2A 任务: %s", query[:120].replace("\n", " "))
    try:
        analysis_text = await call_llm(query)
    except Exception as e:
        logger.exception("财报分析 A2A 执行失败")
        return JSONResponse(
            status_code=500,
            content={
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32000,
                    "message": f"Financial analysis failed: {str(e)}",
                },
            },
        )

    return JSONResponse(
        content={
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "kind": "message",
                "messageId": str(uuid.uuid4()),
                "role": "agent",
                "parts": [
                    {
                        "kind": "text",
                        "text": analysis_text,
                    }
                ],
            },
        }
    )


if __name__ == "__main__":
    host = os.getenv("A2A_HOST", "0.0.0.0")
    port = int(os.getenv("A2A_PORT", "8099"))
    logger.info("启动中文财报分析 A2A Agent: http://%s:%s", host, port)
    uvicorn.run(app, host=host, port=port)
