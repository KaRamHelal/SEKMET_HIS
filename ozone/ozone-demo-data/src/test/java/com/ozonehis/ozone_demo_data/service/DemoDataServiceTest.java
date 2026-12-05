/*
 * Copyright © 2025, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.ozone_demo_data.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import com.ozonehis.ozone_demo_data.config.OpenmrsConfig;
import com.ozonehis.ozone_demo_data.exceptions.DemoDataGenerationException;
import com.ozonehis.ozone_demo_data.util.SystemAvailabilityChecker;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.test.context.junit.jupiter.SpringExtension;
import org.springframework.web.client.RestTemplate;

@ExtendWith(SpringExtension.class)
class DemoDataServiceTest {

    @Mock
    private SystemAvailabilityChecker systemAvailabilityChecker;

    @Mock
    private OpenmrsConfig openmrsConfig;

    @InjectMocks
    private DemoDataService service;

    @Mock
    private RestTemplate restTemplate;

    @BeforeEach
    void setUp() {
        // Configure common mock behaviors
        when(systemAvailabilityChecker.waitForOpenMRSAvailability()).thenReturn(true);
        when(openmrsConfig.getUrl()).thenReturn("http://test-openmrs.com");
    }

    @Test
    void shouldCreateRequestBodyWithDefaultConfiguration() {
        service.numberOfDemoPatients = 50;

        Map<String, Object> requestBody = service.createRequestBody();

        assertNotNull(requestBody);
        assertEquals(50, requestBody.get("numberOfDemoPatients"));
        assertTrue((Boolean) requestBody.get("createIfNotExists"));
    }

    @Test
    void shouldBuildGenerateDemoDataUrl() {
        when(openmrsConfig.getUrl()).thenReturn("http://openmrs.example.com");

        String url = service.buildGenerateDemoDataUrl();

        assertEquals("http://openmrs.example.com/ws/rest/v1/referencedemodata/generate", url);
    }

    @Test
    void shouldReturnHeadersWithBasicAuthWhenOAuthIsDisabled() {
        // Configure basic auth scenario
        service.oauthEnabled = false;
        when(openmrsConfig.getUsername()).thenReturn("testuser");
        when(openmrsConfig.getPassword()).thenReturn("testpass");

        HttpHeaders headers = service.createAuthenticationHeaders();

        assertEquals(MediaType.APPLICATION_JSON, headers.getContentType());
        assertTrue(headers.containsKey(HttpHeaders.AUTHORIZATION));
    }

    @Test
    void shouldAcceptOnlyExactNativeSchedulingWithoutClearingStartupState() {
        service.numberOfDemoPatients = 25;
        when(openmrsConfig.getUsername()).thenReturn("testuser");
        when(openmrsConfig.getPassword()).thenReturn("testpass");
        when(restTemplate.postForEntity(anyString(), any(), eq(String.class)))
                .thenReturn(ResponseEntity.ok("{\"outcome\":\"Generating Demo Data for 25 more Demo Patients\"}"));

        service.triggerDemoData();

        verify(restTemplate).postForEntity(contains("/referencedemodata/generate"), any(), eq(String.class));
        verifyNoMoreInteractions(restTemplate);
    }

    @Test
    void shouldRejectHttpSuccessWhenTheNativeTaskWasNotScheduled() {
        service.numberOfDemoPatients = 25;
        when(openmrsConfig.getUsername()).thenReturn("testuser");
        when(openmrsConfig.getPassword()).thenReturn("testpass");
        when(restTemplate.postForEntity(anyString(), any(), eq(String.class)))
                .thenReturn(ResponseEntity.ok("{\"outcome\":\"There already exists Demo Data\"}"));

        assertThrows(DemoDataGenerationException.class, service::triggerDemoData);
    }

    @Test
    void shouldFailWhenOpenmrsIsUnavailable() {
        when(systemAvailabilityChecker.waitForOpenMRSAvailability()).thenReturn(false);
        assertThrows(DemoDataGenerationException.class, service::triggerDemoData);
        verifyNoInteractions(restTemplate);
    }
}
