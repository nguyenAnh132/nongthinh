package com.nongthinh.bo_portal_service.presentation.controller;

import java.net.URI;
import java.net.http.*;
import java.util.*;
import org.junit.jupiter.api.*;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.security.oauth2.jwt.*;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.when;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = {"nongthinh.observability.enabled=false", "spring.datasource.url=jdbc:h2:mem:observability_test;MODE=PostgreSQL;NON_KEYWORDS=VALUE;DB_CLOSE_DELAY=-1;DATABASE_TO_LOWER=TRUE"})
class ObservabilityAuthorizationTest {
    @LocalServerPort int port;
    @MockitoBean JwtDecoder decoder;
    @BeforeEach void identities() {
        for (String role : List.of("ROLE_ADMIN", "ROLE_FARMER", "ROLE_INTERNAL")) {
            when(decoder.decode(role)).thenReturn(Jwt.withTokenValue(role).header("alg", "RS256").subject("test")
                    .claim("realm_access", Map.of("roles", List.of(role))).build());
        }
    }
    HttpResponse<String> get(String role, boolean apiKey) throws Exception {
        var request = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/observability/summary"));
        if (role != null) request.header("Authorization", "Bearer " + role);
        if (apiKey) request.header("X-API-KEY", "test-bo-portal-key");
        try (var client = HttpClient.newHttpClient()) { return client.send(request.GET().build(), HttpResponse.BodyHandlers.ofString()); }
    }
    @Test void anonymousIsUnauthorized() throws Exception { assertEquals(401, get(null, false).statusCode()); }
    @Test void farmerCannotReadTelemetry() throws Exception { assertEquals(403, get("ROLE_FARMER", false).statusCode()); }
    @Test void internalRoleCannotReadTelemetry() throws Exception { assertEquals(403, get("ROLE_INTERNAL", false).statusCode()); }
    @Test void internalApiKeyCannotReadTelemetry() throws Exception { assertEquals(401, get(null, true).statusCode()); }
    @Test void adminReceivesOnlyDisabledSnapshotAndNoStore() throws Exception {
        var response = get("ROLE_ADMIN", false); assertEquals(200, response.statusCode(), response.body());
        assertTrue(response.body().contains("disabled")); assertEquals("no-store", response.headers().firstValue("Cache-Control").orElse(""));
    }
}
