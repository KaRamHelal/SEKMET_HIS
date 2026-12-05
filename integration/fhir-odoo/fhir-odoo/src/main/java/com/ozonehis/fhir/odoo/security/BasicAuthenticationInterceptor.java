/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.security;

import ca.uhn.fhir.interceptor.api.Hook;
import ca.uhn.fhir.interceptor.api.Interceptor;
import ca.uhn.fhir.interceptor.api.Pointcut;
import com.odoojava.api.Session;
import com.ozonehis.fhir.FhirOdooConfig;
import com.ozonehis.fhir.odoo.SessionHolder;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.concurrent.Semaphore;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Slf4j
@SuppressWarnings("unused")
@Component
@Interceptor
public class BasicAuthenticationInterceptor {

    private static final String AUTH_OUTCOME =
            "{\"resourceType\":\"OperationOutcome\",\"issue\":[{\"severity\":\"error\","
                    + "\"code\":\"login\",\"details\":{\"coding\":[{\"system\":"
                    + "\"https://sekmet-his.org/fhir/CodeSystem/operation-outcome\","
                    + "\"code\":\"SRX_ODOO_AUTH_REQUIRED\"}]},"
                    + "\"diagnostics\":\"SRX_ODOO_AUTH_REQUIRED\"}]}";

    private static final String ADMISSION_OUTCOME =
            "{\"resourceType\":\"OperationOutcome\",\"issue\":[{\"severity\":\"error\","
                    + "\"code\":\"throttled\",\"diagnostics\":\"SRX_FHIR_ODOO_CONCURRENCY_LIMIT\"}]}";

    private static final java.util.regex.Pattern SAFE_CORRELATION_ID =
            java.util.regex.Pattern.compile("[A-Za-z0-9._-]{1,64}");

    private final Semaphore admission = new Semaphore(4, true);

    private final ThreadLocal<Boolean> admissionHeld = ThreadLocal.withInitial(() -> false);

    @Autowired
    private FhirOdooConfig fhirOdooConfig;

    @Hook(Pointcut.SERVER_INCOMING_REQUEST_PRE_PROCESSED)
    public boolean authenticate(HttpServletRequest request, HttpServletResponse response) throws IOException {
        response.setHeader("Cache-Control", "private, no-store, max-age=0");
        response.setHeader("Pragma", "no-cache");
        String correlationId = request.getHeader("X-Request-ID");
        if (correlationId != null && SAFE_CORRELATION_ID.matcher(correlationId).matches()) {
            response.setHeader("X-Request-ID", correlationId);
        }

        // Request threads are pooled, so clear first: without this a request could
        // inherit the previous caller's Odoo session from its thread. Treating an
        // existing session as proof of authentication is what made the former
        // process-wide holder a bypass - every request after the first successful
        // login was served with no credential check at all.
        clearRequestSession();

        if (request.getRequestURI().contains("/.well-known")
                || request.getRequestURI().endsWith("/metadata")) {
            return true;
        } else {
            // Extract the Authorization header
            String authHeader = request.getHeader("Authorization");
            if (authHeader == null || authHeader.length() > 2048 || !authHeader.startsWith("Basic ")) {
                reject(response);
                return false;
            }

            // Extract the credentials
            // Limit 2: a password may legitimately contain a colon, and splitting on
            // every colon would silently truncate it and fail a valid login.
            String[] credentials;
            try {
                credentials = new String(
                                Base64.getDecoder().decode(authHeader.substring(6)), StandardCharsets.UTF_8)
                        .split(":", 2);
            } catch (IllegalArgumentException error) {
                reject(response);
                return false;
            }
            if (credentials.length < 2
                    || credentials[0].isBlank()
                    || credentials[0].length() > 256
                    || credentials[1].isEmpty()
                    || credentials[1].length() > 1024) {
                reject(response);
                return false;
            }
            String username = credentials[0];
            String password = credentials[1];

            // Mirror the public proxy ceiling here. If that proxy times out while
            // this service is still completing an Odoo call, its released permit
            // must not allow an unbounded tail of downstream work to accumulate.
            if (!admission.tryAcquire()) {
                rejectUnavailable(response);
                return false;
            }
            admissionHeld.set(true);

            // Authenticate the user
            if (authenticateWithUsernameAndPassword(username, password)) {
                return true;
            } else {
                releaseAdmission();
                reject(response);
                return false;
            }
        }
    }

    @Hook(Pointcut.SERVER_PROCESSING_COMPLETED)
    public void clearRequestSession() {
        SessionHolder.clear();
        releaseAdmission();
    }

    private static void reject(HttpServletResponse response) throws IOException {
        response.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
        response.setHeader("WWW-Authenticate", "Basic realm=\"fhir-odoo\"");
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.setContentType("application/fhir+json");
        response.getWriter().write(AUTH_OUTCOME);
    }

    private static void rejectUnavailable(HttpServletResponse response) throws IOException {
        response.setStatus(HttpServletResponse.SC_SERVICE_UNAVAILABLE);
        response.setHeader("Retry-After", "1");
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.setContentType("application/fhir+json");
        response.getWriter().write(ADMISSION_OUTCOME);
    }

    private void releaseAdmission() {
        if (Boolean.TRUE.equals(admissionHeld.get())) {
            admissionHeld.remove();
            admission.release();
        }
    }

    private boolean authenticateWithUsernameAndPassword(String username, String password) {
        try {
            Session odooSession = new Session(
                    fhirOdooConfig.getRPCProtocol(),
                    fhirOdooConfig.getOdooHostName(),
                    Integer.parseInt(fhirOdooConfig.getOdooPort()),
                    fhirOdooConfig.getOdooDatabase(),
                    username,
                    password,
                    fhirOdooConfig.getOdooConnectTimeoutMillis(),
                    fhirOdooConfig.getOdooRequestTimeoutMillis());
            odooSession.startSession();
            if (odooSession.getUserID() != 0) {
                SessionHolder.setOdooSession(odooSession);
                return true;
            }
        } catch (Exception error) {
            // Bad credentials arrive here as an exception from Odoo. Rethrowing turned a
            // routine 401 into a 500 that echoed Odoo's own message back to the caller.
            log.debug("Odoo rejected the supplied credentials");
        }
        return false;
    }
}
