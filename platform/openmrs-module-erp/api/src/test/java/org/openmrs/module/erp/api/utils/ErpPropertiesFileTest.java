package org.openmrs.module.erp.api.utils;

import static org.junit.Assert.assertEquals;

import java.io.File;

import org.junit.After;
import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import org.openmrs.util.OpenmrsUtil;

public class ErpPropertiesFileTest {
	
	@Rule
	public TemporaryFolder temporaryFolder = new TemporaryFolder();
	
	private String originalApplicationDataDirectory;
	
	@Before
	public void setUp() {
		originalApplicationDataDirectory = OpenmrsUtil.getApplicationDataDirectory();
		OpenmrsUtil.setApplicationDataDirectory(temporaryFolder.getRoot().getAbsolutePath());
	}
	
	@After
	public void tearDown() {
		OpenmrsUtil.setApplicationDataDirectory(originalApplicationDataDirectory);
	}
	
	@Test
	public void getFile_shouldAlwaysUseTheCanonicalApplicationDataDirectory() {
		assertEquals(new File(temporaryFolder.getRoot(), "erp.properties"), ErpPropertiesFile.getFile());
	}
}
