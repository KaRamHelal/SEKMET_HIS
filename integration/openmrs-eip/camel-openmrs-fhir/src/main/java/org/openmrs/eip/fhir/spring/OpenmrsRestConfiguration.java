package org.openmrs.eip.fhir.spring;

import static java.util.Base64.getEncoder;

import java.util.Collections;

import org.apache.camel.component.http.HttpClientConfigurer;
import org.apache.hc.client5.http.config.RequestConfig;
import org.apache.hc.core5.http.Header;
import org.apache.hc.core5.http.message.BasicHeader;
import org.apache.hc.core5.util.Timeout;
import org.openmrs.eip.fhir.security.TokenCache;
import org.openmrs.eip.fhir.security.TokenInfo;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.ComponentScan;
import org.springframework.context.annotation.Configuration;

@Configuration
@ComponentScan("org.openmrs.eip.fhir")
public class OpenmrsRestConfiguration {
	
	@Value("${openmrs.baseUrl}")
	private String baseUrl;
	
	@Value("${openmrs.username}")
	private String openmrsUsername;
	
	@Value("${openmrs.password}")
	private String openmrsPassword;
	
	@Value("${eip.crossApplication.connectTimeoutMillis:10000}")
	private int connectTimeoutMillis;
	
	@Value("${eip.crossApplication.requestTimeoutMillis:30000}")
	private int requestTimeoutMillis;
	
	@Value("${oauth.enabled:false}")
	private boolean isOauthEnabled;
	
	public boolean isOauthEnabled() {
		return isOauthEnabled;
	}
	
	@Autowired
	private TokenCache tokenCache;
	
	public HttpClientConfigurer createHttpClientConfigurer() {
		return clientBuilder -> {
			if (connectTimeoutMillis != 10000 || requestTimeoutMillis != 30000) {
				throw new IllegalStateException("Cross-application calls require the canonical 10000/30000 ms policy");
			}
			clientBuilder.setDefaultRequestConfig(
			    RequestConfig.custom().setConnectionRequestTimeout(Timeout.ofMilliseconds(requestTimeoutMillis))
			            .setConnectTimeout(Timeout.ofMilliseconds(connectTimeoutMillis))
			            .setResponseTimeout(Timeout.ofMilliseconds(requestTimeoutMillis)).build());
			if (isOauthEnabled) {
				TokenInfo tokenInfo = tokenCache.getTokenInfo();
				Header header = new BasicHeader("Authorization", "Bearer " + tokenInfo.getAccessToken());
				clientBuilder.setDefaultHeaders(Collections.singleton(header));
			} else if (openmrsUsername != null && openmrsPassword != null) {
				String auth = openmrsUsername + ":" + openmrsPassword;
				String base64Auth = getEncoder().encodeToString(auth.getBytes());
				Header header = new BasicHeader("Authorization", "Basic " + base64Auth);
				clientBuilder.setDefaultHeaders(Collections.singleton(header));
			} else {
				throw new IllegalStateException("Authentication credentials are not provided");
			}
		};
	}
}
