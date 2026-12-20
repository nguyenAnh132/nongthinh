package com.nongthinh.rice_disease_diagnosis_service.configuration;

import jakarta.servlet.DispatcherType;
import org.springframework.boot.security.autoconfigure.actuate.web.servlet.EndpointRequest;
import org.springframework.core.env.Environment;
import org.springframework.security.web.util.matcher.RequestMatcher;

/** CV opt-in for a Prometheus scraper on a dedicated, unpublished management listener. */
final class PrivatePrometheusScrape {
    private static final int SCRAPE_PORT = 9465;
    private static final String PATH = "/actuator/prometheus";

    private PrivatePrometheusScrape() {}

    static RequestMatcher matcher(Environment environment) {
        return matcher(environment.getProperty("nongthinh.observability.private-scrape-enabled", Boolean.class, false),
                environment.getProperty("management.server.port", Integer.class, -1),
                environment.getProperty("server.port", Integer.class, -1),
                environment.getProperty("management.server.address", ""),
                EndpointRequest.to("prometheus"));
    }

    static RequestMatcher matcher(boolean enabled, int managementPort, int appPort, String managementAddress,
                                  RequestMatcher prometheusEndpoint) {
        if (!enabled || managementPort != SCRAPE_PORT || appPort <= 0 || appPort == managementPort
                || !isPrivateIpv4(managementAddress)) {
            return request -> false;
        }
        return request -> request.getDispatcherType() == DispatcherType.REQUEST
                && "GET".equals(request.getMethod())
                && request.getLocalPort() == SCRAPE_PORT
                && managementAddress.equals(request.getLocalAddr())
                && request.getContextPath().isEmpty()
                && PATH.equals(request.getRequestURI())
                && request.getQueryString() == null
                && prometheusEndpoint.matches(request);
    }

    private static boolean isPrivateIpv4(String address) {
        if (address == null || !address.matches("(?:0|[1-9][0-9]{0,2})(?:\\.(?:0|[1-9][0-9]{0,2})){3}")) return false;
        String[] parts = address.split("\\.");
        int first = Integer.parseInt(parts[0]);
        int second = Integer.parseInt(parts[1]);
        if (second > 255 || Integer.parseInt(parts[2]) > 255 || Integer.parseInt(parts[3]) > 255) return false;
        return first == 10 || (first == 172 && second >= 16 && second <= 31) || (first == 192 && second == 168);
    }
}
