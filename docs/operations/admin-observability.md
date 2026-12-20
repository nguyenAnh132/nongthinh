# Admin metrics and tracing (bounded first slice)

## Scope

This adds `/admin/observability` and the authenticated `GET /api/v1/bo-portal/observability/summary` endpoint. It does not replace Disease Management or the existing session-management page. No business logic, data, rollback directory, or existing logging code is removed.

The backend enforces the literal `ROLE_ADMIN` authority. Anonymous and API-key-only requests must return 401; authenticated farmer/internal-role requests must return 403. The browser's existing admin route guard is not the security boundary. Responses are `Cache-Control: no-store`.

## Deployment contract

Configuration is disabled by default:

- `nongthinh.observability.enabled` / `NONGTHINH_OBSERVABILITY_ENABLED`
- `nongthinh.observability.prometheus-url` / `NONGTHINH_OBSERVABILITY_PROMETHEUS_URL`
- `nongthinh.observability.tempo-url` / `NONGTHINH_OBSERVABILITY_TEMPO_URL`

Use dedicated **Nông Thịnh-only** Prometheus and Tempo stores on private networks. Do not point these URLs at BearAI stores. URLs are operator-provided origins only, not user input: no credentials, path prefix, query, fragment or redirects. No store URL is returned to the browser. If only one store is configured, the other independently reports unavailable.

Prometheus must add `deployment="nongthinh-cv"` and an allowlisted `service` label to scraped samples. Metrics used: `http_server_requests_seconds_count`, `http_server_requests_seconds_sum`, and `up`. Rates use a fixed 5-minute window; mean duration is sum-rate/count-rate. This is **not p95**. Empty series stay null, including missing error series. No-data does not prove the service is healthy or instrumentation enabled. Scrape `up` indicates scrape transport, not business health.

Tempo must ingest resource attributes `service.name` and `deployment.environment.name="nongthinh-cv"`. Search is fixed to the 11 source service names, a 15-minute window, and limit20. Output is only trace ID, allowlisted root service name, start time and duration. There is no raw trace endpoint, arbitrary TraceQL/PromQL input, request URL, SQL, span name, attributes, token or user data in the DTO. Collector-side sensitive-field removal still must be configured before capture; safe dashboard output is not permission to store secrets.

Only four public-source services currently have the Actuator/Prometheus dependency combination (agri-catalog, file, post, diagnosis). Others need instrumentation before metrics can exist. Existing OTel API dependency alone does **not** create/export traces. This source slice does not claim to activate collection or deploy stores. Keep private management endpoints off public ingress and do not relax business API authorization.

## Limits and truthful states

Each upstream request has a 2-second connect timeout, 3-second total future timeout, 256KiB body cap, redirect refusal and JSON projection. Up to five fixed upstream requests are made sequentially; successful or failed snapshots cache for15seconds. No background browser polling. The fixed `up` query filters source scrape timestamps older than120seconds (not just evaluation timestamps). HTTP metrics require a fresh successful scrape; otherwise rows remain null. Invalid/nonfinite samples are dropped. `disabled`, `unavailable`, `no-data`, and `available` are distinct. Missing per-service series remain visible as — even if another service has data. The browser retains a previous snapshot after transport failure but explicitly labels it old. It clears all prior telemetry on HTTP 401 or 403.

## Validation commands

```sh
cd services/bo-portal-service
bash mvnw -Dtest=ObservabilityServiceTest,ObservabilityAuthorizationTest test
cd ../../apps/web/nongthinh
NG_BUILD_MAX_WORKERS=2 NODE_OPTIONS=--max-old-space-size=1536 npm run build
NG_BUILD_MAX_WORKERS=2 NODE_OPTIONS=--max-old-space-size=1536 npm test -- --watch=false --include='src/app/views/admin/observability/observability.spec.ts'
```

Before enablement: verify default-off page, 401/403/200 through gateway, private endpoint isolation, dedicated-store labels, genuine trace from one ordinary read-only request, real scrape/HTTP metrics, no sensitive telemetry, and public business smoke checks. Tests with synthetic fixtures verify parsing/security; they are not evidence of production data collection. Revert UI/endpoint independently or set enabled=false to disable reads without changing business behavior.
