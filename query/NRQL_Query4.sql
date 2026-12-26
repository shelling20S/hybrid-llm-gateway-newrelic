-- ④ ルーティング理由ごとの内訳・エラー率
SELECT
  count(*) AS 'Total',
  percentage(count(*), WHERE status = 'error') AS 'Error Rate (%)'
FROM LlmRouteMetrics
FACET provider, route_reason
SINCE 1 day ago
