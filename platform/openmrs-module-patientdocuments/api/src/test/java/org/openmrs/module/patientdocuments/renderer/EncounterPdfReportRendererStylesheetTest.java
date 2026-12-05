/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.patientdocuments.renderer;

import org.apache.commons.io.IOUtils;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.text.PDFTextStripper;
import org.junit.jupiter.api.Assertions;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;
import org.openmrs.Patient;
import org.openmrs.PatientIdentifier;
import org.openmrs.PatientIdentifierType;
import org.openmrs.module.initializer.api.InitializerService;
import org.openmrs.module.patientdocuments.common.PatientDocumentsConstants;
import org.openmrs.test.jupiter.BaseModuleContextSensitiveTest;
import org.openmrs.util.OpenmrsUtil;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;

public class EncounterPdfReportRendererStylesheetTest extends BaseModuleContextSensitiveTest {

	private final EncounterPdfReportRenderer renderer = new EncounterPdfReportRenderer();

	@Test
	public void getStylesheetStream_shouldFallBackToDefaultWhenNothingConfigured() throws Exception {
		try (InputStream s = renderer.getStylesheetStream(null)) {
			Assertions.assertNotNull(s, "default classpath stylesheet must be readable");
			String body = IOUtils.toString(s, StandardCharsets.UTF_8);
			Assertions.assertTrue(body.contains("xsl:stylesheet"));
		}
	}

	@Test
	public void getStylesheetStream_shouldFallBackToDefaultWhenConfiguredPathIsBlank() throws Exception {
		try (InputStream s = renderer.getStylesheetStream("   ")) {
			Assertions.assertNotNull(s);
			Assertions.assertTrue(IOUtils.toString(s, StandardCharsets.UTF_8).contains("xsl:stylesheet"));
		}
	}

	@Test
	public void getStylesheetStream_shouldLoadConfiguredFileFromAppDataDir() throws Exception {
		Path dir = Files.createDirectories(
				OpenmrsUtil.getApplicationDataDirectoryAsFile().toPath().resolve("printing"));
		Path stylesheet = dir.resolve("custom.xsl");
		String marker = "<!-- custom-encounter-marker -->";
		Files.write(stylesheet, marker.getBytes(StandardCharsets.UTF_8));

		try (InputStream s = renderer.getStylesheetStream("printing/custom.xsl")) {
			Assertions.assertEquals(marker, IOUtils.toString(s, StandardCharsets.UTF_8));
		}
	}

	@Test
	public void getStylesheetStream_shouldFallBackWhenConfiguredFileMissing() throws Exception {
		try (InputStream s = renderer.getStylesheetStream("printing/missing.xsl")) {
			Assertions.assertNotNull(s, "must fall back to the default classpath stylesheet");
			Assertions.assertTrue(IOUtils.toString(s, StandardCharsets.UTF_8).contains("xsl:stylesheet"));
		}
	}

	@Test
	public void getStylesheetStream_shouldFallBackOnPathTraversal() throws Exception {
		try (InputStream s = renderer.getStylesheetStream("../etc/passwd")) {
			Assertions.assertNotNull(s);
			Assertions.assertTrue(IOUtils.toString(s, StandardCharsets.UTF_8).contains("xsl:stylesheet"));
		}
	}

	@Test
	public void bundledEncounterPdf_shouldRenderArabicGlyphs() throws Exception {
		EncounterPdfReportRenderer bundledRenderer = new EncounterPdfReportRenderer() {
			@Override
			InputStream getStylesheetStream() throws java.io.IOException {
				return getStylesheetStream(null);
			}
		};
		String xml = "<encounters><encounter><locale>ar</locale>"
				+ "<labels><patientName>اسم المريض</patientName><encounterDate>تاريخ المقابلة</encounterDate>"
				+ "<clinicalProvider>مقدم الرعاية السريري</clinicalProvider><notRecorded>غير مسجل</notRecorded>"
				+ "<page>صفحة</page></labels><patientName>مريض تجريبي</patientName>"
				+ "<formName>ملخص الخروج</formName>"
				+ "<encounterDate>٢٦/٠٩/٢٠٢٦</encounterDate>"
				+ "<clinicalProviders><provider>د. أحمد</provider></clinicalProviders>"
				+ "<requestedBy>طلب الطباعة بواسطة: sekmet-50</requestedBy><pages>"
				+ "<page label=\"التشخيص\"><section label=\"الخطة\">"
				+ "<question label=\"المتابعة\">بعد أسبوع</question>"
				+ "</section></page></pages></encounter></encounters>";
		Method transform = EncounterPdfReportRenderer.class.getDeclaredMethod(
				"transformXmlToPdf", String.class, java.io.OutputStream.class);
		transform.setAccessible(true);
		ByteArrayOutputStream output = new ByteArrayOutputStream();
		transform.invoke(bundledRenderer, xml, output);

		try (PDDocument pdf = PDDocument.load(output.toByteArray())) {
			String content = new PDFTextStripper().getText(pdf);
			Assertions.assertTrue(content.codePoints().anyMatch(codePoint -> codePoint >= 0x0600 && codePoint <= 0x06FF),
					"the PDF must contain readable Arabic glyphs, not Helvetica replacement characters");
			Assertions.assertFalse(content.contains("####"), "the Arabic date must not render as replacement marks");
			Assertions.assertTrue(content.contains("sekmet-50"), "the actual queued requester must appear");
			Assertions.assertFalse(content.contains("Patient Name:"), "Arabic labels must replace fixed English headings");
		}
	}

	@Test
	public void encounterHeader_shouldDisplayPrimaryPatientIdWithoutChangingOtherIdentifierLabels() throws Exception {
		PatientIdentifierType primaryType = new PatientIdentifierType();
		primaryType.setUuid("05a29f94-c0ed-11e2-94be-8c13b969e334");
		primaryType.setName("OpenMRS ID");
		PatientIdentifierType otherType = new PatientIdentifierType();
		otherType.setUuid("22348099-3873-459e-a32e-d93b17eda533");
		otherType.setName("Legacy ID");
		Patient patient = new Patient();
		patient.addIdentifier(new PatientIdentifier("100000Y", primaryType, null));
		patient.addIdentifier(new PatientIdentifier("OLD-7", otherType, null));

		EncounterXmlBuilder builder = new EncounterXmlBuilder();
		InitializerService initializerService = Mockito.mock(InitializerService.class);
		Mockito.when(initializerService.getValueFromKey(
				PatientDocumentsConstants.ENCOUNTER_PRINTING_HEADER_PREFIX + "patientIdentifierTypes"))
				.thenReturn("OpenMRS ID,Legacy ID");
		Field serviceField = EncounterXmlBuilder.class.getDeclaredField("initializerService");
		serviceField.setAccessible(true);
		serviceField.set(builder, initializerService);
		Method renderIdentifiers = EncounterXmlBuilder.class.getDeclaredMethod("renderPatientIdentifiers", Patient.class,
				Locale.class);
		renderIdentifiers.setAccessible(true);

		String english = (String) renderIdentifiers.invoke(builder, patient, Locale.ENGLISH);
		Assertions.assertTrue(english.contains("type=\"Patient ID\">100000Y</identifier>"));
		Assertions.assertTrue(english.contains("type=\"Legacy ID\">OLD-7</identifier>"));
		Assertions.assertFalse(english.contains("type=\"OpenMRS ID\""));

		String arabic = (String) renderIdentifiers.invoke(builder, patient, new Locale("ar"));
		Assertions.assertTrue(arabic.contains("type=\"معرّف المريض\">100000Y</identifier>"));
		Assertions.assertTrue(arabic.contains("type=\"Legacy ID\">OLD-7</identifier>"));
	}
}
