package com.odoojava.api;

import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.HashMap;

import org.apache.xmlrpc.XmlRpcException;
import org.junit.BeforeClass;
import org.junit.Test;
import com.odoojava.api.OdooXmlRpcProxy.RPCProtocol;

public class ReportAdapterTest {

	private static final String REPORT_NAME = "reportName";

	private static Session session;
	private ReportAdapter reportAdapter;

	private static final class ReportListAdapter extends ObjectAdapter {
		private ReportListAdapter() throws OdooApiException, XmlRpcException {
			super(null, null, null);
		}

		@Override
		synchronized void validateModelExists() {
		}

		@Override
		public FieldCollection getFields() {
			return new FieldCollection();
		}

		@Override
		public RowCollection searchAndReadObject(FilterCollection filters, String[] fields) throws OdooApiException {
			HashMap<String, Object> report = new HashMap<>();
			report.put("id", 7);
			report.put("report_name", "account.report_invoice");
			report.put("model", "account.move");
			report.put("name", "Invoice");
			report.put("report_type", "qweb-pdf");
			FieldCollection reportFields = new FieldCollection();
			for (String name : fields) {
				HashMap<String, Object> metadata = new HashMap<>();
				metadata.put("type", "char");
				reportFields.add(new Field(name, metadata));
			}
			return new RowCollection(new Object[] { report }, reportFields);
		}
	}

	private static final class TestSession extends Session {
		private final ObjectAdapter reportListAdapter;

		private TestSession() throws OdooApiException, XmlRpcException {
			super(RPCProtocol.RPC_HTTP, "localhost", 8069, "test", "test", "test");
			reportListAdapter = new ReportListAdapter();
		}

		@Override
		public Version getServerVersion() {
			return new Version("17.0");
		}

		@Override
		public ObjectAdapter getObjectAdapter(String objectName) {
			return reportListAdapter;
		}

		@Override
		public Object[] call_report_jsonrpc(String reportModel, String reportMethod, ArrayList<Object> args) {
			return new Object[] { "%PDF-test" };
		}
	}

	@BeforeClass
	public static void setUp() throws Exception {
		session = new TestSession();
	}

	@Test(expected = com.odoojava.api.OdooApiException.class)
	public void testBadReportAdapter() throws OdooApiException, XmlRpcException {
		reportAdapter = session.getReportAdapter("account.invoice.bad.value");
	}

	@Test
	public void testGoodReportAdapter() {
		try {
			reportAdapter = session.getReportAdapter("account.report_invoice");
			assertNotNull(reportAdapter);
		} catch (OdooApiException | XmlRpcException e) {
			fail("Expected the configured report to exist");
		}
	}

	@Test
	public void testPrintReportAdapter() throws IOException, XmlRpcException, OdooApiException {
		testGoodReportAdapter();
		String filePath = reportAdapter.PrintReportToFileName(new Object[] { 1 });
		File report = new File(filePath);
		try {
			assertTrue(report.exists());
			assertTrue(report.length() > 0);
		} finally {
			Files.deleteIfExists(report.toPath());
		}
	}
}
