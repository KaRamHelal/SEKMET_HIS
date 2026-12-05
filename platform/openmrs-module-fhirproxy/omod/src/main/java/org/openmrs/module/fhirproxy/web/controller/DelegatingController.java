/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.fhirproxy.web.controller;

import org.openmrs.module.fhirproxy.Config;
import org.openmrs.module.fhirproxy.FhirProxyUtils;
import org.openmrs.module.fhirproxy.web.ProxyWebConstants;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.HttpStatusCodeException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.util.UriComponentsBuilder;

import javax.servlet.http.HttpServletRequest;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.URLDecoder;
import java.net.URLEncoder;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Semaphore;
import java.util.regex.Pattern;

import static java.nio.charset.StandardCharsets.UTF_8;
import static java.util.Base64.getEncoder;

/**
 * Proxies the canonical POST _search requests for ChargeItemDefinition, InventoryItem and Invoice
 * to the configured external FHIR API.
 */
@RestController("delegatingController")
public class DelegatingController {
	
	private static final Set<String> SAFE_RESPONSE_HEADERS = new HashSet<>(Arrays.asList("content-type"));
	
	private static final Pattern SAFE_REQUEST_ID = Pattern.compile("[A-Za-z0-9._-]{1,64}");
	
	private static final int MAX_REQUEST_BYTES = 8192;
	
	private final Semaphore admission = new Semaphore(4, true);
	
	private final Object rateLock = new Object();
	
	private double availableTokens = 10;
	
	private long lastRefillNanos = System.nanoTime();
	
	private int configuredBurst = 10;
	
	private RestTemplate restTemplate;
	
	private static final Logger LOG = LoggerFactory.getLogger(DelegatingController.class);
	
	public DelegatingController() {
	}
	
	DelegatingController(RestTemplate restTemplate) {
		this.restTemplate = restTemplate;
	}
	
	@PostMapping(ProxyWebConstants.PATH_DELEGATE)
	public ResponseEntity<byte[]> delegate(HttpServletRequest request) throws IOException {
		return delegate(request, FhirProxyUtils.getConfig());
	}
	
	ResponseEntity<byte[]> delegate(HttpServletRequest request, Config cfg) throws IOException {
		LOG.debug("Delegating to external API to process FHIR request -> {}", request.getRequestURI());
		final String requestId = validatedRequestId(request);
		if (!tryAcquire(cfg.getMaxConcurrentRequests())) {
			return boundedError(HttpStatus.SERVICE_UNAVAILABLE, "SRX_FHIR_PROXY_CONCURRENCY_LIMIT", "1", requestId);
		}
		try {
			if (!consumeRateToken(cfg.getRequestsPerMinute(), cfg.getRequestBurst())) {
				return boundedError(HttpStatus.TOO_MANY_REQUESTS, "SRX_FHIR_PROXY_RATE_LIMIT", "1", requestId);
			}
			
			final String resource = request.getAttribute(ProxyWebConstants.ATTRIB_RESOURCE_NAME).toString();
			String url = cfg.getBaseUrl() + "/" + resource + "/_search";
			
			if (LOG.isDebugEnabled()) {
				LOG.debug("Requesting resource at -> {}", url);
			}
			
			UriComponentsBuilder urlBuilder = UriComponentsBuilder.fromHttpUrl(url);
			final String auth = getEncoder().encodeToString((cfg.getUsername() + ":" + cfg.getPassword()).getBytes(UTF_8));
			HttpHeaders headers = new HttpHeaders();
			headers.add(HttpHeaders.AUTHORIZATION, "Basic " + auth);
			headers.add(HttpHeaders.CONTENT_TYPE, request.getContentType());
			final String accept = request.getHeader(HttpHeaders.ACCEPT);
			if (accept != null && accept.length() <= 256) {
				headers.add(HttpHeaders.ACCEPT, accept);
			}
			if (requestId != null) {
				headers.add("X-Request-ID", requestId);
			}
			byte[] body = readBoundedForm(request);
			if (body == null) {
				return boundedError(HttpStatus.valueOf(413), "SRX_FHIR_PROXY_REQUEST_TOO_LARGE", null, requestId);
			}
			
			try {
				ResponseEntity<byte[]> responseEntity = getRestTemplate(cfg).exchange(urlBuilder.encode().toUriString(),
				    HttpMethod.POST, new HttpEntity<>(body, headers), byte[].class);
				return new ResponseEntity<>(responseEntity.getBody(),
				        safeResponseHeaders(responseEntity.getHeaders(), requestId), responseEntity.getStatusCode());
			}
			catch (HttpStatusCodeException statusException) {
				LOG.warn("External FHIR API rejected a request within the bounded proxy transport");
				return boundedError(HttpStatus.valueOf(statusException.getRawStatusCode()),
				    "SRX_FHIR_PROXY_UPSTREAM_REJECTED", null, requestId);
			}
			catch (RestClientException transportException) {
				LOG.warn("External FHIR API request failed within the bounded proxy transport");
				return boundedError(HttpStatus.SERVICE_UNAVAILABLE, "SRX_FHIR_PROXY_UPSTREAM_UNAVAILABLE", "1", requestId);
			}
		}
		finally {
			admission.release();
		}
	}
	
	private HttpHeaders safeResponseHeaders(HttpHeaders responseHeaders, String requestId) {
		HttpHeaders safeHeaders = new HttpHeaders();
		if (responseHeaders != null) {
			responseHeaders.forEach((key, value) -> {
				if (SAFE_RESPONSE_HEADERS.contains(key.toLowerCase(Locale.ROOT))) {
					safeHeaders.put(key, value);
				}
			});
		}
		// These are boundary-owned and cannot be weakened by an upstream response.
		safeHeaders.set(HttpHeaders.CACHE_CONTROL, "private, no-store, max-age=0");
		safeHeaders.set(HttpHeaders.PRAGMA, "no-cache");
		if (requestId != null) {
			safeHeaders.set("X-Request-ID", requestId);
		}
		return safeHeaders;
	}
	
	private String validatedRequestId(HttpServletRequest request) {
		String requestId = request.getHeader("X-Request-ID");
		return requestId != null && SAFE_REQUEST_ID.matcher(requestId).matches() ? requestId : null;
	}
	
	private synchronized RestTemplate getRestTemplate(Config cfg) {
		if (restTemplate == null) {
			SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
			requestFactory.setConnectTimeout(cfg.getConnectTimeoutMillis());
			requestFactory.setReadTimeout(cfg.getRequestTimeoutMillis());
			restTemplate = new RestTemplate(requestFactory);
		}
		return restTemplate;
	}
	
	private byte[] readBoundedForm(HttpServletRequest request) throws IOException {
		if (request.getContentLength() > MAX_REQUEST_BYTES) {
			return null;
		}
		ByteArrayOutputStream output = new ByteArrayOutputStream();
		boolean first = true;
		// The contract is the form body. The servlet merges URL query parameters into the
		// same map ahead of body values; the O3 fetch client adds `_summary=data` to every
		// FHIR URL, and the facade rejects any parameter it does not own. Forward the body only.
		Map<String, Integer> queryCounts = queryParameterCounts(request.getQueryString());
		for (Map.Entry<String, String[]> entry : request.getParameterMap().entrySet()) {
			String[] values = entry.getValue();
			int skip = queryCounts.getOrDefault(entry.getKey(), 0);
			if (values != null && skip > 0) {
				if (skip >= values.length) {
					continue;
				}
				values = Arrays.copyOfRange(values, skip, values.length);
			}
			if (values == null || values.length == 0) {
				values = new String[] { "" };
			}
			for (String value : values) {
				if (!first && !writeBounded(output, "&")) {
					return null;
				}
				if (!writeBounded(output, URLEncoder.encode(entry.getKey(), UTF_8.name())) || !writeBounded(output, "=")
				        || !writeBounded(output, URLEncoder.encode(value == null ? "" : value, UTF_8.name()))) {
					return null;
				}
				first = false;
			}
		}
		return output.toByteArray();
	}
	
	private static Map<String, Integer> queryParameterCounts(String queryString) throws IOException {
		Map<String, Integer> counts = new HashMap<>();
		if (queryString == null || queryString.isEmpty()) {
			return counts;
		}
		for (String pair : queryString.split("&")) {
			if (pair.isEmpty()) {
				continue;
			}
			int separator = pair.indexOf('=');
			String name = URLDecoder.decode(separator < 0 ? pair : pair.substring(0, separator), UTF_8.name());
			counts.merge(name, 1, Integer::sum);
		}
		return counts;
	}
	
	private boolean writeBounded(ByteArrayOutputStream output, String value) throws IOException {
		byte[] encoded = value.getBytes(UTF_8);
		if (output.size() + encoded.length > MAX_REQUEST_BYTES) {
			return false;
		}
		output.write(encoded);
		return true;
	}
	
	private boolean tryAcquire(int maximum) {
		if (maximum != 4) {
			throw new IllegalStateException("FHIR Proxy maximum concurrency must remain 4");
		}
		return admission.tryAcquire();
	}
	
	private boolean consumeRateToken(int requestsPerMinute, int burst) {
		synchronized(rateLock){if(requestsPerMinute!=60||burst!=10){throw new IllegalStateException("FHIR Proxy rate policy must remain 60 requests per minute with burst 10");}long now=System.nanoTime();if(configuredBurst!=burst){configuredBurst=burst;availableTokens=burst;}double refill=(now-lastRefillNanos)*(requestsPerMinute/60.0d)/1_000_000_000.0d;availableTokens=Math.min(burst,availableTokens+refill);lastRefillNanos=now;if(availableTokens<1.0d){return false;}availableTokens-=1.0d;return true;}
	}
	
	private ResponseEntity<byte[]> boundedError(HttpStatus status, String code, String retryAfter, String requestId) {
		HttpHeaders headers = new HttpHeaders();
		headers.set(HttpHeaders.CACHE_CONTROL, "private, no-store, max-age=0");
		headers.set(HttpHeaders.PRAGMA, "no-cache");
		headers.setContentType(org.springframework.http.MediaType.valueOf("application/fhir+json"));
		if (retryAfter != null) {
			headers.set(HttpHeaders.RETRY_AFTER, retryAfter);
		}
		if (requestId != null) {
			headers.set("X-Request-ID", requestId);
		}
		String issueCode = status == HttpStatus.TOO_MANY_REQUESTS || status == HttpStatus.SERVICE_UNAVAILABLE ? "throttled"
		        : "processing";
		String outcome = "{\"resourceType\":\"OperationOutcome\",\"issue\":[{\"severity\":\"error\"," + "\"code\":\""
		        + issueCode + "\",\"diagnostics\":\"" + code + "\"}]}";
		return new ResponseEntity<>(outcome.getBytes(UTF_8), headers, status);
	}
}
