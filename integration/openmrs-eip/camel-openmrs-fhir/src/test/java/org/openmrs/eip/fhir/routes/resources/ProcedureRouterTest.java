package org.openmrs.eip.fhir.routes.resources;

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.equalTo;
import static org.hamcrest.Matchers.instanceOf;
import static org.hamcrest.Matchers.notNullValue;
import static org.openmrs.eip.fhir.Constants.HEADER_FHIR_EVENT_TYPE;

import java.util.UUID;
import java.util.Map;

import org.apache.camel.Endpoint;
import org.apache.camel.Message;
import org.apache.camel.RoutesBuilder;
import org.apache.camel.builder.AdviceWith;
import org.apache.camel.builder.AdviceWithRouteBuilder;
import org.apache.camel.component.mock.MockEndpoint;
import org.apache.camel.test.spring.junit5.CamelSpringTestSupport;
import org.apache.camel.test.spring.junit5.UseAdviceWith;
import org.hl7.fhir.r4.model.Procedure;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.openmrs.eip.fhir.FhirResource;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.context.support.AbstractApplicationContext;
import org.springframework.context.support.StaticApplicationContext;

@UseAdviceWith
class ProcedureRouterTest extends CamelSpringTestSupport {
	
	@Override
	protected AbstractApplicationContext createApplicationContext() {
		return new StaticApplicationContext();
	}
	
	@Override
	protected RoutesBuilder createRouteBuilder() {
		ProcedureRouter procedureRouter = new ProcedureRouter();
		procedureRouter.from(FhirResource.PROCEDURE.outgoingUrl()).to("mock:result");
		return procedureRouter;
	}
	
	@Override
	public boolean isUseDebugger() {
		return true;
	}
	
	@BeforeEach
	void setup() throws Exception {
		AdviceWith.adviceWith("fhir-procedure-router", context, new AdviceWithRouteBuilder() {
			
			@Override
			public void configure() {
				context.getPropertiesComponent().setLocation("classpath:application-test.properties");
				weaveByToUri("fhir:*").replace().to("mock:fhir");
			}
		});
		
		Endpoint defaultEndpoint = context.getEndpoint(FhirResource.PROCEDURE.incomingUrl());
		template.setDefaultEndpoint(defaultEndpoint);
	}
	
	@Test
	void shouldHandlePerformedProcedureEntry() throws InterruptedException {
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(1);
		result.setResultWaitTime(100);
		
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(1);
		fhir.whenAnyExchangeReceived(exchange -> {
			Procedure procedure = new Procedure();
			procedure.setId(exchange.getProperty("event", Event.class).getIdentifier());
			exchange.getMessage().setBody(procedure);
		});
		
		template.send(exchange -> {
			Event event = new Event();
			event.setTableName("emrapi_procedure");
			event.setOperation("c");
			event.setIdentifier(UUID.randomUUID().toString());
			exchange.setProperty("event", event);
			exchange.getIn().setBody("");
		});
		
		result.assertIsSatisfied();
		Message message = result.getExchanges().get(0).getMessage();
		assertThat(message.getHeader(HEADER_FHIR_EVENT_TYPE), equalTo("c"));
		assertThat(message.getBody(), notNullValue());
		assertThat(message.getBody(), instanceOf(Procedure.class));
		fhir.assertIsSatisfied();
	}
	
	@Test
	void shouldAdmitOnlyPerformedProcedureTable() {
		assertThat(FhirResource.PROCEDURE.tables(), equalTo(new String[] { "emrapi_procedure" }));
	}

	@Test
	void shouldRouteSoftVoidWithoutReadingAnAbsentFhirResource() throws InterruptedException {
		String procedureUuid = UUID.randomUUID().toString();
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(1);
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(0);

		template.send(exchange -> {
			Event event = new Event();
			event.setTableName("emrapi_procedure");
			event.setOperation("u");
			event.setIdentifier(procedureUuid);
			event.setCurrentState(Map.of("voided", 1, "date_voided", 1789160400000L));
			exchange.setProperty("event", event);
		});

		result.assertIsSatisfied();
		fhir.assertIsSatisfied();
		Message message = result.getExchanges().get(0).getMessage();
		assertThat(message.getHeader(HEADER_FHIR_EVENT_TYPE), equalTo("v"));
		assertThat(message.getBody(), instanceOf(Event.class));
	}

	@Test
	void shouldKeepPhysicalDeletionDistinctFromClinicalVoid() throws InterruptedException {
		String procedureUuid = UUID.randomUUID().toString();
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(1);
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(0);

		template.send(exchange -> {
			Event event = new Event();
			event.setTableName("emrapi_procedure");
			event.setOperation("d");
			event.setIdentifier(procedureUuid);
			event.setPreviousState(Map.of("uuid", procedureUuid));
			exchange.setProperty("event", event);
		});

		result.assertIsSatisfied();
		fhir.assertIsSatisfied();
		Message message = result.getExchanges().get(0).getMessage();
		assertThat(message.getHeader(HEADER_FHIR_EVENT_TYPE), equalTo("d"));
		assertThat(message.getBody(), instanceOf(Event.class));
	}
	
	@Test
	void shouldSkipUnknownEntry() throws InterruptedException {
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(0);
		result.setResultWaitTime(100);
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(0);
		
		template.send(exchange -> {
			Event event = new Event();
			event.setTableName("unknown_table");
			event.setOperation("c");
			event.setIdentifier(UUID.randomUUID().toString());
			exchange.setProperty("event", event);
			exchange.getIn().setBody("");
		});
		
		result.assertIsSatisfied();
		fhir.assertIsSatisfied();
	}
}
