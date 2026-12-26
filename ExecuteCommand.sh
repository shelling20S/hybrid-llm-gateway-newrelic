#!/usr/bin/env bash
# Command reference for running hybrid-llm-gateway with New Relic Python Agent.
# Run each block in its own terminal rather than executing this file directly.

# 1. 依存パッケージの同期・設定ファイル準備
uv sync
cp newrelic.ini.example newrelic.ini
# newrelic.ini 内の <YOUR_LICENSE_KEY> を実際のキーへ置換してください。
# (生成コマンドを使う場合: uv run newrelic-admin generate-config <YOUR_LICENSE_KEY> newrelic.ini)

# 2. サーバー起動（ターミナル1）
NEW_RELIC_CONFIG_FILE=newrelic.ini uv run newrelic-admin run-program uvicorn main:app --host 0.0.0.0 --port 8000

# 3. 負荷・擬似障害テスト実行（ターミナル2）
uv run python load_test.py

# 4. 静的解析・ユニットテスト
uv run ruff format --check .
uv run ruff check .
uv run mypy .
uv run bandit -r main.py load_test.py
uv run pytest
