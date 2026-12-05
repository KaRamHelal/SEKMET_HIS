package org.openmrs.eip.fhir.routes.resources;

import static org.openmrs.eip.fhir.Constants.HEADER_FHIR_EVENT_TYPE;
import static org.openmrs.eip.fhir.Constants.PROP_EVENT_OPERATION;

import org.apache.camel.LoggingLevel;
import org.openmrs.eip.fhir.FhirResource;
import org.openmrs.eip.mysql.watcher.Event;
import org.springframework.stereotype.Component;

@Component
public class ProcedureRouter extends BaseFhirResourceRouter {
	
	ProcedureRouter() {
		super(FhirResource.PROCEDURE);
	}
	
	@Override
	public void configure() {
		from(FhirResource.PROCEDURE.incomingUrl()).routeId("fhir-procedure-router").filter(isSupportedTable())
		        .log(LoggingLevel.INFO, "Processing ${exchangeProperty.event.tableName} message").choice()
		        .when(simple("${exchangeProperty.event.operation} == 'd'")).setHeader(HEADER_FHIR_EVENT_TYPE, constant("d"))
		        .setBody(exchangeProperty("event")).to(FhirResource.PROCEDURE.outgoingUrl())
		        .when(exchange -> isSoftVoid(exchange.getProperty("event", Event.class)))
		        .setHeader(HEADER_FHIR_EVENT_TYPE, constant("v")).setBody(exchangeProperty("event"))
		        .to(FhirResource.PROCEDURE.outgoingUrl()).otherwise()
		        .toD("fhir:read/resourceById?resourceClass=Procedure&stringId=${exchangeProperty.event.identifier}")
		        .setHeader(HEADER_FHIR_EVENT_TYPE, simple("${exchangeProperty." + PROP_EVENT_OPERATION + "}"))
		        .to(FhirResource.PROCEDURE.outgoingUrl()).end();
	}

	private boolean isSoftVoid(Event event) {
		if (event == null || event.getCurrentState() == null) {
			return false;
		}
		Object voided = event.getCurrentState().get("voided");
		return Boolean.TRUE.equals(voided) || (voided instanceof Number && ((Number) voided).intValue() == 1);
	}
}
