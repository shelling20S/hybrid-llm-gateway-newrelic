-- ② ローカルに逃がしたことで節約できた推定コスト（cloud単価: input $0.10 / output $0.40 per 1M tokens）
SELECT
  sum(input_tokens) * 0.00000010 + sum(output_tokens) * 0.00000040 AS 'Saved Cost (USD)'
FROM LlmRouteMetrics
WHERE provider = 'local' AND status = 'success'
SINCE 1 day ago
