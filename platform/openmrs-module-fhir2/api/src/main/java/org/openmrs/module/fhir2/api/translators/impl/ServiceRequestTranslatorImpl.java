/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.fhir2.api.translators.impl;

import static lombok.AccessLevel.PROTECTED;
import static org.apache.commons.lang3.Validate.notNull;
import static org.openmrs.module.fhir2.api.translators.impl.FhirTranslatorUtils.getLastUpdated;
import static org.openmrs.module.fhir2.api.translators.impl.FhirTranslatorUtils.getVersionId;
import static org.openmrs.module.fhir2.api.translators.impl.ReferenceHandlingTranslator.createOrderReference;

import javax.annotation.Nonnull;

import java.util.Collection;
import java.util.Collections;
import java.util.List;
import java.util.stream.Collectors;

import ca.uhn.fhir.rest.api.server.IBundleProvider;
import ca.uhn.fhir.rest.param.ReferenceAndListParam;
import ca.uhn.fhir.rest.param.ReferenceOrListParam;
import ca.uhn.fhir.rest.param.ReferenceParam;
import lombok.Getter;
import lombok.Setter;
import org.hl7.fhir.r4.model.Period;
import org.hl7.fhir.r4.model.Reference;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.hl7.fhir.r4.model.Task;
import org.openmrs.Encounter;
import org.openmrs.Order;
import org.openmrs.Provider;
import org.openmrs.ServiceOrder;
import org.openmrs.module.fhir2.api.FhirTaskService;
import org.openmrs.module.fhir2.api.search.param.TaskSearchParams;
import org.openmrs.module.fhir2.api.translators.ConceptTranslator;
import org.openmrs.module.fhir2.api.translators.EncounterReferenceTranslator;
import org.openmrs.module.fhir2.api.translators.OrderIdentifierTranslator;
import org.openmrs.module.fhir2.api.translators.PatientReferenceTranslator;
import org.openmrs.module.fhir2.api.translators.PractitionerReferenceTranslator;
import org.openmrs.module.fhir2.api.translators.ServiceRequestExtensionTranslator;
import org.openmrs.module.fhir2.api.translators.ServiceRequestTranslator;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
public class ServiceRequestTranslatorImpl implements ServiceRequestTranslator<Order> {
	
	private static final int START_INDEX = 0;
	
	private static final int END_INDEX = 1;
	
	@Getter(PROTECTED)
	@Setter(value = PROTECTED, onMethod_ = @Autowired)
	private FhirTaskService taskService;
	
	@Getter(PROTECTED)
	@Setter(value = PROTECTED, onMethod_ = @Autowired)
	private ConceptTranslator conceptTranslator;
	
	@Getter(PROTECTED)
	@Setter(value = PROTECTED, onMethod_ = @Autowired)
	private PatientReferenceTranslator patientReferenceTranslator;
	
	@Getter(PROTECTED)
	@Setter(value = PROTECTED, onMethod_ = @Autowired)
	private EncounterReferenceTranslator<Encounter> encounterReferenceTranslator;
	
	@Getter(PROTECTED)
	@Setter(value = PROTECTED, onMethod_ = @Autowired)
	private PractitionerReferenceTranslator<Provider> providerReferenceTranslator;
	
	@Getter(PROTECTED)
	@Setter(value = PROTECTED, onMethod_ = @Autowired)
	private OrderIdentifierTranslator orderIdentifierTranslator;
	
	private List<ServiceRequestExtensionTranslator> extensionTranslators = Collections.emptyList();
	
	@Autowired(required = false)
	public void setExtensionTranslators(List<ServiceRequestExtensionTranslator> extensionTranslators) {
		this.extensionTranslators = extensionTranslators;
	}
	
	@Override
	public ServiceRequest toFhirResource(@Nonnull Order order) {
		notNull(order, "The Order object should not be null");
		if (!(order instanceof ServiceOrder)) {
			throw new IllegalArgumentException("Only ServiceOrder subtypes can be translated to ServiceRequest");
		}
		ServiceOrder serviceOrder = (ServiceOrder) order;
		List<Task> serviceRequestTasks = getServiceRequestTasks(order.getUuid());
		
		ServiceRequest serviceRequest = new ServiceRequest();
		
		serviceRequest.setId(order.getUuid());
		
		serviceRequest.setStatus(determineServiceRequestStatus(order, serviceRequestTasks));
		
		if (order.getOrderNumber() != null) {
			serviceRequest.addIdentifier(orderIdentifierTranslator.toFhirResource(order));
		}
		
		serviceRequest.setCode(conceptTranslator.toFhirResource(order.getConcept()));
		
		serviceRequest.setIntent(ServiceRequest.ServiceRequestIntent.ORDER);
		
		if (order.getUrgency() == Order.Urgency.STAT) {
			serviceRequest.setPriority(ServiceRequest.ServiceRequestPriority.STAT);
		} else if (order.getUrgency() != null) {
			serviceRequest.setPriority(ServiceRequest.ServiceRequestPriority.ROUTINE);
		}
		
		serviceRequest.setSubject(patientReferenceTranslator.toFhirResource(order.getPatient()));
		
		serviceRequest.setEncounter(encounterReferenceTranslator.toFhirResource(order.getEncounter()));
		
		serviceRequest.setRequester(providerReferenceTranslator.toFhirResource(order.getOrderer()));
		
		Reference performer = determineServiceRequestPerformer(serviceRequestTasks);
		if (performer != null) {
			serviceRequest.setPerformer(Collections.singletonList(performer));
		}
		
		serviceRequest
		        .setOccurrence(new Period().setStart(order.getEffectiveStartDate()).setEnd(order.getEffectiveStopDate()));
		
		if (order.getPreviousOrder() != null) {
			Reference orderReference = createOrderReference(order.getPreviousOrder(), orderIdentifierTranslator);
			if (orderReference != null) {
				switch (order.getAction()) {
					case DISCONTINUE:
					case REVISE:
						serviceRequest.setReplaces(Collections.singletonList(orderReference));
						break;
					case RENEW:
						serviceRequest.setBasedOn(Collections.singletonList(orderReference));
						break;
				}
			}
		}
		
		serviceRequest.getMeta().setLastUpdated(getLastUpdated(order));
		serviceRequest.getMeta().setVersionId(getVersionId(order));
		
		extensionTranslators.stream().filter(translator -> translator.supports(serviceOrder))
		        .forEach(translator -> translator.translate(serviceOrder, serviceRequest));
		
		return serviceRequest;
	}
	
	@Override
	public Order toOpenmrsType(@Nonnull ServiceRequest resource) {
		throw new UnsupportedOperationException();
	}
	
	private ServiceRequest.ServiceRequestStatus determineServiceRequestStatus(Order order, List<Task> tasks) {
		if (order.getVoided()) {
			return ServiceRequest.ServiceRequestStatus.ENTEREDINERROR;
		} else if (tasks.stream().anyMatch(task -> task.getStatus() == Task.TaskStatus.COMPLETED)) {
			return ServiceRequest.ServiceRequestStatus.COMPLETED;
		} else if (order.getAction() == Order.Action.DISCONTINUE || order.isDiscontinuedRightNow() || order.isExpired()) {
			return ServiceRequest.ServiceRequestStatus.REVOKED;
		}
		return ServiceRequest.ServiceRequestStatus.ACTIVE;
	}
	
	private List<Task> getServiceRequestTasks(String orderUuid) {
		IBundleProvider results = taskService.searchForTasks(new TaskSearchParams(
		        new ReferenceAndListParam()
		                .addAnd(new ReferenceOrListParam().add(new ReferenceParam("ServiceRequest", null, orderUuid))),
		        null, null, null, null, null, null, null, null));
		
		return results.getResources(START_INDEX, END_INDEX).stream().map(p -> (Task) p).collect(Collectors.toList());
	}
	
	private Reference determineServiceRequestPerformer(Collection<Task> serviceRequestTasks) {
		if (serviceRequestTasks.size() != 1) {
			return null;
		}
		
		return serviceRequestTasks.iterator().next().getOwner();
	}
}
