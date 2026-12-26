-- ① プロバイダー別の合計推定コストとトークン数
SELECT
  sum(estimated_cost_usd) AS 'Total Cost (USD)',
  sum(total_tokens) AS 'Total Tokens',
  count(*) AS 'Requests'
FROM LlmRouteMetrics
WHERE status = 'success'
FACET provider, model
SINCE 1 day ago
