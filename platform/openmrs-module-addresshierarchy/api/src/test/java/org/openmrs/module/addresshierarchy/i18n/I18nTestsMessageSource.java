package org.openmrs.module.addresshierarchy.i18n;

import java.nio.file.Paths;
import java.util.Locale;

import org.apache.commons.io.FilenameUtils;
import org.apache.commons.lang3.LocaleUtils;
import org.openmrs.module.exti18n.api.TestsMessageSource;

/**
 * exti18n 1.0.0's {@link TestsMessageSource} reads a properties file's locale from its name through
 * Liquibase 3's FilenameUtils, which OpenMRS 2.8 (Liquibase 4) no longer ships. Same rule, without it.
 */
public class I18nTestsMessageSource extends TestsMessageSource {
	
	@Override
	public void addMessageProperties(String path) {
		String[] parts = FilenameUtils.getBaseName(Paths.get(path).getFileName().toString()).split("_");
		messageProperties.put(path, parts.length == 2 ? LocaleUtils.toLocale(parts[1]) : Locale.ENGLISH);
	}
}
