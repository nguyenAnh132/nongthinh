package com.nongthinh.bo_portal_service.application.observability;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.*;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.time.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.Flow;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/** Read-only, fixed queries against Nông Thịnh's dedicated telemetry stores. */
@Service
public class ObservabilityService {
    public static final List<String> SERVICES = List.of("agri-catalog-service", "auth-service", "bo-portal-service",
            "brand-service", "file-service", "location-service", "notification-service", "post-service",
            "profile-service", "rice-disease-diagnosis-service", "api-gateway");
    private static final String SELECTOR = "{deployment=\"nongthinh-cv\"}";
    private static final int MAX_BYTES = 262144;
    private final boolean enabled;
    private final String prometheusUrl, tempoUrl;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2))
            .followRedirects(HttpClient.Redirect.NEVER).build();
    private final ObjectMapper mapper = new ObjectMapper();
    private Snapshot cached;
    private Instant expires = Instant.MIN;

    public ObservabilityService(@Value("${nongthinh.observability.enabled:false}") boolean enabled,
            @Value("${nongthinh.observability.prometheus-url:}") String prometheusUrl,
            @Value("${nongthinh.observability.tempo-url:}") String tempoUrl) {
        this.enabled = enabled;
        this.prometheusUrl = prometheusUrl;
        this.tempoUrl = tempoUrl;
    }
    public record ServiceMetric(String service, Double requestsPerSecond, Double errorsPerSecond,
                                Double meanDurationMs, Double scrapeUp) {}
    public record TraceSummary(String traceId, String service, String startedAt, double durationMs) {}
    public record Snapshot(String checkedAt, String metricsStatus, String tracesStatus,
                           List<ServiceMetric> services, List<TraceSummary> traces) {}

    /** A short cache prevents one query fan-out per browser refresh. Errors never expose backend messages. */
    public synchronized Snapshot summary() {
        Instant now = Instant.now();
        if (cached != null && now.isBefore(expires)) return cached;
        List<ServiceMetric> rows = new ArrayList<>();
        List<TraceSummary> traces = List.of();
        String metricsStatus = "disabled", tracesStatus = "disabled";
        Map<String, Double> rate = Map.of(), errors = Map.of(), duration = Map.of(), up = Map.of();
        if (enabled) {
            try {
                rate = query("sum by(service)(rate(http_server_requests_seconds_count" + SELECTOR + "[5m]))", now);
                errors = query("sum by(service)(rate(http_server_requests_seconds_count{deployment=\"nongthinh-cv\",status=~\"5..\"}[5m]))", now);
                duration = query("sum by(service)(rate(http_server_requests_seconds_sum" + SELECTOR + "[5m]))", now);
                up = query("max by(service)(up" + SELECTOR + " and (time() - timestamp(up" + SELECTOR + ") <= 120))", now);
                metricsStatus = up.isEmpty() ? "no-data" : "available";
            } catch (Exception ex) {
                rate = Map.of(); errors = Map.of(); duration = Map.of(); up = Map.of();
                metricsStatus = "unavailable";
            }
            try {
                traces = readTraces(now);
                tracesStatus = traces.isEmpty() ? "no-data" : "available";
            } catch (Exception ex) { tracesStatus = "unavailable"; }
        }
        for (String service : SERVICES) {
            boolean freshScrape = Double.valueOf(1).equals(up.get(service));
            Double count = freshScrape ? rate.get(service) : null, sum = freshScrape ? duration.get(service) : null;
            Double mean = count != null && count > 0 && sum != null ? sum / count * 1000 : null;
            if (mean != null && !Double.isFinite(mean)) mean = null;
            rows.add(new ServiceMetric(service, count, freshScrape ? errors.get(service) : null, mean, up.get(service)));
        }
        cached = new Snapshot(now.toString(), metricsStatus, tracesStatus, List.copyOf(rows), traces);
        expires = Instant.now().plusSeconds(15);
        return cached;
    }
    Map<String, Double> query(String query, Instant now) throws Exception {
        JsonNode body = fetch(prometheusUrl, "/api/v1/query?query=" + encode(query));
        if (!"success".equals(body.path("status").asText()) || !"vector".equals(body.path("data").path("resultType").asText()))
            throw new IllegalStateException("Invalid telemetry response");
        return parseMetrics(body.path("data").path("result"), now);
    }
    static Map<String, Double> parseMetrics(JsonNode results, Instant now) {
        if (!results.isArray() || results.size() > 100) throw new IllegalArgumentException("Invalid result size");
        Map<String, Double> values = new HashMap<>();
        for (JsonNode result : results) {
            String service = result.path("metric").path("service").asText();
            JsonNode value = result.path("value");
            if (!SERVICES.contains(service) || !value.isArray() || value.size() != 2 || !value.get(0).isNumber()) continue;
            double age = now.getEpochSecond() - value.get(0).asDouble();
            double metric;
            try { metric = Double.parseDouble(value.get(1).asText()); } catch (NumberFormatException ex) { continue; }
            if (age < -5 || age > 120 || !Double.isFinite(metric) || metric < 0) continue;
            if (values.putIfAbsent(service, metric) != null) throw new IllegalArgumentException("Duplicate service");
        }
        return Map.copyOf(values);
    }
    private List<TraceSummary> readTraces(Instant now) throws Exception {
        String names = String.join("|", SERVICES);
        String q = "{ resource.service.name =~ \"(" + names + ")\" && resource.deployment.environment.name = \"nongthinh-cv\" }";
        JsonNode body = fetch(tempoUrl, "/api/search?q=" + encode(q) + "&start=" + now.minusSeconds(900).getEpochSecond()
                + "&end=" + now.getEpochSecond() + "&limit=20");
        if (!body.isObject()) throw new IllegalArgumentException("Invalid trace response");
        return parseTraces(body.has("traces") ? body.path("traces") : mapper.createArrayNode(), now);
    }
    static List<TraceSummary> parseTraces(JsonNode entries, Instant now) {
        if (!entries.isArray() || entries.size() > 20) throw new IllegalArgumentException("Invalid trace result");
        List<TraceSummary> result = new ArrayList<>();
        for (JsonNode trace : entries) {
            String service = trace.path("rootServiceName").asText(), id = trace.path("traceID").asText();
            if (!SERVICES.contains(service) || !id.matches("[0-9a-fA-F]{32}") || !trace.path("durationMs").isNumber()) continue;
            try {
                Instant start = Instant.ofEpochSecond(0, Long.parseLong(trace.path("startTimeUnixNano").asText()));
                double duration = trace.path("durationMs").asDouble();
                if (start.isBefore(now.minusSeconds(900)) || start.isAfter(now.plusSeconds(5)) || !Double.isFinite(duration) || duration < 0) continue;
                result.add(new TraceSummary(id.toLowerCase(Locale.ROOT), service, start.toString(), duration));
            } catch (NumberFormatException | DateTimeException ex) { /* invalid entry is not displayed */ }
        }
        return List.copyOf(result);
    }
    private JsonNode fetch(String base, String path) throws Exception {
        URI uri = URI.create(base);
        if (!("http".equals(uri.getScheme()) || "https".equals(uri.getScheme())) || uri.getHost() == null
                || uri.getUserInfo() != null || uri.getQuery() != null || uri.getFragment() != null
                || !(uri.getPath().isEmpty() || "/".equals(uri.getPath()))) throw new IllegalArgumentException("Invalid backend configuration");
        var request = HttpRequest.newBuilder(URI.create(base.replaceAll("/$", "") + path))
                .timeout(Duration.ofSeconds(3)).header("Accept", "application/json").GET().build();
        var future = http.sendAsync(request, ignored -> new LimitedBody());
        try {
            var response = future.get(3, TimeUnit.SECONDS);
            if (response.statusCode() != 200) throw new IllegalStateException("Telemetry unavailable");
            return mapper.readTree(response.body());
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt(); throw ex;
        } finally { future.cancel(true); }
    }
    private static String encode(String value) { return URLEncoder.encode(value, StandardCharsets.UTF_8); }
    static final class LimitedBody implements HttpResponse.BodySubscriber<byte[]> {
        private final CompletableFuture<byte[]> body = new CompletableFuture<>();
        private final ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        private Flow.Subscription subscription;
        public CompletionStage<byte[]> getBody() { return body; }
        public void onSubscribe(Flow.Subscription subscription) { this.subscription = subscription; subscription.request(1); }
        public void onNext(List<ByteBuffer> buffers) {
            for (ByteBuffer buffer : buffers) {
                if (buffer.remaining() > MAX_BYTES - bytes.size()) {
                    subscription.cancel(); body.completeExceptionally(new IllegalArgumentException("Telemetry too large")); return;
                }
                byte[] part = new byte[buffer.remaining()]; buffer.get(part); bytes.writeBytes(part);
            }
            subscription.request(1);
        }
        public void onError(Throwable error) { body.completeExceptionally(error); }
        public void onComplete() { body.complete(bytes.toByteArray()); }
    }
}
