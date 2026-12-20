# CV private Prometheus scrape

This patch only adds narrow authorization for the real Actuator Prometheus endpoint in agri-catalog, file, post, and rice-disease-diagnosis. It does not start a metrics server, change Actuator exposure, publish Docker ports, change a gateway route, or authorize additional endpoints. The existing app security rules remain unchanged for requests outside the narrow exception.

Enable only on the original Nông Thịnh CV deployment, after an isolated dry run:

- `nongthinh.observability.private-scrape-enabled=true` (default false)
- `management.server.port=9465`, distinct from positive effective `server.port`
- `management.server.address=<service-specific, static RFC1918 IPv4 on dedicated private scrape network>`
- `management.endpoints.web.exposure.include=health,prometheus`; keep the default `/actuator` base path and management server root path. A narrower `prometheus` list is fine only if all necessary health checks have another verified target.

The actual local address and socket port must match. No Host/Forwarded/X-Forwarded-Port trust is used as authorization. The request must be a direct GET for the exact `/actuator/prometheus` path with no query or path suffix, and Spring Boot must identify it as the actual `prometheus` actuator in the management web context. Use only a dedicated Nông Thịnh Prometheus scraper. Do not publish or route port 9465, including through any gateway or reverse proxy, and do not connect unrelated workloads to its network. A private IP requirement does not substitute for network isolation.

A separate management listener can move existing `/actuator/health` away from the service's application port and servlet context. Check the **actual** CV Compose health checks, smoke/deploy scripts and any external monitors before restarting. Adjust only necessary private checks and verify equivalent liveness/readiness, including the diagnosis readiness group. Public-source `deploy/` and `ci/` have no checked-in actuator health probe paths, which does not prove that the live CV deployment lacks them.

In the private scrape job, set static label `deployment=nongthinh-cv` and the exact `service` names used in the admin summary. Avoid exposing raw scrape text or metrics UI to the browser.

## Validation gates

- For each of the four service directories: `bash mvnw -Dtest=PrivatePrometheusScrapeTest test`.
- With the actual container/image and flag off, exact unauthenticated access to `/actuator/prometheus` must remain denied or absent. With flag on, prove the endpoint returns real Prometheus metrics only at the matching management socket from the dedicated scraper.
- Verify business-port requests remain denied or absent even with forwarded headers; no public path reaches the private listener. Verify all other Actuator endpoints stay denied or are not exposed, including paths beneath `/actuator/prometheus`.
- Verify the original business and health smoke checks, dedicated Prometheus scrape `up` and actual HTTP samples. A matcher unit test with mock Servlet requests does not substitute for private listener/gateway checks.
- If any gate fails, disable the flag and restore prior management listener settings. Do not broaden the matcher or publish the management listener as a workaround.
