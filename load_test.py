import asyncio
import logging
import os
import time
from typing import Any

import httpx

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

BASE_URL = os.environ.get("GATEWAY_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
ENDPOINT = f"{BASE_URL}/v1/chat"
REQUEST_INTERVAL_SEC = float(os.environ.get("LOAD_TEST_INTERVAL_SEC", "0.3"))

LOCAL_PROMPTS = [
    "Pythonのpathlibでファイル一覧を取得する1行コードは？",
    "Docker Composeのログを最新50行だけ見るコマンドを教えて。",
    "Linuxでポート8000を使っているプロセスを確認する方法は？",
    "HTTP 502 Bad Gatewayの主な原因を3つ挙げて。",
]

CLOUD_PROMPTS = [
    (
        "以下のFastAPI構成において、ローカルLLM（Ollama）とクラウドLLM（Gemini）を"
        "併用するハイブリッドゲートウェイを設計しています。機密情報を含むプロンプトは"
        "ローカルへ、200文字を超える複雑な推論や長文要約はクラウドへルーティングする"
        "方針です。レート制限やタイムアウトが発生した際のフォールバック設計と、"
        "New Relicでトークンコストとレイテンシを正確に可視化するためのカスタム属性設計を"
        "具体的に提案してください。"
    ),
    (
        "Kubernetes（k3s）上で動作するマイクロサービス群に対してOpenTelemetry Collectorを"
        "サイドカー構成とDaemonSet構成のどちらでデプロイすべきか検討しています。"
        "リソース制約があるホームラボ環境（Proxmox VE上の複数ノード）を前提に、"
        "メモリ消費量・ネットワークオーバーヘッド・障害時のトレーシング欠損リスクの観点から"
        "トレードオフを比較し、推奨構成と設定のポイントをまとめてください。"
    ),
]

# 正常系20件の再現可能な配分: local 12件 (60%) / cloud-len 5件 (25%) / cloud-force 3件 (15%)
TRAFFIC_SCENARIO: list[str] = [
    "local",
    "local",
    "cloud-len",
    "local",
    "cloud-force",
    "local",
    "cloud-len",
    "local",
    "local",
    "cloud-len",
    "local",
    "cloud-force",
    "local",
    "local",
    "cloud-len",
    "local",
    "local",
    "cloud-force",
    "cloud-len",
    "local",
]


async def send_request(
    client: httpx.AsyncClient,
    label: str,
    payload: dict[str, Any],
) -> None:
    start = time.perf_counter()
    try:
        resp = await client.post(ENDPOINT, json=payload, timeout=15.0)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        if resp.status_code == 200:
            data = resp.json()
            logger.info(
                "[OK] %-16s | %d | %6.1f ms | provider=%s model=%s cost=$%s",
                label,
                resp.status_code,
                elapsed_ms,
                data.get("provider"),
                data.get("model"),
                data.get("cost_usd"),
            )
        else:
            logger.warning(
                "[NG] %-16s | %d | %6.1f ms | detail=%s",
                label,
                resp.status_code,
                elapsed_ms,
                resp.text[:80],
            )
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.error(
            "[EX] %-16s | ERR | %6.1f ms | %s: %s",
            label,
            elapsed_ms,
            type(exc).__name__,
            exc,
        )


async def main() -> None:
    logger.info("Starting load test against %s", ENDPOINT)
    async with httpx.AsyncClient() as client:
        for i, route_kind in enumerate(TRAFFIC_SCENARIO):
            if route_kind == "local":
                label = f"local-{i + 1:02d}"
                payload: dict[str, Any] = {
                    "prompt": LOCAL_PROMPTS[i % len(LOCAL_PROMPTS)],
                    "force_cloud": False,
                }
            elif route_kind == "cloud-len":
                label = f"cloud-len-{i + 1:02d}"
                payload = {
                    "prompt": CLOUD_PROMPTS[i % len(CLOUD_PROMPTS)],
                    "force_cloud": False,
                }
            else:
                label = f"cloud-force-{i + 1:02d}"
                payload = {
                    "prompt": LOCAL_PROMPTS[i % len(LOCAL_PROMPTS)],
                    "force_cloud": True,
                }

            await send_request(client, label, payload)
            await asyncio.sleep(REQUEST_INTERVAL_SEC)

        await send_request(client, "err-validation", {"invalid_field": "boom"})
        for i in range(4):
            await send_request(
                client,
                f"err-502-{i + 1:02d}",
                {"prompt": "__SIMULATE_ERROR__", "force_cloud": (i % 2 == 0)},
            )
            await asyncio.sleep(0.5)

    logger.info("Load test completed")


if __name__ == "__main__":
    asyncio.run(main())
