package org.openmrs.eip.fhir.routes.resources;

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.equalTo;
import static org.hamcrest.Matchers.instanceOf;
import static org.hamcrest.Matchers.notNullValue;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.openmrs.eip.fhir.Constants.DRUG_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.HEADER_FHIR_EVENT_TYPE;
import static org.openmrs.eip.fhir.Constants.HEADER_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.IMAGING_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.PROCEDURE_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.REFERRAL_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.TEST_ORDER_TYPE_UUID;

import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;

import org.apache.camel.Exchange;
import org.apache.camel.Endpoint;
import org.apache.camel.Message;
import org.apache.camel.RoutesBuilder;
import org.apache.camel.builder.AdviceWith;
import org.apache.camel.builder.AdviceWithRouteBuilder;
import org.apache.camel.component.mock.MockEndpoint;
import org.apache.camel.test.spring.junit5.CamelSpringTestSupport;
import org.apache.camel.test.spring.junit5.UseAdviceWith;
import org.hl7.fhir.r4.model.OperationOutcome;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.FhirResource;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.context.support.AbstractApplicationContext;
import org.springframework.context.support.StaticApplicationContext;

@UseAdviceWith
class ServiceRequestRouterTest extends CamelSpringTestSupport {
	
	@Override
	protected AbstractApplicationContext createApplicationContext() {
		return new StaticApplicationContext();
	}
	
	@Override
	protected RoutesBuilder createRouteBuilder() {
		ServiceRequestRouter serviceRequestRouter = new ServiceRequestRouter();
		serviceRequestRouter.setTestOrderTypeUuid(TEST_ORDER_TYPE_UUID);
		serviceRequestRouter.setImagingOrderTypeUuid(IMAGING_ORDER_TYPE_UUID);
		serviceRequestRouter.setProcedureOrderTypeUuid(PROCEDURE_ORDER_TYPE_UUID);
		serviceRequestRouter.setReferralOrderTypeUuid(REFERRAL_ORDER_TYPE_UUID);
		serviceRequestRouter.from(FhirResource.SERVICEREQUEST.outgoingUrl()).to("mock:result");
		return serviceRequestRouter;
	}
	
	@Override
	public boolean isUseDebugger() {
		return true;
	}
	
	@BeforeEach
	void setup() throws Exception {
		AdviceWith.adviceWith("fhir-servicerequest-router", context, new AdviceWithRouteBuilder() {
			
			@Override
			public void configure() throws Exception {
				weaveByToUri("fhir:*").replace().to("mock:fhir");
				weaveByToUri(
				    "sql:SELECT ot.uuid AS uuid FROM order_type ot LEFT JOIN orders o ON o.order_type_id = ot.order_type_id WHERE o.uuid = :#eipEventIdentifier OR ot.order_type_id = :#eipOrderTypeId LIMIT 1?dataSource=#openmrsDataSource")
				            .replace().to("mock:sql-order-type");
				weaveByToUri(
				    "sql:SELECT voided, order_action, previous_order_id FROM orders WHERE uuid = :#eipEventIdentifier?dataSource=#openmrsDataSource")
				            .replace().to("mock:sql-orders");
				weaveByToUri(
				    "sql:SELECT uuid FROM orders WHERE order_id = :#eipPreviousOrderId?dataSource=#openmrsDataSource")
				            .replace().to("mock:sql-previous-order");
			}
		});
		
		Endpoint defaultEndpoint = context.getEndpoint(FhirResource.SERVICEREQUEST.incomingUrl());
		template.setDefaultEndpoint(defaultEndpoint);
	}

	@Test
	void shouldUseCanonicalImagingOrderTypeIdentity() {
		assertThat(IMAGING_ORDER_TYPE_UUID, equalTo("80a9242f-bf45-4f7d-9654-8b7fd7412532"));
	}

	@Test
	void shouldAdmitOnlyExplicitPairOrderTypesAndPreserveTheUnconfiguredDefault() {
		ServiceRequestRouter pairRouter = new ServiceRequestRouter();
		pairRouter.setImagingOrderTypeUuid(IMAGING_ORDER_TYPE_UUID);
		assertEquals(Set.of(IMAGING_ORDER_TYPE_UUID), pairRouter.admittedOrderTypeUuids());

		ServiceRequestRouter defaultRouter = new ServiceRequestRouter();
		assertEquals(Set.of(TEST_ORDER_TYPE_UUID, IMAGING_ORDER_TYPE_UUID, PROCEDURE_ORDER_TYPE_UUID,
		    REFERRAL_ORDER_TYPE_UUID), defaultRouter.admittedOrderTypeUuids());
	}
	
	@Test
	void shouldHandleTestOrderEntry() throws InterruptedException {
		// Arrange
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(1);
		result.setResultWaitTime(100);
		
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(1);
		fhir.whenAnyExchangeReceived((exchange) -> {
			Message fhirOutput = exchange.getMessage();
			ServiceRequest serviceRequest = new ServiceRequest();
			serviceRequest.setId(UUID.randomUUID().toString());
			fhirOutput.setBody(serviceRequest);
		});
		
		MockEndpoint sqlOrderType = getMockEndpoint("mock:sql-order-type");
		sqlOrderType.expectedMessageCount(1);
		sqlOrderType.whenAnyExchangeReceived((exchange) -> {
			Message sqlOutput = exchange.getMessage();
			Map<String, String> map = new HashMap<>();
			map.put("uuid", TEST_ORDER_TYPE_UUID);
			sqlOutput.setBody(Collections.singletonList(map));
		});
		
		MockEndpoint sqlOrders = getMockEndpoint("mock:sql-orders");
		sqlOrders.expectedMessageCount(1);
		sqlOrders.whenAnyExchangeReceived((exchange) -> {
			Message sqlOutput = exchange.getMessage();
			Map<String, String> output = new HashMap<>();
			output.put("voided", String.valueOf(0));
			output.put("order_action", "NEW");
			output.put("previous_order_id", String.valueOf(1));
			sqlOutput.setBody(Collections.singletonList(output));
		});
		
		MockEndpoint sqlPreviousOrder = getMockEndpoint("mock:sql-previous-order");
		sqlPreviousOrder.expectedMessageCount(0);
		sqlPreviousOrder.setResultWaitTime(100);
		sqlPreviousOrder.whenAnyExchangeReceived((exchange) -> {
			Message sqlOutput = exchange.getMessage();
			sqlOutput.setBody(Collections.singletonList(Collections.singletonMap("uuid", UUID.randomUUID().toString())));
		});
		
		// Act
		template.send((exchange) -> {
			Event event = new Event();
			event.setTableName("test_order");
			event.setOperation("c");
			event.setIdentifier(UUID.randomUUID().toString());
			exchange.setProperty("event", event);
			Message in = exchange.getIn();
			in.setBody("");
		});
		
		// Assert
		result.assertIsSatisfied();
		
		// Verify we got a service request object
		Message message = result.getExchanges().get(0).getMessage();
		assertThat(message.getHeader(HEADER_FHIR_EVENT_TYPE), equalTo("c"));
		assertThat(message.getHeader(HEADER_ORDER_TYPE_UUID), equalTo(TEST_ORDER_TYPE_UUID));
		
		Object messageBody = message.getBody();
		assertThat(messageBody, notNullValue());
		assertThat(messageBody, instanceOf(ServiceRequest.class));
		
		fhir.assertIsSatisfied();
		sqlOrderType.assertIsSatisfied();
		sqlOrders.assertIsSatisfied();
		sqlPreviousOrder.assertIsSatisfied();
	}
	
	@Test
	void shouldHandleOrderEntry() throws InterruptedException {
		// Arrange
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(1);
		result.setResultWaitTime(100);
		
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(1);
		fhir.whenAnyExchangeReceived((exchange) -> {
			Message fhirOutput = exchange.getMessage();
			ServiceRequest serviceRequest = new ServiceRequest();
			serviceRequest.setId(UUID.randomUUID().toString());
			fhirOutput.setBody(serviceRequest);
		});
		
		MockEndpoint sqlOrderType = getMockEndpoint("mock:sql-order-type");
		sqlOrderType.expectedMessageCount(1);
		sqlOrderType.whenAnyExchangeReceived((exchange) -> {
			Message sqlOutput = exchange.getMessage();
			Map<String, String> map = new HashMap<>();
			map.put("uuid", TEST_ORDER_TYPE_UUID);
			sqlOutput.setBody(Collections.singletonList(map));
		});
		
		MockEndpoint sqlOrders = getMockEndpoint("mock:sql-orders");
		sqlOrders.expectedMessageCount(1);
		sqlOrders.whenAnyExchangeReceived((exchange) -> {
			Message sqlOutput = exchange.getMessage();
			Map<String, Object> output = new HashMap<>();
			output.put("voided", 0);
			output.put("order_action", "NEW");
			output.put("previous_order_id", 1);
			sqlOutput.setBody(Collections.singletonList(output));
		});
		
		MockEndpoint sqlPreviousOrder = getMockEndpoint("mock:sql-previous-order");
		sqlPreviousOrder.expectedMessageCount(0);
		sqlPreviousOrder.setResultWaitTime(100);
		sqlPreviousOrder.whenAnyExchangeReceived((exchange) -> {
			Message sqlOutput = exchange.getMessage();
			sqlOutput.setBody(Collections.singletonList(Collections.singletonMap("uuid", UUID.randomUUID().toString())));
		});
		
		// Act
		template.send((exchange) -> {
			Event event = new Event();
			event.setTableName("orders");
			event.setOperation("c");
			event.setIdentifier(UUID.randomUUID().toString());
			exchange.setProperty("event", event);
			Message in = exchange.getIn();
			in.setBody("");
		});
		
		// Assert
		result.assertIsSatisfied();
		
		// Verify we got a service request object
		Message message = result.getExchanges().get(0).getMessage();
		assertThat(message.getHeader(HEADER_FHIR_EVENT_TYPE), equalTo("c"));
		
		Object messageBody = message.getBody();
		assertThat(messageBody, notNullValue());
		assertThat(messageBody, instanceOf(ServiceRequest.class));
		
		fhir.assertIsSatisfied();
		sqlOrderType.assertIsSatisfied();
		sqlOrders.assertIsSatisfied();
		sqlPreviousOrder.assertIsSatisfied();
	}
	
	@Test
	void shouldHandleNativeProcedureAndReferralOrderEntries() throws InterruptedException {
		String procedureIdentifier = UUID.randomUUID().toString();
		String referralIdentifier = UUID.randomUUID().toString();
		
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(2);
		result.setResultWaitTime(100);
		
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(2);
		fhir.whenAnyExchangeReceived(exchange -> {
			ServiceRequest serviceRequest = new ServiceRequest();
			serviceRequest.setId(exchange.getProperty("event", Event.class).getIdentifier());
			exchange.getMessage().setBody(serviceRequest);
		});
		
		MockEndpoint sqlOrderType = getMockEndpoint("mock:sql-order-type");
		sqlOrderType.expectedMessageCount(2);
		sqlOrderType.whenAnyExchangeReceived(exchange -> {
			Event event = exchange.getProperty("event", Event.class);
			String orderTypeUuid = procedureIdentifier.equals(event.getIdentifier()) ? PROCEDURE_ORDER_TYPE_UUID
			        : REFERRAL_ORDER_TYPE_UUID;
			exchange.getMessage().setBody(Collections.singletonList(Collections.singletonMap("uuid", orderTypeUuid)));
		});
		
		MockEndpoint sqlOrders = getMockEndpoint("mock:sql-orders");
		sqlOrders.expectedMessageCount(2);
		sqlOrders.whenAnyExchangeReceived(exchange -> {
			Map<String, Object> output = new HashMap<>();
			output.put("voided", 0);
			output.put("order_action", "NEW");
			output.put("previous_order_id", 1);
			exchange.getMessage().setBody(Collections.singletonList(output));
		});
		
		getMockEndpoint("mock:sql-previous-order").expectedMessageCount(0);
		
		sendOrderEvent(procedureIdentifier);
		sendOrderEvent(referralIdentifier);
		
		result.assertIsSatisfied();
		fhir.assertIsSatisfied();
		sqlOrderType.assertIsSatisfied();
		sqlOrders.assertIsSatisfied();
		assertThat(result.getExchanges().get(0).getMessage().getBody(), instanceOf(ServiceRequest.class));
		assertThat(result.getExchanges().get(1).getMessage().getBody(), instanceOf(ServiceRequest.class));
		assertThat(
		    result.getExchanges().get(0).getMessage().getHeader(HEADER_ORDER_TYPE_UUID),
		    equalTo(PROCEDURE_ORDER_TYPE_UUID));
		assertThat(
		    result.getExchanges().get(1).getMessage().getHeader(HEADER_ORDER_TYPE_UUID),
		    equalTo(REFERRAL_ORDER_TYPE_UUID));
	}
	
	@Test
	void shouldDropNonTestOrderEntry() throws InterruptedException {
		// Arrange
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(0);
		result.setResultWaitTime(100);
		
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(0);
		fhir.whenAnyExchangeReceived((exchange) -> {
			Message fhirOutput = exchange.getMessage();
			OperationOutcome operationOutcome = new OperationOutcome();
			fhirOutput.setBody(operationOutcome);
		});
		
		MockEndpoint sqlOrderType = getMockEndpoint("mock:sql-order-type");
		sqlOrderType.expectedMessageCount(1);
		sqlOrderType.whenAnyExchangeReceived((exchange) -> {
			Message sqlOutput = exchange.getMessage();
			Map<String, String> map = new HashMap<>();
			map.put("uuid", DRUG_ORDER_TYPE_UUID);
			sqlOutput.setBody(Collections.singletonList(map));
		});
		
		MockEndpoint sqlOrders = getMockEndpoint("mock:sql-orders");
		sqlOrders.expectedMessageCount(0);
		sqlOrders.whenAnyExchangeReceived((exchange) -> {
			Message sqlOutput = exchange.getMessage();
			Map<String, String> output = new HashMap<>();
			output.put("voided", String.valueOf(0));
			output.put("order_action", "NEW");
			output.put("previous_order_id", String.valueOf(1));
			sqlOutput.setBody(Collections.singletonList(output));
		});
		
		MockEndpoint sqlPreviousOrder = getMockEndpoint("mock:sql-previous-order");
		sqlPreviousOrder.expectedMessageCount(0);
		sqlPreviousOrder.setResultWaitTime(100);
		sqlPreviousOrder.whenAnyExchangeReceived((exchange) -> {
			Message sqlOutput = exchange.getMessage();
			sqlOutput.setBody(Collections.singletonList(Collections.singletonMap("uuid", UUID.randomUUID().toString())));
		});
		
		// Act
		template.send((exchange) -> {
			Event event = new Event();
			event.setTableName("orders");
			event.setOperation("c");
			event.setIdentifier(UUID.randomUUID().toString());
			exchange.setProperty("event", event);
			Message in = exchange.getIn();
			in.setBody("");
		});
		
		// Assert
		result.assertIsSatisfied();
		fhir.assertIsSatisfied();
		sqlOrderType.assertIsSatisfied();
		sqlOrders.assertIsSatisfied();
		sqlPreviousOrder.assertIsSatisfied();
	}
	
	@Test
	void shouldSkipUnknownEntry() throws InterruptedException {
		// Arrange
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(0);
		result.setResultWaitTime(100);
		
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(0);
		
		// Act
		template.send((exchange) -> {
			Event event = new Event();
			event.setTableName("unknown_table");
			event.setOperation("c");
			event.setIdentifier(UUID.randomUUID().toString());
			exchange.setProperty("event", event);
			Message in = exchange.getIn();
			in.setBody("");
		});
		
		// Assert
		result.assertIsSatisfied();
		fhir.assertIsSatisfied();
	}

	@Test
	void shouldRejectPhysicalDeleteBeforeOutgoingDelivery() throws InterruptedException {
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(0);
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(0);
		MockEndpoint sqlOrderType = getMockEndpoint("mock:sql-order-type");
		sqlOrderType.expectedMessageCount(1);
		sqlOrderType.whenAnyExchangeReceived(exchange -> exchange.getMessage()
		        .setBody(Collections.singletonList(Collections.singletonMap("uuid", TEST_ORDER_TYPE_UUID))));
		getMockEndpoint("mock:sql-orders").expectedMessageCount(0);
		getMockEndpoint("mock:sql-previous-order").expectedMessageCount(0);

		Exchange sent = template.send(exchange -> {
			Event event = new Event();
			event.setTableName("orders");
			event.setOperation("d");
			event.setIdentifier(UUID.randomUUID().toString());
			event.setPreviousState(Collections.singletonMap("order_type_id", 1));
			exchange.setProperty("event", event);
		});

		assertThat(sent.getException(), instanceOf(EIPException.class));
		result.assertIsSatisfied();
		fhir.assertIsSatisfied();
		sqlOrderType.assertIsSatisfied();
	}

	@Test
	void shouldRejectSoftVoidBeforeOutgoingDelivery() throws InterruptedException {
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(0);
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(0);
		MockEndpoint sqlOrderType = getMockEndpoint("mock:sql-order-type");
		sqlOrderType.expectedMessageCount(2);
		sqlOrderType.whenAnyExchangeReceived(exchange -> exchange.getMessage()
		        .setBody(Collections.singletonList(Collections.singletonMap("uuid", TEST_ORDER_TYPE_UUID))));
		MockEndpoint sqlOrders = getMockEndpoint("mock:sql-orders");
		sqlOrders.expectedMessageCount(2);
		Object[] nativeVoidedValues = { Boolean.TRUE, 1 };
		AtomicInteger nativeVoidedIndex = new AtomicInteger();
		sqlOrders.whenAnyExchangeReceived(exchange -> exchange.getMessage().setBody(Collections.singletonList(
		    Collections.singletonMap("voided", nativeVoidedValues[nativeVoidedIndex.getAndIncrement()]))));
		getMockEndpoint("mock:sql-previous-order").expectedMessageCount(0);

		for (Object ignored : nativeVoidedValues) {
			Exchange sent = sendOrderEvent(
			    UUID.randomUUID().toString());
			assertThat(sent.getException(), instanceOf(EIPException.class));
		}
		result.assertIsSatisfied();
		fhir.assertIsSatisfied();
		sqlOrderType.assertIsSatisfied();
		sqlOrders.assertIsSatisfied();
	}

	@Test
	void shouldPreserveHydratedPreviousRequestForDiscontinuation() throws InterruptedException {
		String previousOrderUuid = UUID.randomUUID().toString();
		MockEndpoint result = getMockEndpoint("mock:result");
		result.expectedMessageCount(1);
		MockEndpoint sqlOrderType = getMockEndpoint("mock:sql-order-type");
		sqlOrderType.expectedMessageCount(1);
		sqlOrderType.whenAnyExchangeReceived(exchange -> exchange.getMessage()
		        .setBody(Collections.singletonList(Collections.singletonMap("uuid", TEST_ORDER_TYPE_UUID))));
		MockEndpoint sqlOrders = getMockEndpoint("mock:sql-orders");
		sqlOrders.expectedMessageCount(1);
		sqlOrders.whenAnyExchangeReceived(exchange -> {
			Map<String, Object> row = new HashMap<>();
			row.put("voided", 0);
			row.put("order_action", "DISCONTINUE");
			row.put("previous_order_id", 1);
			exchange.getMessage().setBody(Collections.singletonList(row));
		});
		MockEndpoint sqlPreviousOrder = getMockEndpoint("mock:sql-previous-order");
		sqlPreviousOrder.expectedMessageCount(1);
		sqlPreviousOrder.whenAnyExchangeReceived(exchange -> exchange.getMessage()
		        .setBody(Collections.singletonList(Collections.singletonMap("uuid", previousOrderUuid))));
		MockEndpoint fhir = getMockEndpoint("mock:fhir");
		fhir.expectedMessageCount(1);
		fhir.whenAnyExchangeReceived(exchange ->
		    exchange.getMessage().setBody(new ServiceRequest().setId(previousOrderUuid)));

		sendOrderEvent(UUID.randomUUID().toString());

		result.assertIsSatisfied();
		Message message = result.getExchanges().get(0).getMessage();
		assertThat(message.getHeader(HEADER_FHIR_EVENT_TYPE), equalTo("d"));
		assertThat(message.getBody(), instanceOf(ServiceRequest.class));
		assertThat(((ServiceRequest) message.getBody()).getIdElement().getIdPart(), equalTo(previousOrderUuid));
		fhir.assertIsSatisfied();
		sqlOrderType.assertIsSatisfied();
		sqlOrders.assertIsSatisfied();
		sqlPreviousOrder.assertIsSatisfied();
	}
	
	private Exchange sendOrderEvent(String identifier) {
		return template.send(exchange -> {
			Event event = new Event();
			event.setTableName("orders");
			event.setOperation("c");
			event.setIdentifier(identifier);
			exchange.setProperty("event", event);
			exchange.getIn().setBody("");
		});
	}
}
