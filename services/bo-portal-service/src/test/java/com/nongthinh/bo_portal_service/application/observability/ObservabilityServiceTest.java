package com.nongthinh.bo_portal_service.application.observability;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.List;
import java.util.concurrent.Flow;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ObservabilityServiceTest {
    final ObjectMapper mapper = new ObjectMapper();
    final Instant now = Instant.parse("2026-12-20T00:00:00Z");
    @Test void disabledHasNoSyntheticMetrics() {
        var result = new ObservabilityService(false, "", "").summary();
        assertEquals("disabled", result.metricsStatus());
        assertEquals("disabled", result.tracesStatus());
        assertEquals(11, result.services().size());
        assertTrue(result.services().stream().allMatch(s -> s.requestsPerSecond() == null && s.scrapeUp() == null));
    }
    @Test void invalidBackendFailsClosedWithoutLeakingAddress() throws Exception {
        var service = new ObservabilityService(true, "http://secret:password@private.invalid", "file:///private");
        String json = mapper.writeValueAsString(service.summary());
        assertTrue(json.contains("unavailable")); assertFalse(json.contains("password")); assertFalse(json.contains("private"));
    }
    @Test void metricsAllowlistFreshnessAndFiniteValues() throws Exception {
        String row = "{\"metric\":{\"service\":\"%s\",\"token\":\"secret\"},\"value\":[%s,\"%s\"]}";
        var parsed = ObservabilityService.parseMetrics(mapper.readTree("[" +
                row.formatted("post-service", now.getEpochSecond(), "0") + "," +
                row.formatted("bearai", now.getEpochSecond(), "9") + "," +
                row.formatted("file-service", now.minusSeconds(121).getEpochSecond(), "2") + "," +
                row.formatted("auth-service", now.getEpochSecond(), "NaN") + "]"), now);
        assertEquals(java.util.Map.of("post-service", 0.0), parsed);
    }
    @Test void tracesExposeOnlySafeFieldsAndEnforceWindow() throws Exception {
        String entry = "{\"traceID\":\"0123456789abcdef0123456789abcdef\",\"rootServiceName\":\"post-service\",\"startTimeUnixNano\":\"%s\",\"durationMs\":3,\"rootTraceName\":\"secret SQL\",\"attributes\":{\"token\":\"secret\"}}";
        var result = ObservabilityService.parseTraces(mapper.readTree("[" + entry.formatted(now.getEpochSecond()*1000000000L) + "," + entry.formatted(now.minusSeconds(901).getEpochSecond()*1000000000L) + "]"), now);
        assertEquals(1, result.size());
        assertFalse(mapper.writeValueAsString(result).contains("secret"));
    }
    @Test void oversizedResponseCancelsSubscription() {
        var subscriber = new ObservabilityService.LimitedBody();
        AtomicInteger cancellations = new AtomicInteger();
        subscriber.onSubscribe(new Flow.Subscription() {
            public void request(long n) {} public void cancel() { cancellations.incrementAndGet(); }
        });
        subscriber.onNext(List.of(ByteBuffer.wrap(new byte[262145])));
        assertEquals(1, cancellations.get()); assertTrue(subscriber.getBody().toCompletableFuture().isCompletedExceptionally());
    }

    @Test void staleOrFailedScrapeDoesNotExposePreviouslyObservedRates() {
        for (var up : List.of(java.util.Map.<String, Double>of(), java.util.Map.of("post-service", 0.0))) {
            var service = new ObservabilityService(true, "", "") {
                @Override java.util.Map<String, Double> query(String query, Instant time) {
                    return query.contains("max by(service)") ? up : java.util.Map.of("post-service", 10.0);
                }
            };
            var snapshot = service.summary();
            assertEquals(up.isEmpty() ? "no-data" : "available", snapshot.metricsStatus());
            var row = snapshot.services().stream().filter(r -> r.service().equals("post-service")).findFirst().orElseThrow();
            assertNull(row.requestsPerSecond()); assertNull(row.meanDurationMs()); assertNull(row.errorsPerSecond());
        }
    }
    @Test void freshScrapeUsesWeightedMeanAndKeepsMissingErrorUnknown() {
        var service = new ObservabilityService(true, "", "") {
            @Override java.util.Map<String, Double> query(String query, Instant time) {
                if (query.contains("status=~")) return java.util.Map.of();
                return java.util.Map.of("post-service", query.contains("max by(service)") ? 1.0 : query.contains("_sum") ? 0.2 : 2.0);
            }
        };
        var row = service.summary().services().stream().filter(r -> r.service().equals("post-service")).findFirst().orElseThrow();
        assertEquals(2.0, row.requestsPerSecond()); assertEquals(100.0, row.meanDurationMs()); assertNull(row.errorsPerSecond());
    }
    @Test void actualFixedQueriesCacheAndProjectLabels() throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        AtomicInteger calls = new AtomicInteger();
        java.util.ArrayList<String> queries = new java.util.ArrayList<>();
        server.createContext("/", exchange -> {
            calls.incrementAndGet(); queries.add(java.net.URLDecoder.decode(exchange.getRequestURI().getRawQuery(), StandardCharsets.UTF_8));
            String body = exchange.getRequestURI().getPath().equals("/api/search") ? "{\"traces\":[]}" :
                    "{\"status\":\"success\",\"data\":{\"resultType\":\"vector\",\"result\":[]}}";
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(200, bytes.length); exchange.getResponseBody().write(bytes); exchange.close();
        });
        server.start();
        try {
            String base = "http://127.0.0.1:"+server.getAddress().getPort();
            var service = new ObservabilityService(true, base, base);
            var first = service.summary();
            assertEquals("no-data", first.metricsStatus()); assertEquals("no-data", first.tracesStatus());
            assertSame(first, service.summary()); assertEquals(5, calls.get());
            assertTrue(queries.stream().allMatch(q -> q.contains("nongthinh-cv")));
            assertTrue(queries.get(4).contains("limit=20"));
        } finally { server.stop(0); }
    }
}
