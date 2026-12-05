/*
 * Copyright © 2025, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.ozone_demo_data.config;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.ozonehis.ozone_demo_data.task.TaskCoordinator;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;

@SpringBootTest
@ActiveProfiles("test")
class KeycloakConfigTest {

    /** The real coordinator runs the demo-data tasks and then ends the JVM, which would end the test fork. */
    @MockitoBean
    private TaskCoordinator taskCoordinator;

    @Autowired
    private KeycloakConfig keycloakConfig;

    @Test
    void shouldLoadKeycloakConfigurationCorrectly() {
        assertEquals("http://localhost:8080/keycloak", keycloakConfig.getServerUrl());
        assertEquals("master", keycloakConfig.getRealm());
        assertEquals("demo", keycloakConfig.getClientId());
        assertEquals("Admin123", keycloakConfig.getClientSecret());

        // Health check configuration
        assertEquals(3, keycloakConfig.getMaxRetries());
        assertEquals(1000L, keycloakConfig.getRetryDelayMillis());
    }
}
