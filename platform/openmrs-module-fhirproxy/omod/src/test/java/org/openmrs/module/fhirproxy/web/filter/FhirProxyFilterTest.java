package org.openmrs.module.fhirproxy.web.filter;

import static org.junit.Assert.assertEquals;
import static org.mockito.Mockito.when;
import static org.openmrs.module.fhirproxy.web.ProxyWebConstants.ATTRIB_RESOURCE_NAME;
import static org.openmrs.module.fhirproxy.web.ProxyWebConstants.PATH_DELEGATE;
import static org.openmrs.module.fhirproxy.web.ProxyWebConstants.REQ_ROOT_PATH;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;

import javax.servlet.FilterChain;
import javax.servlet.RequestDispatcher;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;

import org.junit.Assert;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.mockito.Mock;
import org.mockito.Mockito;
import org.openmrs.api.context.Context;
import org.openmrs.api.context.ContextAuthenticationException;
import org.openmrs.module.fhirproxy.Config;
import org.openmrs.module.fhirproxy.Constants;
import org.openmrs.module.fhirproxy.FhirProxyUtils;
import org.powermock.api.mockito.PowerMockito;
import org.powermock.core.classloader.annotations.PowerMockIgnore;
import org.powermock.core.classloader.annotations.PrepareForTest;
import org.powermock.modules.junit4.PowerMockRunner;

@RunWith(PowerMockRunner.class)
@PrepareForTest({ FhirProxyUtils.class, Context.class })
@PowerMockIgnore({ "javax.management.*", "javax.script.*" })
public class FhirProxyFilterTest {
	
	@Mock
	private Config mockConfig;
	
	@Mock
	private HttpServletRequest mockRequest;
	
	@Mock
	private HttpServletResponse mockResponse;
	
	@Mock
	private FilterChain mockChain;
	
	@Mock
	private RequestDispatcher mockDispatcher;
	
	private FhirProxyFilter filter;
	
	@Before
	public void setup() throws IOException {
		PowerMockito.mockStatic(FhirProxyUtils.class);
		PowerMockito.mockStatic(Context.class);
		when(FhirProxyUtils.getConfig()).thenReturn(mockConfig);
		when(Context.isAuthenticated()).thenReturn(true);
		filter = new FhirProxyFilter();
	}
	
	@Test
	public void doFilter_shouldForwardOnlyTheCanonicalPostSearch() throws Exception {
		final String uri = REQ_ROOT_PATH + Constants.RES_CHARGE_ITEM + "/_search";
		final String privName1 = "priv-1";
		final String privName2 = "priv-2";
		configureCanonicalRequest(uri);
		when(mockConfig.getChargeItemPrivileges()).thenReturn(Arrays.asList(privName1, privName2));
		
		filter.doFilter(mockRequest, mockResponse, mockChain);
		
		Mockito.verify(mockRequest).setAttribute(ATTRIB_RESOURCE_NAME, Constants.RES_CHARGE_ITEM);
		Mockito.verify(mockDispatcher).forward(mockRequest, mockResponse);
		PowerMockito.verifyStatic(Context.class);
		Context.requirePrivilege(privName1);
		Context.requirePrivilege(privName2);
	}
	
	@Test
	public void doFilter_shouldForwardInvoiceSearchWithItsOwnPrivilege() throws Exception {
		final String uri = REQ_ROOT_PATH + Constants.RES_INVOICE + "/_search";
		final String privilege = "Get Invoice";
		configureCanonicalRequest(uri);
		when(mockConfig.getInvoicePrivileges()).thenReturn(Arrays.asList(privilege));
		
		filter.doFilter(mockRequest, mockResponse, mockChain);
		
		Mockito.verify(mockRequest).setAttribute(ATTRIB_RESOURCE_NAME, Constants.RES_INVOICE);
		Mockito.verify(mockDispatcher).forward(mockRequest, mockResponse);
		PowerMockito.verifyStatic(Context.class);
		Context.requirePrivilege(privilege);
	}
	
	@Test
	public void doFilter_shouldRejectGetSearch() throws Exception {
		final String uri = REQ_ROOT_PATH + Constants.RES_INVENTORY_ITEM + "/_search";
		when(mockConfig.isExternalApiEnabled()).thenReturn(true);
		when(mockRequest.getRequestURI()).thenReturn(uri);
		when(mockRequest.getMethod()).thenReturn("GET");
		
		filter.doFilter(mockRequest, mockResponse, mockChain);
		
		Mockito.verify(mockResponse).setHeader("Allow", "POST");
		Mockito.verify(mockResponse).sendError(HttpServletResponse.SC_METHOD_NOT_ALLOWED);
		Mockito.verifyNoInteractions(mockDispatcher);
	}
	
	@Test
	public void doFilter_shouldRejectNonFormPost() throws Exception {
		final String uri = REQ_ROOT_PATH + Constants.RES_INVENTORY_ITEM + "/_search";
		when(mockConfig.isExternalApiEnabled()).thenReturn(true);
		when(mockRequest.getRequestURI()).thenReturn(uri);
		when(mockRequest.getMethod()).thenReturn("POST");
		when(mockRequest.getContentType()).thenReturn("application/json");
		
		filter.doFilter(mockRequest, mockResponse, mockChain);
		
		Mockito.verify(mockResponse).sendError(HttpServletResponse.SC_UNSUPPORTED_MEDIA_TYPE);
		Mockito.verifyNoInteractions(mockDispatcher);
	}
	
	@Test
	public void doFilter_shouldRejectNonSearchPath() throws Exception {
		final String uri = REQ_ROOT_PATH + Constants.RES_INVENTORY_ITEM + "/an-id";
		when(mockConfig.isExternalApiEnabled()).thenReturn(true);
		when(mockRequest.getRequestURI()).thenReturn(uri);
		
		filter.doFilter(mockRequest, mockResponse, mockChain);
		
		Mockito.verify(mockResponse).sendError(HttpServletResponse.SC_NOT_FOUND);
		Mockito.verifyNoInteractions(mockDispatcher);
	}
	
	@Test
	public void doFilter_shouldSkipDelegationIfExternalApiIsNotEnabled() throws Exception {
		filter.doFilter(mockRequest, mockResponse, mockChain);
		Mockito.verify(mockChain).doFilter(mockRequest, mockResponse);
		Mockito.verifyNoInteractions(mockDispatcher);
	}
	
	@Test
	public void doFilter_shouldSkipDelegationIfContextIsNotAuthenticated() throws Exception {
		when(Context.isAuthenticated()).thenReturn(false);
		when(mockConfig.isExternalApiEnabled()).thenReturn(true);
		filter.doFilter(mockRequest, mockResponse, mockChain);
		Mockito.verify(mockChain).doFilter(mockRequest, mockResponse);
		Mockito.verifyNoInteractions(mockDispatcher);
	}
	
	@Test
	public void doFilter_shouldFailIfChargeItemPrivilegesIsNull() {
		final String uri = REQ_ROOT_PATH + Constants.RES_CHARGE_ITEM + "/_search";
		configureCanonicalRequest(uri);
		
		Exception ex = Assert.assertThrows(ContextAuthenticationException.class,
		    () -> filter.doFilter(mockRequest, mockResponse, mockChain));
		
		assertEquals(
		    "Fhir Proxy module requires privileges for charge item definition when external FHIR API " + "is enabled",
		    ex.getMessage());
	}
	
	@Test
	public void doFilter_shouldFailIfChargeItemPrivilegesIsEmpty() {
		final String uri = REQ_ROOT_PATH + Constants.RES_CHARGE_ITEM + "/_search";
		configureCanonicalRequest(uri);
		when(mockConfig.getChargeItemPrivileges()).thenReturn(new ArrayList<>());
		
		Exception ex = Assert.assertThrows(ContextAuthenticationException.class,
		    () -> filter.doFilter(mockRequest, mockResponse, mockChain));
		
		assertEquals(
		    "Fhir Proxy module requires privileges for charge item definition when external FHIR API " + "is enabled",
		    ex.getMessage());
	}
	
	@Test
	public void doFilter_shouldFailIfInventoryPrivilegesIsNull() {
		final String uri = REQ_ROOT_PATH + Constants.RES_INVENTORY_ITEM + "/_search";
		configureCanonicalRequest(uri);
		
		Exception ex = Assert.assertThrows(ContextAuthenticationException.class,
		    () -> filter.doFilter(mockRequest, mockResponse, mockChain));
		
		assertEquals("Fhir Proxy module requires privileges for inventory item when external FHIR API is enabled",
		    ex.getMessage());
	}
	
	@Test
	public void doFilter_shouldFailIfInventoryPrivilegesIsEmpty() {
		final String uri = REQ_ROOT_PATH + Constants.RES_INVENTORY_ITEM + "/_search";
		configureCanonicalRequest(uri);
		when(mockConfig.getInventoryItemPrivileges()).thenReturn(new ArrayList<>());
		
		Exception ex = Assert.assertThrows(ContextAuthenticationException.class,
		    () -> filter.doFilter(mockRequest, mockResponse, mockChain));
		
		assertEquals("Fhir Proxy module requires privileges for inventory item when external FHIR API is enabled",
		    ex.getMessage());
	}
	
	@Test
	public void doFilter_shouldFailIfInvoicePrivilegesIsEmpty() {
		final String uri = REQ_ROOT_PATH + Constants.RES_INVOICE + "/_search";
		configureCanonicalRequest(uri);
		when(mockConfig.getInvoicePrivileges()).thenReturn(new ArrayList<>());
		
		Exception ex = Assert.assertThrows(ContextAuthenticationException.class,
		    () -> filter.doFilter(mockRequest, mockResponse, mockChain));
		
		assertEquals("Fhir Proxy module requires privileges for invoice when external FHIR API is enabled", ex.getMessage());
	}
	
	private void configureCanonicalRequest(String uri) {
		when(mockConfig.isExternalApiEnabled()).thenReturn(true);
		when(mockRequest.getRequestURI()).thenReturn(uri);
		when(mockRequest.getMethod()).thenReturn("POST");
		when(mockRequest.getContentType()).thenReturn("application/x-www-form-urlencoded;charset=UTF-8");
		when(mockRequest.getRequestDispatcher(PATH_DELEGATE)).thenReturn(mockDispatcher);
	}
}
