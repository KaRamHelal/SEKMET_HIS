/*
 * Copyright © 2025, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.ozone_demo_data;

import com.ozonehis.ozone_demo_data.task.TaskCoordinator;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ContextConfiguration;
import org.springframework.test.context.bean.override.mockito.MockitoBean;

@SpringBootTest
@ContextConfiguration(classes = DemoTestConfiguration.class)
class OzoneDemoDataApplicationTests {

    /** The real coordinator runs the demo-data tasks and then ends the JVM, which would end the test fork. */
    @MockitoBean
    private TaskCoordinator taskCoordinator;

    @Test
    void contextLoads() {}
}
