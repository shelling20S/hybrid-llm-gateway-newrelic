import asyncio
import logging
import os
import time
from typing import Literal, TypedDict

import newrelic.agent
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="hybrid-llm-gateway")

Provider = Literal["local", "cloud"]

# 検証用の概算単価（100万トークンあたり USD）
COST_PER_1M_TOKENS: dict[str, dict[str, float]] = {
    "local": {"input": 0.0, "output": 0.0},
    "cloud": {"input": 0.10, "output": 0.40},
}

# スタブ実装時の擬似レイテンシ基準値（秒）
SIMULATED_BASE_LATENCY_SEC: dict[Provider, float] = {
    "local": 0.05,
    "cloud": 0.18,
}

LOCAL_MODEL = "qwen2.5:7b"
CLOUD_MODEL = "gemini-2.5-flash"
PROMPT_LENGTH_THRESHOLD = 200


class ChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=20_000)
    force_cloud: bool = False


class ChatResponse(BaseModel):
    provider: Provider
    model: str
    cost_usd: float
    response: str


class BackendResult(TypedDict):
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float


def _should_simulate_latency() -> bool:
    return os.environ.get("SIMULATE_LATENCY", "true").lower() not in {"0", "false", "no"}


def estimate_input_tokens(prompt: str) -> int:
    """ASCII は約4文字=1トークン、非ASCII（日本語等）は約1文字=1トークンとして概算する。"""
    ascii_chars = sum(1 for ch in prompt if ch.isascii())
    non_ascii_chars = len(prompt) - ascii_chars
    return max(1, ascii_chars // 4 + non_ascii_chars)


def estimate_cost(provider: str, input_tokens: int, output_tokens: int) -> float:
    rates = COST_PER_1M_TOKENS.get(provider, COST_PER_1M_TOKENS["cloud"])
    return round(
        (input_tokens / 1_000_000) * rates["input"] + (output_tokens / 1_000_000) * rates["output"],
        6,
    )


def decide_route(req: ChatRequest) -> tuple[Provider, str, str]:
    if req.force_cloud or len(req.prompt) > PROMPT_LENGTH_THRESHOLD:
        route_reason = "force_cloud" if req.force_cloud else "prompt_length"
        return "cloud", CLOUD_MODEL, route_reason
    return "local", LOCAL_MODEL, "short_prompt_local"


@newrelic.agent.function_trace(name="call_llm_backend")
async def call_llm_backend(provider: Provider, model: str, prompt: str) -> BackendResult:
    """New Relic 計測・障害調査検証用の擬似 LLM バックエンド（スタブ実装）。"""
    start = time.perf_counter()

    if prompt == "__SIMULATE_ERROR__":
        raise ConnectionError(f"Simulated upstream timeout for provider={provider}, model={model}")

    if _should_simulate_latency():
        jitter_sec = (len(prompt) % 5) * 0.005
        await asyncio.sleep(SIMULATED_BASE_LATENCY_SEC[provider] + jitter_sec)

    input_tokens = estimate_input_tokens(prompt)
    output_tokens = 120 if provider == "cloud" else 60
    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    return {
        "text": f"[{provider}:{model}] response",
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "latency_ms": latency_ms,
    }


@app.post("/v1/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    provider, model, route_reason = decide_route(req)

    newrelic.agent.add_custom_attributes(
        [
            ("llm.provider", provider),
            ("llm.model", model),
            ("llm.route_reason", route_reason),
            ("llm.prompt_length", len(req.prompt)),
        ]
    )

    logger.info(
        "Routing chat request: provider=%s model=%s reason=%s prompt_length=%d",
        provider,
        model,
        route_reason,
        len(req.prompt),
    )

    request_start = time.perf_counter()
    try:
        result = await call_llm_backend(provider, model, req.prompt)
        cost_usd = estimate_cost(provider, result["input_tokens"], result["output_tokens"])

        newrelic.agent.record_custom_event(
            "LlmRouteMetrics",
            {
                "provider": provider,
                "model": model,
                "route_reason": route_reason,
                "input_tokens": result["input_tokens"],
                "output_tokens": result["output_tokens"],
                "total_tokens": result["input_tokens"] + result["output_tokens"],
                "estimated_cost_usd": cost_usd,
                "latency_ms": result["latency_ms"],
                "status": "success",
            },
        )
        return ChatResponse(
            provider=provider,
            model=model,
            cost_usd=cost_usd,
            response=result["text"],
        )

    except HTTPException:
        raise

    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - request_start) * 1000, 2)
        logger.exception(
            "LLM backend error: provider=%s model=%s reason=%s elapsed_ms=%.2f",
            provider,
            model,
            route_reason,
            elapsed_ms,
        )
        newrelic.agent.record_custom_event(
            "LlmRouteMetrics",
            {
                "provider": provider,
                "model": model,
                "route_reason": route_reason,
                "latency_ms": elapsed_ms,
                "status": "error",
                "error_type": type(exc).__name__,
            },
        )
        newrelic.agent.notice_error()
        raise HTTPException(
            status_code=502,
            detail="Upstream LLM backend request failed",
        ) from exc
