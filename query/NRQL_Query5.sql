-- ⑤ APMトランザクション側のエラー・遅延トレース確認
SELECT
  count(*) AS 'Requests',
  average(duration) * 1000 AS 'Avg Duration (ms)'
FROM Transaction
WHERE appName = 'hybrid-llm-gateway' AND request.uri = '/v1/chat'
FACET llm.provider, llm.model
TIMESERIES AUTO
SINCE 1 day ago
