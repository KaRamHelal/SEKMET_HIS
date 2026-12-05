package org.openmrs.module.fhirproxy.web.controller;

import static java.nio.charset.StandardCharsets.UTF_8;
import static java.util.Base64.getEncoder;
import static org.hamcrest.CoreMatchers.is;
import static org.junit.Assert.assertArrayEquals;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.http.HttpMethod.POST;

import java.io.IOException;

import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.ErrorCollector;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.MockitoAnnotations;
import org.openmrs.module.fhirproxy.Config;
import org.openmrs.module.fhirproxy.web.ProxyWebConstants;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestTemplate;

public class DelegatingControllerTest {
	
	private static final String BASE_URL = "http://test.test";
	
	private static final String USERNAME = "test-user";
	
	private static final String PASSWORD = "test-password";
	
	private static final String RESOURCE = "InventoryItem";
	
	@Mock
	private RestTemplate mockTemplate;
	
	@Mock
	private Config mockConfig;
	
	private DelegatingController controller;
	
	private MockHttpServletRequest request;
	
	@Rule
	public ErrorCollector errors = new ErrorCollector();
	
	@Before
	public void setup() throws IOException {
		MockitoAnnotations.initMocks(this);
		when(mockConfig.getBaseUrl()).thenReturn(BASE_URL);
		when(mockConfig.getUsername()).thenReturn(USERNAME);
		when(mockConfig.getPassword()).thenReturn(PASSWORD);
		when(mockConfig.getConnectTimeoutMillis()).thenReturn(10000);
		when(mockConfig.getRequestTimeoutMillis()).thenReturn(30000);
		when(mockConfig.getMaxConcurrentRequests()).thenReturn(4);
		when(mockConfig.getRequestsPerMinute()).thenReturn(60);
		when(mockConfig.getRequestBurst()).thenReturn(10);
		controller = new DelegatingController(mockTemplate);
		request = new MockHttpServletRequest("POST", "/module/fhirproxy/delegate.htm");
		request.setAttribute(ProxyWebConstants.ATTRIB_RESOURCE_NAME, RESOURCE);
		request.setContentType("application/x-www-form-urlencoded;charset=UTF-8");
	}
	
	@Test
	public void delegate_shouldPostTheFormBodyAndSafeHeadersToTheExternalApi() throws Exception {
		final byte[] expectedJson = "{}".getBytes(UTF_8);
		final byte[] form = ("code=abc&location=def&identifier=https%3A%2F%2Fsekmet-his.org%2Ffhir%2Fidentifier%2F"
		        + "odoo-account-move-name%7CC6BL%2F2026%2F00005&date=ge2026-09-05&date=le2026-09-06").getBytes(UTF_8);
		final String url = BASE_URL + "/" + RESOURCE + "/_search";
		ArgumentCaptor<HttpEntity> httpEntityCaptor = ArgumentCaptor.forClass(HttpEntity.class);
		request.addHeader(HttpHeaders.ACCEPT, "application/fhir+json");
		request.addHeader("X-Request-ID", "invoice-search-1");
		request.addParameter("code", "abc");
		request.addParameter("location", "def");
		request.addParameter("identifier", "https://sekmet-his.org/fhir/identifier/odoo-account-move-name|C6BL/2026/00005");
		request.addParameter("date", "ge2026-09-05", "le2026-09-06");
		when(mockTemplate.exchange(eq(url), eq(POST), httpEntityCaptor.capture(), eq(byte[].class)))
		        .thenReturn(ResponseEntity.ok(expectedJson));
		
		ResponseEntity<byte[]> response = controller.delegate(request, mockConfig);
		
		checkArrayEquals("response body", expectedJson, response.getBody());
		HttpEntity<byte[]> forwarded = httpEntityCaptor.getValue();
		checkArrayEquals("forwarded form", form, forwarded.getBody());
		errors.checkThat("forwarded content type", forwarded.getHeaders().getFirst(HttpHeaders.CONTENT_TYPE),
		    is("application/x-www-form-urlencoded;charset=UTF-8"));
		errors.checkThat("forwarded accept", forwarded.getHeaders().getFirst(HttpHeaders.ACCEPT),
		    is("application/fhir+json"));
		errors.checkThat("server authorization", forwarded.getHeaders().getFirst(HttpHeaders.AUTHORIZATION),
		    is("Basic " + getEncoder().encodeToString((USERNAME + ":" + PASSWORD).getBytes(UTF_8))));
		errors.checkThat("forwarded request id", forwarded.getHeaders().getFirst("X-Request-ID"), is("invoice-search-1"));
		errors.checkThat("response request id", response.getHeaders().getFirst("X-Request-ID"), is("invoice-search-1"));
	}
	
	@Test
	public void delegate_shouldForwardOnlyTheFormBodyAndNotUrlQueryParameters() throws Exception {
		final String url = BASE_URL + "/" + RESOURCE + "/_search";
		ArgumentCaptor<HttpEntity> httpEntityCaptor = ArgumentCaptor.forClass(HttpEntity.class);
		// The O3 fetch client appends _summary=data to every FHIR URL; the servlet merges query
		// values ahead of body values under the same name.
		request.setQueryString("_summary=data&code=from-query");
		request.addParameter("_summary", "data");
		request.addParameter("code", "from-query", "abc");
		request.addParameter("location", "def");
		when(mockTemplate.exchange(eq(url), eq(POST), httpEntityCaptor.capture(), eq(byte[].class)))
		        .thenReturn(ResponseEntity.ok("{}".getBytes(UTF_8)));

		controller.delegate(request, mockConfig);

		HttpEntity<byte[]> forwarded = httpEntityCaptor.getValue();
		checkArrayEquals("forwarded form", "code=abc&location=def".getBytes(UTF_8), forwarded.getBody());
	}

	@Test
	public void delegate_shouldRemoveHopByHopResponseHeaders() throws Exception {
		final byte[] expectedJson = "{}".getBytes(UTF_8);
		final String url = BASE_URL + "/" + RESOURCE + "/_search";
		HttpHeaders responseHeaders = new HttpHeaders();
		responseHeaders.add(HttpHeaders.TRANSFER_ENCODING, "chunked");
		responseHeaders.add(HttpHeaders.CONNECTION, "keep-alive");
		responseHeaders.add(HttpHeaders.CONTENT_TYPE, "application/fhir+json");
		responseHeaders.add(HttpHeaders.CACHE_CONTROL, "public, max-age=86400");
		responseHeaders.add(HttpHeaders.SET_COOKIE, "not-safe=true");
		when(mockTemplate.exchange(eq(url), eq(POST), org.mockito.ArgumentMatchers.any(HttpEntity.class), eq(byte[].class)))
		        .thenReturn(new ResponseEntity<>(expectedJson, responseHeaders, HttpStatus.OK));
		
		ResponseEntity<byte[]> response = controller.delegate(request, mockConfig);
		
		errors.checkThat("response status", response.getStatusCode(), is(HttpStatus.OK));
		checkArrayEquals("response body", expectedJson, response.getBody());
		errors.checkThat("transfer encoding removed", response.getHeaders().containsKey(HttpHeaders.TRANSFER_ENCODING),
		    is(false));
		errors.checkThat("connection removed", response.getHeaders().containsKey(HttpHeaders.CONNECTION), is(false));
		errors.checkThat("cookie removed", response.getHeaders().containsKey(HttpHeaders.SET_COOKIE), is(false));
		errors.checkThat("content type retained", response.getHeaders().containsKey(HttpHeaders.CONTENT_TYPE), is(true));
		errors.checkThat("cache control", response.getHeaders().getFirst(HttpHeaders.CACHE_CONTROL),
		    is("private, no-store, max-age=0"));
	}
	
	@Test
	public void delegate_shouldReturnExternalErrorBodyStatusAndSafeHeaders() throws Exception {
		final String url = BASE_URL + "/" + RESOURCE + "/_search";
		when(mockTemplate.exchange(eq(url), eq(POST), org.mockito.ArgumentMatchers.any(HttpEntity.class), eq(byte[].class)))
		        .thenThrow(new HttpClientErrorException(HttpStatus.BAD_REQUEST, "Bad Request", "Bad Request".getBytes(UTF_8),
		                UTF_8));
		
		ResponseEntity<byte[]> response = controller.delegate(request, mockConfig);
		
		errors.checkThat("response status", response.getStatusCode(), is(HttpStatus.BAD_REQUEST));
		errors.checkThat("upstream body hidden", new String(response.getBody(), UTF_8).contains("Bad Request"), is(false));
		errors.checkThat("bounded error retained",
		    new String(response.getBody(), UTF_8).contains("SRX_FHIR_PROXY_UPSTREAM_REJECTED"), is(true));
	}
	
	@Test
	public void delegate_shouldRejectAnOversizedSearchBeforeCallingTheExternalApi() throws Exception {
		request.setContent(new byte[8193]);
		
		ResponseEntity<byte[]> response = controller.delegate(request, mockConfig);
		
		errors.checkThat("response status", response.getStatusCode(), is(HttpStatus.valueOf(413)));
		errors.checkThat("cache control", response.getHeaders().getFirst(HttpHeaders.CACHE_CONTROL),
		    is("private, no-store, max-age=0"));
		errors.checkSucceeds(() -> {
			verifyNoInteractions(mockTemplate);
			return null;
		});
	}
	
	private void checkArrayEquals(String label, byte[] expected, byte[] actual) {
		errors.checkSucceeds(() -> {
			assertArrayEquals(label, expected, actual);
			return null;
		});
	}
}
