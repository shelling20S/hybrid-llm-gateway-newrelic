-- ③ ルーティング先別の平均・p95レイテンシ比較（時系列）
SELECT
  average(latency_ms) AS 'Avg Latency (ms)',
  percentile(latency_ms, 95) AS 'p95 Latency (ms)'
FROM LlmRouteMetrics
WHERE status = 'success'
FACET provider
TIMESERIES AUTO
SINCE 1 day ago
