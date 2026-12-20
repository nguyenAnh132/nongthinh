package com.nongthinh.rice_disease_diagnosis_service.configuration;

import jakarta.servlet.DispatcherType;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class PrivatePrometheusScrapeTest {
    private static final String ADDRESS = "172.30.4.21";
    private static final String PATH = "/actuator/prometheus";

    @Test void allowsOnlyTheExactPrivatePrometheusEndpoint() {
        var matcher = PrivatePrometheusScrape.matcher(true, 9465, 9095, ADDRESS, request -> true);
        assertTrue(matcher.matches(request("GET", PATH, 9465, ADDRESS)));
        assertFalse(PrivatePrometheusScrape.matcher(true, 9465, 9095, ADDRESS, request -> false)
                .matches(request("GET", PATH, 9465, ADDRESS)));
        for (String path : new String[] {"/actuator", "/actuator/metrics", "/actuator/env", "/actuator/heapdump",
                "/actuator/prometheus/", "/actuator/prometheus/detail", "/files/actuator/prometheus"}) {
            assertFalse(matcher.matches(request("GET", path, 9465, ADDRESS)), path);
        }
        assertFalse(matcher.matches(request("POST", PATH, 9465, ADDRESS)));
        assertFalse(matcher.matches(request("HEAD", PATH, 9465, ADDRESS)));
        var forwarded = request("GET", PATH, 9465, ADDRESS);
        forwarded.setDispatcherType(DispatcherType.FORWARD);
        assertFalse(matcher.matches(forwarded));
        var copy = request("GET", PATH, 9465, ADDRESS);
        copy.setQueryString("sample=1");
        assertFalse(matcher.matches(copy));
    }

    @Test void rejectsDefaultOrAmbiguousListenerConfiguration() {
        var valid = request("GET", PATH, 9465, ADDRESS);
        assertFalse(PrivatePrometheusScrape.matcher(false, 9465, 9095, ADDRESS, r -> true).matches(valid));
        assertFalse(PrivatePrometheusScrape.matcher(true, 9095, 9095, ADDRESS, r -> true).matches(valid));
        assertFalse(PrivatePrometheusScrape.matcher(true, 9465, 9465, ADDRESS, r -> true).matches(valid));
        assertFalse(PrivatePrometheusScrape.matcher(true, 9465, 0, ADDRESS, r -> true).matches(valid));
        for (String address : new String[] {"", "0.0.0.0", "127.0.0.1", "::", "8.8.8.8", "172.30.4.999", "prometheus"}) {
            assertFalse(PrivatePrometheusScrape.matcher(true, 9465, 9095, address, r -> true)
                    .matches(request("GET", PATH, 9465, address)), address);
        }
    }

    @Test void ignoresForwardedPortAndUsesOnlyActualBoundSocket() {
        var matcher = PrivatePrometheusScrape.matcher(true, 9465, 9095, ADDRESS, request -> true);
        var publicRequest = request("GET", PATH, 9095, ADDRESS);
        publicRequest.setServerPort(9465);
        publicRequest.addHeader("X-Forwarded-Port", "9465");
        publicRequest.addHeader("Forwarded", "host=example.invalid:9465");
        assertFalse(matcher.matches(publicRequest));
        assertFalse(matcher.matches(request("GET", PATH, 9465, "172.30.4.22")));
    }

    private static MockHttpServletRequest request(String method, String path, int port, String address) {
        var request = new MockHttpServletRequest(method, path);
        request.setLocalPort(port);
        request.setLocalAddr(address);
        return request;
    }
}
