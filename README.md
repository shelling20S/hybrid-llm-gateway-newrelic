# hybrid-llm-gateway-newrelic

FastAPI x ローカルLLM（Ollama等）/ クラウドLLM（Gemini等）のハイブリッドゲートウェイに **New Relic AI Monitoring / Python Agent** を組み込み、トークンコスト・レイテンシの可視化および New Relic AI を用いた障害調査を検証するリポジトリです。

> **Note**: `main.py` の `call_llm_backend()` は、New Relic の計装・NRQL集計・Errors inbox / New Relic AI による障害分析フローを手軽に再現するための**擬似バックエンド（スタブ実装）**です。デフォルトではプロバイダーに応じた擬似レイテンシ（`SIMULATE_LATENCY=true`）を発生させます。

## アーキテクチャ構成

```text
[Client (load_test.py)]
        │
        ▼
[FastAPI: hybrid-llm-gateway]  ──(New Relic Python Agent)──► [New Relic AI Monitoring / APM]
   ├── 短いプロンプト ─────────► [Local LLM (qwen2.5:7b) / stub]
   └── 長文 / force_cloud ─────► [Cloud LLM (gemini-2.5-flash) / stub]
```

## リポジトリ構成

```text
.
├── main.py                              # FastAPI ゲートウェイ本体（New Relic計装済み）
├── load_test.py                         # 正常系20件＋擬似障害5件を送信する負荷スクリプト
├── pyproject.toml                       # 依存関係・ruff/mypy/pytest設定
├── newrelic.ini.example                 # New Relic Python Agent 設定テンプレート
├── ExecuteCommand.sh                    # 実行コマンド集（リファレンス）
├── query/
│   ├── NRQL_Query1.sql                  # ① プロバイダー別の推定コスト・トークン数
│   ├── NRQL_Query2.sql                  # ② ローカルルーティングによる推定節約コスト
│   ├── NRQL_Query3.sql                  # ③ ルーティング先別の平均・p95レイテンシ比較
│   ├── NRQL_Query4.sql                  # ④ ルーティング理由ごとの内訳・エラー率
│   └── NRQL_Query5.sql                  # ⑤ APMトランザクション側の遅延確認
├── tests/
│   └── test_main.py                     # ユニットテスト
```

## 前提環境

- Python 3.12 以上（開発・検証環境: Python 3.15）
- [uv](https://docs.astral.sh/uv/)
- New Relic アカウントおよび Ingest License Key

## セットアップ

### 1. 依存関係のインストール

```bash
uv sync
```

### 2. New Relic 設定ファイルの作成

`newrelic.ini.example` をコピーして `newrelic.ini` を作成し、`<YOUR_LICENSE_KEY>` をご自身の New Relic License Key に置き換えてください（`newrelic.ini` は `.gitignore` により除外されます）。

```bash
cp newrelic.ini.example newrelic.ini
```

または `newrelic-admin` で生成する場合は以下を実行します。

```bash
uv run newrelic-admin generate-config <YOUR_LICENSE_KEY> newrelic.ini
```

## 実行手順

### ターミナル1: New Relic 経由で FastAPI サーバーを起動

**Bash / zsh (Linux / macOS)**

```bash
NEW_RELIC_CONFIG_FILE=newrelic.ini uv run newrelic-admin run-program uvicorn main:app --host 0.0.0.0 --port 8000
```

**PowerShell (Windows)**

```powershell
$env:NEW_RELIC_CONFIG_FILE = "newrelic.ini"
uv run newrelic-admin run-program uvicorn main:app --host 0.0.0.0 --port 8000
```

### ターミナル2: 負荷・擬似障害テストの実行

```bash
uv run python load_test.py
```

正常系20件（`local` 12件 / `cloud` 8件）、バリデーションエラー1件（HTTP 422）、擬似タイムアウト障害4件（`ConnectionError` / HTTP 502）が送信されます。接続先を変更する場合は環境変数 `GATEWAY_BASE_URL` を指定してください。

## テスト・静的解析

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy .
uv run bandit -r main.py load_test.py
uv run pytest
```
