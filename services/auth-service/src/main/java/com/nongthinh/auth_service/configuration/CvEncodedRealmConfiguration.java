package com.nongthinh.auth_service.configuration;

import java.net.URI;
import java.net.http.HttpClient;
import java.time.Duration;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.RequestEntity;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.http.converter.FormHttpMessageConverter;
import org.springframework.security.oauth2.client.endpoint.OAuth2AccessTokenResponseClient;
import org.springframework.security.oauth2.client.endpoint.OAuth2AuthorizationCodeGrantRequest;
import org.springframework.security.oauth2.client.endpoint.RestClientAuthorizationCodeTokenResponseClient;
import org.springframework.security.oauth2.client.http.OAuth2ErrorResponseErrorHandler;
import org.springframework.security.oauth2.client.registration.ClientRegistration;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;
import org.springframework.security.oauth2.client.registration.ClientRegistrations;
import org.springframework.security.oauth2.client.registration.InMemoryClientRegistrationRepository;
import org.springframework.security.oauth2.client.oidc.userinfo.OidcUserService;
import org.springframework.security.oauth2.client.userinfo.DefaultOAuth2UserService;
import org.springframework.security.oauth2.client.userinfo.OAuth2UserRequest;
import org.springframework.security.oauth2.client.userinfo.OAuth2UserRequestEntityConverter;
import org.springframework.security.oauth2.core.http.converter.OAuth2AccessTokenResponseHttpMessageConverter;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.util.DefaultUriBuilderFactory;

@Configuration(proxyBeanMethods = false)
@ConditionalOnProperty(name = "nongthinh.oidc.encoded", havingValue = "true")
class CvEncodedRealmConfiguration {
    @Bean
    ClientRegistrationRepository encodedRealmRegistrations(
            @Value("${spring.security.oauth2.client.provider.keycloak.issuer-uri}") String issuer,
            @Value("${spring.security.oauth2.client.registration.keycloak.client-id}") String clientId,
            @Value("${spring.security.oauth2.client.registration.keycloak.client-secret}") String clientSecret,
            @Value("${spring.security.oauth2.client.registration.keycloak.redirect-uri}") String redirectUri) {
        URI endpoint = URI.create(issuer + "/.well-known/openid-configuration");
        var document = RestClient.builder().requestFactory(requestFactory()).build().get()
                .uri(endpoint).retrieve().body(new ParameterizedTypeReference<Map<String, Object>>() {});
        return new InMemoryClientRegistrationRepository(registration(document, issuer, clientId, clientSecret, redirectUri));
    }

    static ClientRegistration registration(Map<String, Object> document, String issuer,
            String clientId, String clientSecret, String redirectUri) {
        if (document == null || !issuer.equals(document.get("issuer"))) {
            throw new IllegalStateException("Unexpected issuer in OIDC discovery");
        }
        return ClientRegistrations.fromOidcConfiguration(document).registrationId("keycloak")
                .clientId(clientId).clientSecret(clientSecret).redirectUri(redirectUri)
                .scope("openid").build();
    }

    OAuth2AccessTokenResponseClient<OAuth2AuthorizationCodeGrantRequest> encodedRealmTokenClient() {
        var client = new RestClientAuthorizationCodeTokenResponseClient();
        client.setRestClient(tokenRestClientBuilder().build());
        return client;
    }

    OidcUserService encodedRealmUserService() {
        var delegate = new DefaultOAuth2UserService();
        delegate.setRequestEntityConverter(CvEncodedRealmConfiguration::encodedUserInfoRequest);
        var rest = new RestTemplate(requestFactory());
        rest.setErrorHandler(new OAuth2ErrorResponseErrorHandler());
        delegate.setRestOperations(rest);
        var service = new OidcUserService();
        service.setOauth2UserService(delegate);
        return service;
    }

    static RequestEntity<?> encodedUserInfoRequest(OAuth2UserRequest request) {
        var original = new OAuth2UserRequestEntityConverter().convert(request);
        var raw = request.getClientRegistration().getProviderDetails().getUserInfoEndpoint().getUri();
        return new RequestEntity<>(original.getBody(), original.getHeaders(), original.getMethod(), URI.create(raw));
    }

    static RestClient.Builder tokenRestClientBuilder() {
        var uriFactory = new DefaultUriBuilderFactory();
        // Provider metadata already carries an encoded path and no client-provided URI variables.
        uriFactory.setEncodingMode(DefaultUriBuilderFactory.EncodingMode.NONE);
        return RestClient.builder().requestFactory(requestFactory()).uriBuilderFactory(uriFactory)
                .configureMessageConverters(converters -> {
                    converters.addCustomConverter(new FormHttpMessageConverter());
                    converters.addCustomConverter(new OAuth2AccessTokenResponseHttpMessageConverter());
                }).defaultStatusHandler(new OAuth2ErrorResponseErrorHandler());
    }

    private static JdkClientHttpRequestFactory requestFactory() {
        var http = HttpClient.newBuilder().followRedirects(HttpClient.Redirect.NEVER)
                .connectTimeout(Duration.ofSeconds(8)).build();
        var factory = new JdkClientHttpRequestFactory(http);
        factory.setReadTimeout(Duration.ofSeconds(10));
        return factory;
    }
}
