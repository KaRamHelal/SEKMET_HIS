package org.openmrs.eip.fhir.routes.resources;

import static org.openmrs.eip.fhir.Constants.HEADER_FHIR_EVENT_TYPE;
import static org.openmrs.eip.fhir.Constants.HEADER_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.IMAGING_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.PROCEDURE_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.PROP_EVENT_OPERATION;
import static org.openmrs.eip.fhir.Constants.REFERRAL_ORDER_TYPE_UUID;
import static org.openmrs.eip.fhir.Constants.TEST_ORDER_TYPE_UUID;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import org.apache.camel.Exchange;
import org.apache.camel.LoggingLevel;
import org.openmrs.eip.EIPException;
import org.openmrs.eip.fhir.FhirResource;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import lombok.Setter;

@Component
@Setter
public class ServiceRequestRouter extends BaseFhirResourceRouter {
	
	private static final String HEADER_EVENT_IDENTIFIER = "eipEventIdentifier";
	
	private static final String HEADER_ORDER_TYPE_ID = "eipOrderTypeId";
	
	private static final String HEADER_PREVIOUS_ORDER_ID = "eipPreviousOrderId";
	
	@Value("${eip.test.order.type.uuid}")
	private String testOrderTypeUuid;
	
	@Value("${eip.imaging.order.type.uuid}")
	private String imagingOrderTypeUuid;
	
	@Value("${eip.procedure.order.type.uuid}")
	private String procedureOrderTypeUuid;
	
	@Value("${eip.referral.order.type.uuid}")
	private String referralOrderTypeUuid;
	
	ServiceRequestRouter() {
		super(FhirResource.SERVICEREQUEST);
	}
	
	@Override
	public void configure() {
		Set<String> admittedOrderTypeUuids = admittedOrderTypeUuids();
		from(FhirResource.SERVICEREQUEST.incomingUrl()).routeId("fhir-servicerequest-router").filter(isSupportedTable())
		        .process(this::prepareOrderTypeLookup)
		        .toD(
		            "sql:SELECT ot.uuid AS uuid FROM order_type ot LEFT JOIN orders o ON o.order_type_id = ot.order_type_id "
		                    + "WHERE o.uuid = :#eipEventIdentifier OR ot.order_type_id = :#eipOrderTypeId LIMIT 1"
		                    + "?dataSource=#openmrsDataSource")
		        .process(exchange -> requireRow(exchange, "order type"))
		        .setHeader(HEADER_ORDER_TYPE_UUID, simple("${body['uuid']}"))
		        .filter(exchange -> admittedOrderTypeUuids
		                .contains(exchange.getMessage().getHeader(HEADER_ORDER_TYPE_UUID, String.class)))
		        .log(LoggingLevel.INFO, "Processing ${exchangeProperty.event.tableName} message")
		        .process(this::rejectPhysicalDelete)
		        .toD("sql:SELECT voided, order_action, previous_order_id FROM orders "
		                + "WHERE uuid = :#eipEventIdentifier?dataSource=#openmrsDataSource")
		        .process(exchange -> requireRow(exchange, "order")).process(this::rejectSoftVoid).choice()
		        .when(simple("${body['order_action']} == 'DISCONTINUE'"))
		        .setHeader(HEADER_PREVIOUS_ORDER_ID, simple("${body['previous_order_id']}"))
		        .toD("sql:SELECT uuid FROM orders WHERE order_id = :#eipPreviousOrderId?dataSource=#openmrsDataSource")
		        .process(exchange -> requireRow(exchange, "previous order"))
		        .toD("fhir:read/resourceById?resourceClass=ServiceRequest&stringId=${body['uuid']}")
		        .setHeader(HEADER_FHIR_EVENT_TYPE, constant("d")).to(FhirResource.SERVICEREQUEST.outgoingUrl()).otherwise()
		        .toD("fhir:read/resourceById?resourceClass=ServiceRequest&stringId=${exchangeProperty.event.identifier}")
		        .setHeader(HEADER_FHIR_EVENT_TYPE, simple("${exchangeProperty." + PROP_EVENT_OPERATION + "}"))
		        .to(FhirResource.SERVICEREQUEST.outgoingUrl()).endChoice().end();
	}
	
	Set<String> admittedOrderTypeUuids() {
		Set<String> configured = new LinkedHashSet<>();
		for (String value : new String[] { testOrderTypeUuid, imagingOrderTypeUuid, procedureOrderTypeUuid,
		        referralOrderTypeUuid }) {
			if (value != null && !value.isBlank()) {
				configured.add(value);
			}
		}
		if (!configured.isEmpty()) {
			return configured;
		}
		return new LinkedHashSet<>(List.of(TEST_ORDER_TYPE_UUID, IMAGING_ORDER_TYPE_UUID,
		        PROCEDURE_ORDER_TYPE_UUID, REFERRAL_ORDER_TYPE_UUID));
	}
	
	private void prepareOrderTypeLookup(Exchange exchange) {
		Event event = exchange.getProperty("event", Event.class);
		exchange.getMessage().setHeader(HEADER_EVENT_IDENTIFIER, event.getIdentifier());
		Map<String, Object> state = event.getCurrentState() != null ? event.getCurrentState() : event.getPreviousState();
		Object orderTypeId = state == null ? null : state.get("order_type_id");
		exchange.getMessage().setHeader(HEADER_ORDER_TYPE_ID, orderTypeId == null ? -1 : orderTypeId);
	}
	
	private void requireRow(Exchange exchange, String resourceName) {
		List<?> rows = exchange.getMessage().getBody(List.class);
		if (rows == null || rows.isEmpty()) {
			Event event = exchange.getProperty("event", Event.class);
			throw new EIPException("Unable to resolve " + resourceName + " for event " + event);
		}
		exchange.getMessage().setBody(rows.get(0));
	}

	private void rejectPhysicalDelete(Exchange exchange) {
		Event event = exchange.getProperty("event", Event.class);
		if ("d".equals(event.getOperation())) {
			throw new EIPException("Physical deletion is unsupported for ServiceRequest " + event.getIdentifier());
		}
	}

	private void rejectSoftVoid(Exchange exchange) {
		Map<?, ?> order = exchange.getMessage().getBody(Map.class);
		Object voided = order.get("voided");
		if (Boolean.TRUE.equals(voided) || "1".equals(String.valueOf(voided))) {
			Event event = exchange.getProperty("event", Event.class);
			throw new EIPException("Soft void is unsupported for ServiceRequest " + event.getIdentifier());
		}
	}
}
