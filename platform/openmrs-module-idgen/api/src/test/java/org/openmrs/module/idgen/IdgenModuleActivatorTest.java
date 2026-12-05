package org.openmrs.module.idgen;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertTrue;

import java.io.InputStream;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledThreadPoolExecutor;

import javax.xml.parsers.DocumentBuilderFactory;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.openmrs.module.idgen.processor.IdentifierPoolProcessor;
import org.openmrs.module.idgen.processor.RemoteIdentifierSourceProcessor;
import org.openmrs.module.idgen.processor.SequentialIdentifierGeneratorProcessor;
import org.openmrs.module.idgen.service.BaseIdentifierSourceService;
import org.openmrs.module.idgen.service.IdentifierSourceService;
import org.openmrs.module.idgen.task.IdgenTask;

public class IdgenModuleActivatorTest {

	@Before
	public void setup() {
		IdgenTask.setEnabled(false);
	}

	@After
	public void tearDown() {
		IdgenTask.setEnabled(false);
		IdgenTask.setDaemonToken(null);
	}

	@Test
	public void started_shouldEnableTasksBeforeStartingTheScheduler() {
		TestActivator activator = new TestActivator();
		activator.assertEnabledWhenSchedulerResolved = true;

		activator.started();

		assertTrue(IdgenTask.isEnabled());
		assertSame(activator.sequentialIdentifierGeneratorProcessor,
		    activator.service.getProcessor(new SequentialIdentifierGenerator()));
		assertSame(activator.remoteIdentifierSourceProcessor,
		    activator.service.getProcessor(new RemoteIdentifierSource()));
		assertSame(activator.identifierPoolProcessor, activator.service.getProcessor(new IdentifierPool()));
		activator.scheduler.shutdown();
	}

	@Test
	public void stopped_shouldDisableScheduledTasks() {
		TestActivator activator = new TestActivator();
		IdgenTask.setEnabled(true);

		activator.stopped();

		assertFalse(IdgenTask.isEnabled());
		assertTrue(activator.scheduler.isShutdown());
	}

	@Test
	public void applicationContext_shouldKeepTheSchedulerLazyUntilModuleStartup() throws Exception {
		try (InputStream input = getClass().getClassLoader().getResourceAsStream("moduleApplicationContext.xml")) {
			DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
			factory.setNamespaceAware(true);
			org.w3c.dom.Document document = factory.newDocumentBuilder().parse(input);
			org.w3c.dom.NodeList beans = document.getElementsByTagNameNS("http://www.springframework.org/schema/beans",
			    "bean");
			for (int index = 0; index < beans.getLength(); index++) {
				org.w3c.dom.Element bean = (org.w3c.dom.Element) beans.item(index);
				if ("idgenTimerFactory".equals(bean.getAttribute("id"))) {
					assertTrue(Boolean.parseBoolean(bean.getAttribute("lazy-init")));
					return;
				}
			}
		}
		throw new AssertionError("idgenTimerFactory bean not found");
	}

	private static class TestActivator extends IdgenModuleActivator {

		private final IdentifierSourceService service = new BaseIdentifierSourceService();

		private final SequentialIdentifierGeneratorProcessor sequentialIdentifierGeneratorProcessor =
		        new SequentialIdentifierGeneratorProcessor();

		private final RemoteIdentifierSourceProcessor remoteIdentifierSourceProcessor =
		        new RemoteIdentifierSourceProcessor();

		private final IdentifierPoolProcessor identifierPoolProcessor = new IdentifierPoolProcessor();

		private final ScheduledThreadPoolExecutor scheduler = new ScheduledThreadPoolExecutor(1);

		private boolean assertEnabledWhenSchedulerResolved;

		@Override
		protected IdentifierSourceService getIdentifierSourceService() {
			return service;
		}

		@Override
		protected SequentialIdentifierGeneratorProcessor getSequentialIdentifierGeneratorProcessor() {
			return sequentialIdentifierGeneratorProcessor;
		}

		@Override
		protected RemoteIdentifierSourceProcessor getRemoteIdentifierSourceProcessor() {
			return remoteIdentifierSourceProcessor;
		}

		@Override
		protected IdentifierPoolProcessor getIdentifierPoolProcessor() {
			return identifierPoolProcessor;
		}

		@Override
		protected ScheduledExecutorService getScheduler() {
			if (assertEnabledWhenSchedulerResolved) {
				assertTrue(IdgenTask.isEnabled());
			}
			return scheduler;
		}
	}
}
