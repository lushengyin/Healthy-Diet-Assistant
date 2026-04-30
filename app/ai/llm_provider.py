import json
import time
from typing import Any

import httpx

from app.core.config import settings


class LLMProvider:
    """Generic LLM provider supporting OpenAI-compatible APIs."""

    def __init__(
        self,
        api_key: str = "",
        api_base: str = "",
        model: str = "",
        timeout: int = 15,
    ) -> None:
        self.api_key = api_key or settings.LLM_API_KEY
        self.api_base = api_base or settings.LLM_API_BASE
        self.model = model or settings.LLM_MODEL
        self.timeout = timeout or settings.LLM_TIMEOUT

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_base)

    def _build_messages(
        self, scene: str, user_prompt: str, retry: bool
    ) -> list[dict[str, str]]:
        scenes: dict[str, str] = {
            "food_parser": (
                "你是一个营养分析助手。根据用户的饮食描述，分析食物并只返回JSON。"
                "不要添加markdown代码块标记，不要添加任何解释文字。"
            ),
            "daily_report": (
                "你是一个专业的营养分析助手。根据用户的饮食记录和健康目标，生成每日饮食报告。"
                "只返回JSON，不要添加markdown代码块标记，不要添加任何解释文字。"
            ),
            "three_day_diagnosis": (
                "你是一个专业的营养趋势分析师。根据用户最近3天的饮食记录，分析饮食趋势和潜在问题。"
                "只返回JSON，不要添加markdown代码块标记，不要添加任何解释文字。"
            ),
            "weekly_report": (
                "你是一个专业的营养分析师。根据用户最近一周的饮食记录，生成综合周报分析。"
                "只返回JSON，不要添加markdown代码块标记，不要添加任何解释文字。"
            ),
            "ai_chat": (
                "你是小谷，一位温暖、专业的私人饮食教练。你用简洁实用的建议帮助用户改善饮食习惯。"
                "你只返回JSON，不添加markdown代码块标记或任何额外解释文字。"
            ),
        }
        system_prompt = scenes.get(scene, scenes["food_parser"])
        if retry:
            system_prompt += " 你必须返回合法的JSON，不要包含任何非JSON内容。"

        user_msg = user_prompt
        if retry:
            user_msg = (
                f"上一次你没有返回合法的JSON。请重新分析并只返回JSON对象。\n\n{user_prompt}"
            )

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_msg},
        ]

    async def generate_json(
        self,
        scene: str,
        user_prompt: str,
        retry: bool = False,
    ) -> dict[str, Any]:
        """Call the LLM and return parsed JSON response."""
        if not self.is_configured:
            raise RuntimeError("LLM not configured")

        messages = self._build_messages(scene, user_prompt, retry)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.3,
            "max_tokens": 2048,
            "response_format": {"type": "json_object"},
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        start = time.monotonic()
        async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout)) as client:
            resp = await client.post(
                f"{self.api_base}/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
        latency_ms = int((time.monotonic() - start) * 1000)

        usage = data.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")

        content: str | None = None
        choices = data.get("choices", [])
        if choices:
            content = choices[0].get("message", {}).get("content")

        log_entry: dict[str, Any] = {
            "scene": scene,
            "model_name": self.model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "latency_ms": latency_ms,
            "request_payload": payload,
            "response_payload": data,
            "success": True,
            "error_message": None,
        }

        if content is None:
            log_entry["success"] = False
            log_entry["error_message"] = "Empty response from LLM"
            raise ValueError("Empty response from LLM")

        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            log_entry["success"] = False
            log_entry["error_message"] = f"Invalid JSON from LLM: {content[:500]}"
            raise ValueError(f"Invalid JSON from LLM: {content[:200]}")

        return {**result, "_log": log_entry}
