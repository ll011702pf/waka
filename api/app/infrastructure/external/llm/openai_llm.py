#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
@Time    : 2025/5/17 17:21
@Author  : thezehui@gmail.com
@File    : openai_llm.py
"""
import logging
from typing import List, Dict, Any

from openai import AsyncOpenAI

from app.application.errors.exceptions import ServerRequestsError
from app.domain.external.llm import LLM
from app.domain.models.app_config import LLMConfig

logger = logging.getLogger(__name__)


class OpenAILLM(LLM):
    """基于OpenAI SDK/兼容OpenAI格式的LLM调用类"""

    def __init__(self, llm_config: LLMConfig, **kwargs) -> None:
        """构造函数，完成异步OpenAI客户端的创建和参数初始化"""
        # 1.初始化异步客户端
        self._client = AsyncOpenAI(
            base_url=str(llm_config.base_url),
            api_key=llm_config.api_key,
            **kwargs,
        )

        # 2.完成其他参数的存储
        self._model_name = llm_config.model_name
        self._temperature = llm_config.temperature
        self._max_tokens = llm_config.max_tokens
        self._timeout = 3600

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def temperature(self) -> float:
        return self._temperature

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    async def invoke(
            self,
            messages: List[Dict[str, Any]],
            tools: List[Dict[str, Any]] = None,
            response_format: Dict[str, Any] = None,
            tool_choice: str = None,
    ) -> Dict[str, Any]:
        """使用异步OpenAI客户端发起块响应（该步骤可以切换成流式响应）"""
        try:
            # 1.组装通用请求参数，避免将None序列化为null导致严格校验的网关报400
            request_kwargs: Dict[str, Any] = {
                "model": self._model_name,
                "temperature": self._temperature,
                "max_tokens": self._max_tokens,
                "messages": messages,
                "timeout": self._timeout,
            }

            # 2.检测是否传递了工具列表
            if tools:
                logger.info(f"调用OpenAI客户端向LLM发起请求并携带工具信息: {self._model_name}")
                request_kwargs["tools"] = tools
                request_kwargs["tool_choice"] = tool_choice or "auto"
                request_kwargs["parallel_tool_calls"] = False  # 关闭并行工具调用(deepseek没有这个参数的)
                # 仅在明确禁用工具调用(tool_choice="none")时传response_format，避免部分模型开启json_object后不触发原生tool_calls
                if response_format is not None and tool_choice == "none":
                    request_kwargs["response_format"] = response_format
            else:
                logger.info(f"调用OpenAI客户端向LLM发起请求未携带: {self._model_name}")
                if response_format is not None:
                    request_kwargs["response_format"] = response_format

            response = await self._client.chat.completions.create(**request_kwargs)

            # 3.处理响应数据并返回（附带_usage供Agent记录Token与缓存命中）
            logger.info(f"OpenAI客户端返回内容: {response.model_dump()}")
            message_dict = response.choices[0].message.model_dump()
            if response.usage:
                usage_dict = response.usage.model_dump()
                prompt_details = usage_dict.get("prompt_tokens_details") or {}
                cached_tokens = (
                    prompt_details.get("cached_tokens")
                    or usage_dict.get("prompt_cache_hit_tokens")
                    or 0
                )
                message_dict["_usage"] = {
                    "model": response.model or self._model_name,
                    "prompt_tokens": usage_dict.get("prompt_tokens") or 0,
                    "completion_tokens": usage_dict.get("completion_tokens") or 0,
                    "total_tokens": usage_dict.get("total_tokens") or 0,
                    "cached_tokens": cached_tokens,
                }
            return message_dict
        except Exception as e:
            logger.error(f"调用OpenAI客户端发生错误: {str(e)}")
            raise ServerRequestsError(f"调用OpenAI客户端向LLM发起请求出错: {str(e)}")


if __name__ == "__main__":
    import asyncio


    async def main():
        llm = OpenAILLM(LLMConfig(
            base_url="https://api.deepseek.com",
            api_key="",
            model_name="deepseek-chat",
        ))
        response = await llm.invoke([{"role": "user", "content": "Hi"}])
        print(response)


    asyncio.run(main())
