/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.fhir2.api.dao.impl;

import javax.annotation.Nonnull;
import javax.persistence.criteria.From;
import javax.persistence.criteria.Predicate;

import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.stream.Collectors;
import java.util.stream.Stream;

import ca.uhn.fhir.rest.param.DateRangeParam;
import ca.uhn.fhir.rest.param.ReferenceAndListParam;
import ca.uhn.fhir.rest.param.TokenAndListParam;
import lombok.extern.slf4j.Slf4j;
import org.openmrs.Order;
import org.openmrs.OrderType;
import org.openmrs.ServiceOrder;
import org.openmrs.api.APIException;
import org.openmrs.api.OrderService;
import org.openmrs.module.fhir2.FhirConstants;
import org.openmrs.module.fhir2.api.dao.FhirServiceRequestDao;
import org.openmrs.module.fhir2.api.dao.internals.OpenmrsFhirCriteriaContext;
import org.openmrs.module.fhir2.api.search.param.SearchParameterMap;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
@Slf4j
public class FhirServiceRequestDaoImpl extends BaseFhirDao<Order> implements FhirServiceRequestDao<Order> {
	
	private OrderService orderService;
	
	@Autowired
	void setOrderService(OrderService orderService) {
		this.orderService = orderService;
	}
	
	@Override
	public Order get(@Nonnull String uuid) {
		Order order = super.get(uuid);
		return order instanceof ServiceOrder ? order : null;
	}
	
	@Override
	public List<Order> get(@Nonnull Collection<String> uuids) {
		return super.get(uuids).stream().filter(ServiceOrder.class::isInstance).collect(Collectors.toList());
	}
	
	@Override
	public boolean hasDistinctResults() {
		return false;
	}
	
	@Override
	protected <U> void setupSearchParams(@Nonnull OpenmrsFhirCriteriaContext<Order, U> criteriaContext,
	        @Nonnull SearchParameterMap theParams) {
		addServiceOrderPredicate(criteriaContext);
		theParams.getParameters().forEach(entry -> {
			switch (entry.getKey()) {
				case FhirConstants.ENCOUNTER_REFERENCE_SEARCH_HANDLER:
					entry.getValue().forEach(param -> getSearchQueryHelper().handleEncounterReference(criteriaContext,
					    (ReferenceAndListParam) param.getParam(), "e"));
					break;
				case FhirConstants.PATIENT_REFERENCE_SEARCH_HANDLER:
					entry.getValue()
					        .forEach(patientReference -> getSearchQueryHelper().handlePatientReference(criteriaContext,
					            (ReferenceAndListParam) patientReference.getParam(), "patient"));
					break;
				case FhirConstants.CODED_SEARCH_HANDLER:
					entry.getValue().forEach(code -> handleCodedConcept(criteriaContext, (TokenAndListParam) code.getParam())
					        .ifPresent(criteriaContext::addPredicate));
					break;
				case FhirConstants.PARTICIPANT_REFERENCE_SEARCH_HANDLER:
					entry.getValue()
					        .forEach(participantReference -> getSearchQueryHelper().handleProviderReference(criteriaContext,
					            (ReferenceAndListParam) participantReference.getParam()));
					break;
				case FhirConstants.DATE_RANGE_SEARCH_HANDLER:
					entry.getValue().forEach(
					    dateRangeParam -> handleDateRange(criteriaContext, (DateRangeParam) dateRangeParam.getParam())
					            .ifPresent(d -> criteriaContext.addPredicate(d).finalizeQuery()));
					break;
				case FhirConstants.COMMON_SEARCH_HANDLER:
					handleCommonSearchParameters(criteriaContext, entry.getValue()).ifPresent(criteriaContext::addPredicate);
					break;
			}
		});
	}
	
	private <U> Optional<Predicate> handleCodedConcept(@Nonnull OpenmrsFhirCriteriaContext<Order, U> criteriaContext,
	        TokenAndListParam code) {
		if (code == null) {
			return Optional.empty();
		}
		
		From<?, ?> conceptJoin = criteriaContext.addJoin("concept", "c");
		return getSearchQueryHelper().handleCodeableConcept(criteriaContext, code, conceptJoin, "cm", "crt");
	}
	
	private <U> void addServiceOrderPredicate(OpenmrsFhirCriteriaContext<Order, U> criteriaContext) {
		Set<Class<? extends Order>> serviceOrderTypes = orderService.getOrderTypes(true).stream()
		        .map(this::resolveServiceOrderClass).filter(Optional::isPresent).map(Optional::get)
		        .collect(Collectors.toSet());
		if (serviceOrderTypes.isEmpty()) {
			criteriaContext.addPredicate(criteriaContext.getCriteriaBuilder().disjunction());
		} else {
			criteriaContext.addPredicate(criteriaContext.getRoot().type().in(serviceOrderTypes));
		}
	}
	
	@SuppressWarnings("unchecked")
	private Optional<Class<? extends Order>> resolveServiceOrderClass(OrderType orderType) {
		try {
			Class<?> orderClass = orderType.getJavaClass();
			return ServiceOrder.class.isAssignableFrom(orderClass) ? Optional.of((Class<? extends Order>) orderClass)
			        : Optional.empty();
		}
		catch (APIException e) {
			log.debug("Skipping unavailable OrderType {} with Java class {}", orderType.getUuid(),
			    orderType.getJavaClassName());
			return Optional.empty();
		}
	}
	
	private <T, U> Optional<Predicate> handleDateRange(@Nonnull OpenmrsFhirCriteriaContext<T, U> criteriaContext,
	        DateRangeParam dateRangeParam) {
		if (dateRangeParam == null) {
			return Optional.empty();
		}
		
		return Optional.of(criteriaContext.getCriteriaBuilder().and(toCriteriaArray(Stream.of(
		    Optional.of(criteriaContext.getCriteriaBuilder()
		            .or(toCriteriaArray(Stream.of(
		                getSearchQueryHelper().handleDate(criteriaContext, "scheduledDate", dateRangeParam.getLowerBound()),
		                getSearchQueryHelper().handleDate(criteriaContext, "dateActivated",
		                    dateRangeParam.getLowerBound()))))),
		    Optional.of(criteriaContext.getCriteriaBuilder().or(toCriteriaArray(Stream.of(
		        getSearchQueryHelper().handleDate(criteriaContext, "dateStopped", dateRangeParam.getUpperBound()),
		        getSearchQueryHelper().handleDate(criteriaContext, "autoExpireDate", dateRangeParam.getUpperBound())))))))));
	}
	
}
