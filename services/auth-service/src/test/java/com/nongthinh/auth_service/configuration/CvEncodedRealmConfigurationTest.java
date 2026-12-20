package com.nongthinh.auth_service.configuration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

import java.util.List;
import java.util.Map;
import java.time.Instant;
import java.util.Set;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.security.oauth2.client.endpoint.OAuth2AuthorizationCodeGrantRequest;
import org.springframework.security.oauth2.client.endpoint.RestClientAuthorizationCodeTokenResponseClient;
import org.springframework.security.oauth2.client.registration.ClientRegistration;
import org.springframework.security.oauth2.client.userinfo.OAuth2UserRequest;
import org.springframework.security.oauth2.core.OAuth2AccessToken;
import org.springframework.security.oauth2.core.endpoint.OAuth2AuthorizationExchange;
import org.springframework.security.oauth2.core.endpoint.OAuth2AuthorizationRequest;
import org.springframework.security.oauth2.core.endpoint.OAuth2AuthorizationResponse;
import org.springframework.test.web.client.MockRestServiceServer;

class CvEncodedRealmConfigurationTest {
    private static final String ISSUER = "https://identity.example/realms/N%C3%B4ng%20th%E1%BB%8Bnh";
    private static final String ENDPOINT = ISSUER + "/protocol/openid-connect";
    private static final String REDIRECT = "https://app.example/auth/login/oauth2/code/keycloak";
    private static final Map<String, Object> METADATA = Map.of(
            "issuer", ISSUER, "authorization_endpoint", ENDPOINT + "/auth",
            "token_endpoint", ENDPOINT + "/token", "jwks_uri", ENDPOINT + "/certs",
            "userinfo_endpoint", ENDPOINT + "/userinfo",
            "response_types_supported", List.of("code"), "subject_types_supported", List.of("public"),
            "id_token_signing_alg_values_supported", List.of("RS256"));

    private ClientRegistration registration() {
        return CvEncodedRealmConfiguration.registration(METADATA, ISSUER, "client", "test-secret", REDIRECT);
    }

    @Test
    void keepsIssuerRedirectScopeAndExactEncodedEndpoint() {
        var registration = registration();
        assertThat(registration.getProviderDetails().getIssuerUri()).isEqualTo(ISSUER);
        assertThat(registration.getScopes()).containsExactly("openid");
        assertThat(registration.getRedirectUri()).isEqualTo(REDIRECT);
        assertThat(registration.getProviderDetails().getJwkSetUri()).isEqualTo(ENDPOINT + "/certs");
        var request = OAuth2AuthorizationRequest.authorizationCode().clientId("client")
                .authorizationUri(registration.getProviderDetails().getAuthorizationUri())
                .redirectUri(REDIRECT).state("state").scopes(registration.getScopes()).build();
        assertThat(request.getAuthorizationRequestUri()).startsWith(ENDPOINT + "/auth?").doesNotContain("%25C3");
    }

    @Test
    void refusesAnUnexpectedIssuer() {
        assertThatThrownBy(() -> CvEncodedRealmConfiguration.registration(
                METADATA, ISSUER + "-other", "client", "test-secret", REDIRECT))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test
    void preservesAlreadyEncodedUserInfoUriAndBearerAuthentication() {
        var token = new OAuth2AccessToken(OAuth2AccessToken.TokenType.BEARER, "test-token",
                Instant.EPOCH, Instant.EPOCH.plusSeconds(60), Set.of("openid"));
        var request = new OAuth2UserRequest(registration(), token);
        var entity = CvEncodedRealmConfiguration.encodedUserInfoRequest(request);
        assertThat(entity.getUrl().toASCIIString()).isEqualTo(ENDPOINT + "/userinfo");
        assertThat(entity.getHeaders().getFirst("Authorization")).isEqualTo("Bearer test-token");
    }

    @Test
    void exchangesCodeAtTheExactPathWithoutDoubleEncoding() {
        var builder = CvEncodedRealmConfiguration.tokenRestClientBuilder();
        var server = MockRestServiceServer.bindTo(builder).build();
        server.expect(requestTo(ENDPOINT + "/token")).andExpect(method(HttpMethod.POST)).andRespond(withSuccess(
                """
                {"access_token":"test-token","token_type":"Bearer","expires_in":60}
                """, MediaType.APPLICATION_JSON));
        var client = new RestClientAuthorizationCodeTokenResponseClient();
        client.setRestClient(builder.build());
        var request = OAuth2AuthorizationRequest.authorizationCode().clientId("client")
                .authorizationUri(ENDPOINT + "/auth").redirectUri(REDIRECT).state("state").build();
        var response = OAuth2AuthorizationResponse.success("code").redirectUri(REDIRECT).state("state").build();
        var grant = new OAuth2AuthorizationCodeGrantRequest(registration(), new OAuth2AuthorizationExchange(request, response));
        assertThat(client.getTokenResponse(grant).getAccessToken().getTokenValue()).isEqualTo("test-token");
        server.verify();
    }
}
