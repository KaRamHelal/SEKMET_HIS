package org.openmrs.module.appointments.properties;

import static org.junit.Assert.assertEquals;
import static org.mockito.Mockito.when;
import static org.powermock.api.mockito.PowerMockito.mockStatic;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import org.junit.runner.RunWith;
import org.openmrs.util.OpenmrsUtil;
import org.powermock.core.classloader.annotations.PowerMockIgnore;
import org.powermock.core.classloader.annotations.PrepareForTest;
import org.powermock.modules.junit4.PowerMockRunner;

@PowerMockIgnore({ "javax.*", "org.apache.*", "org.slf4j.*" })
@PrepareForTest(OpenmrsUtil.class)
@RunWith(PowerMockRunner.class)
public class AppointmentPropertiesTest {

	@Rule
	public TemporaryFolder temporaryFolder = new TemporaryFolder();

	@Before
	public void setUp() {
		mockStatic(OpenmrsUtil.class);
		when(OpenmrsUtil.getApplicationDataDirectory()).thenReturn(temporaryFolder.getRoot().getAbsolutePath());
		AppointmentProperties.setProperties(null);
	}

	@Test
	public void loadShouldUseBundledPropertiesWithoutExternalFile() {
		AppointmentProperties.load();

		assertEquals("application/json", AppointmentProperties.getProperty("con.content_type"));
	}

	@Test
	public void loadShouldApplyOptionalExternalOverrides() throws Exception {
		File override = temporaryFolder.newFile("appointment.properties");
		Files.write(override.toPath(), "con.content_type = application/fhir+json\n".getBytes(StandardCharsets.UTF_8));

		AppointmentProperties.load();

		assertEquals("application/fhir+json", AppointmentProperties.getProperty("con.content_type"));
		assertEquals("application/json", AppointmentProperties.getProperty("con.accept"));
	}
}
