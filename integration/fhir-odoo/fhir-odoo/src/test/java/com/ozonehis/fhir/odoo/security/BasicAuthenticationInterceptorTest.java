/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.security;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.odoojava.api.Session;
import com.ozonehis.fhir.odoo.SessionHolder;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.concurrent.Semaphore;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.test.util.ReflectionTestUtils;

@ExtendWith(MockitoExtension.class)
class BasicAuthenticationInterceptorTest {

    @InjectMocks
    private BasicAuthenticationInterceptor interceptor;

    private HttpServletRequest request;

    private HttpServletResponse response;

    private StringWriter responseBody;

    @BeforeEach
    void setUp() throws IOException {
        request = mock(HttpServletRequest.class);
        response = mock(HttpServletResponse.class);
        responseBody = new StringWriter();
        org.mockito.Mockito.lenient().when(response.getWriter()).thenReturn(new PrintWriter(responseBody));
        SessionHolder.clear();
    }

    @AfterEach
    void tearDown() {
        SessionHolder.clear();
    }

    @Test
    @DisplayName("Should reject a request with no Authorization header")
    void shouldRejectRequestWithoutAuthorizationHeader() throws IOException {
        when(request.getRequestURI()).thenReturn("/odoo/fhir/R4/ChargeItemDefinition");
        when(request.getHeader("X-Request-ID")).thenReturn(null);
        when(request.getHeader("Authorization")).thenReturn(null);

        assertFalse(interceptor.authenticate(request, response));
        verify(response).setStatus(HttpServletResponse.SC_UNAUTHORIZED);
        assertTrue(responseBody.toString().contains("SRX_ODOO_AUTH_REQUIRED"));
    }

    @Test
    @DisplayName("Should reject a non-Basic Authorization header")
    void shouldRejectNonBasicAuthorizationHeader() throws IOException {
        when(request.getRequestURI()).thenReturn("/odoo/fhir/R4/InventoryItem");
        when(request.getHeader("X-Request-ID")).thenReturn(null);
        when(request.getHeader("Authorization")).thenReturn("Bearer some-token");

        assertFalse(interceptor.authenticate(request, response));
        verify(response).setStatus(HttpServletResponse.SC_UNAUTHORIZED);
    }

    @Test
    @DisplayName("Should serve the capability statement without credentials")
    void shouldAllowMetadataWithoutCredentials() throws IOException {
        when(request.getRequestURI()).thenReturn("/odoo/fhir/R4/metadata");

        assertTrue(interceptor.authenticate(request, response));
    }

    @Test
    @DisplayName("Should serve well-known without credentials")
    void shouldAllowWellKnownWithoutCredentials() throws IOException {
        when(request.getRequestURI()).thenReturn("/odoo/fhir/R4/.well-known/smart-configuration");

        assertTrue(interceptor.authenticate(request, response));
    }

    /**
     * The regression test for the authentication bypass. The holder used to be a process-wide
     * singleton and the interceptor returned early whenever a session existed, so every request
     * after the first successful login was served with no credential check. An active session on
     * this thread must not authenticate a request that presents no credentials.
     */
    @Test
    @DisplayName("Should still demand credentials when a session is already bound to the thread")
    void shouldNotHonourAnExistingSessionInPlaceOfCredentials() throws IOException {
        Session existing = mock(Session.class);
        SessionHolder.setOdooSession(existing);

        when(request.getRequestURI()).thenReturn("/odoo/fhir/R4/ChargeItemDefinition");
        when(request.getHeader("X-Request-ID")).thenReturn(null);
        when(request.getHeader("Authorization")).thenReturn(null);

        assertFalse(interceptor.authenticate(request, response));
        verify(response).setStatus(HttpServletResponse.SC_UNAUTHORIZED);
    }

    @Test
    @DisplayName("Should drop an inherited session before serving a request")
    void shouldClearInheritedSessionAtStartOfRequest() throws IOException {
        SessionHolder.setOdooSession(mock(Session.class));

        when(request.getRequestURI()).thenReturn("/odoo/fhir/R4/metadata");
        interceptor.authenticate(request, response);

        assertFalse(SessionHolder.isSessionActive());
    }

    @Test
    void shouldRejectMalformedBasicEncodingWithANoStoreFhirOutcome() throws IOException {
        when(request.getRequestURI()).thenReturn("/odoo/fhir/R4/Invoice");
        when(request.getHeader("X-Request-ID")).thenReturn(null);
        when(request.getHeader("Authorization")).thenReturn("Basic !!!");

        assertFalse(interceptor.authenticate(request, response));

        verify(response).setHeader("Cache-Control", "private, no-store, max-age=0");
        verify(response).setContentType("application/fhir+json");
        assertTrue(responseBody.toString().contains("\"resourceType\":\"OperationOutcome\""));
    }

    @Test
    void shouldClearTheRequestSessionAfterProcessing() {
        SessionHolder.setOdooSession(mock(Session.class));

        interceptor.clearRequestSession();

        assertFalse(SessionHolder.isSessionActive());
    }

    @Test
    void shouldRejectBeforeOdooWhenTheInternalAdmissionCeilingIsFull() throws IOException {
        Semaphore admission = (Semaphore) ReflectionTestUtils.getField(interceptor, "admission");
        assertTrue(admission != null && admission.tryAcquire(4));
        when(request.getRequestURI()).thenReturn("/odoo/fhir/R4/Invoice");
        when(request.getHeader("X-Request-ID")).thenReturn(null);
        when(request.getHeader("Authorization"))
                .thenReturn("Basic "
                        + Base64.getEncoder()
                                .encodeToString("user:password".getBytes(StandardCharsets.UTF_8)));

        assertFalse(interceptor.authenticate(request, response));

        verify(response).setStatus(HttpServletResponse.SC_SERVICE_UNAVAILABLE);
        assertTrue(responseBody.toString().contains("SRX_FHIR_ODOO_CONCURRENCY_LIMIT"));
    }
}
