/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.fhir2.api.impl;

import javax.annotation.Nonnull;

import java.util.Optional;

import ca.uhn.fhir.rest.api.server.IBundleProvider;
import ca.uhn.fhir.rest.param.NumberParam;
import ca.uhn.fhir.rest.param.StringParam;
import ca.uhn.fhir.rest.server.exceptions.InvalidRequestException;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.Setter;
import org.hl7.fhir.r4.model.Observation;
import org.openmrs.Obs;
import org.openmrs.api.context.Context;
import org.openmrs.module.fhir2.FhirConstants;
import org.openmrs.module.fhir2.api.FhirObservationService;
import org.openmrs.module.fhir2.api.dao.FhirObservationDao;
import org.openmrs.module.fhir2.api.search.SearchQuery;
import org.openmrs.module.fhir2.api.search.SearchQueryInclude;
import org.openmrs.module.fhir2.api.search.param.ObservationSearchParams;
import org.openmrs.module.fhir2.api.search.param.SearchParameterMap;
import org.openmrs.module.fhir2.api.translators.ObservationTranslator;
import org.openmrs.module.fhir2.api.translators.OpenmrsFhirTranslator;
import org.openmrs.module.fhir2.api.translators.UpdatableOpenmrsTranslator;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
public class FhirObservationServiceImpl extends BaseFhirService<Observation, org.openmrs.Obs> implements FhirObservationService {
	
	@Getter(value = AccessLevel.PROTECTED)
	@Setter(value = AccessLevel.PACKAGE, onMethod_ = @Autowired)
	private FhirObservationDao dao;
	
	@Getter(value = AccessLevel.PROTECTED)
	@Setter(value = AccessLevel.PACKAGE, onMethod_ = @Autowired)
	private ObservationTranslator translator;
	
	@Getter(value = AccessLevel.PROTECTED)
	@Setter(value = AccessLevel.PACKAGE, onMethod_ = @Autowired)
	private SearchQueryInclude<Observation> searchQueryInclude;
	
	@Getter(value = AccessLevel.PROTECTED)
	@Setter(value = AccessLevel.PACKAGE, onMethod_ = @Autowired)
	private SearchQuery<Obs, Observation, FhirObservationDao, ObservationTranslator, SearchQueryInclude<Observation>> searchQuery;
	
	@Override
	public IBundleProvider searchForObservations(ObservationSearchParams observationSearchParams) {
		return searchQuery.getQueryResults(observationSearchParams.toSearchParameterMap(), dao, translator,
		    searchQueryInclude);
	}
	
	@Override
	public IBundleProvider getLastnObservations(NumberParam max, ObservationSearchParams observationSearchParams) {
		
		SearchParameterMap theParams = observationSearchParams.toSearchParameterMap()
		        .addParameter(FhirConstants.LASTN_OBSERVATION_SEARCH_HANDLER, new StringParam())
		        .addParameter(FhirConstants.MAX_SEARCH_HANDLER, Optional.ofNullable(max).orElse(new NumberParam(1)));
		
		return searchQuery.getQueryResults(theParams, dao, translator, searchQueryInclude);
	}
	
	@Override
	public IBundleProvider getLastnEncountersObservations(NumberParam max, ObservationSearchParams observationSearchParams) {
		
		SearchParameterMap theParams = observationSearchParams.toSearchParameterMap()
		        .addParameter(FhirConstants.LASTN_ENCOUNTERS_SEARCH_HANDLER, new StringParam())
		        .addParameter(FhirConstants.MAX_SEARCH_HANDLER, Optional.ofNullable(max).orElse(new NumberParam(1)));
		
		return searchQuery.getQueryResults(theParams, dao, translator, searchQueryInclude);
	}
	
	@Override
	public Observation create(@Nonnull Observation newResource) {
		if (newResource == null) {
			return super.create(newResource);
		}
		Obs translated = getTranslator().toOpenmrsType(newResource);
		if (!hasImagingOrder(translated)) {
			return super.create(newResource);
		}
		String suppliedUuid = newResource.hasId() ? newResource.getIdElement().getIdPart() : null;
		translated.setUuid(suppliedUuid);
		validateImagingNarrative(translated, suppliedUuid, true, newResource.getBasedOn().size());
		validateObject(translated);
		return getTranslator().toFhirResource(getDao().createOrUpdate(translated));
	}
	
	@Override
	@SuppressWarnings("unchecked")
	protected Observation applyUpdate(org.openmrs.Obs existingObject, Observation updatedResource) {
		boolean existingImagingNarrative = hasImagingOrder(existingObject);
		String existingUuid = existingObject == null ? null : existingObject.getUuid();
		if (existingImagingNarrative && existingObject.getStatus() != Obs.Status.PRELIMINARY) {
			throw new InvalidRequestException("Only a preliminary imaging narrative Observation can be changed");
		}
		OpenmrsFhirTranslator<Obs, Observation> translator = getTranslator();
		
		org.openmrs.Obs updatedObject;
		if (translator instanceof UpdatableOpenmrsTranslator) {
			UpdatableOpenmrsTranslator<org.openmrs.Obs, Observation> updatableOpenmrsTranslator = (UpdatableOpenmrsTranslator<org.openmrs.Obs, Observation>) translator;
			updatedObject = updatableOpenmrsTranslator.toOpenmrsType(existingObject, updatedResource);
		} else {
			updatedObject = translator.toOpenmrsType(updatedResource);
		}
		if (existingImagingNarrative) {
			validateImagingNarrative(updatedObject, existingUuid, false, updatedResource.getBasedOn().size());
		}
		
		validateObject(updatedObject);
		
		return translator.toFhirResource(Context.getObsService().saveObs(updatedObject, "Updated via the FHIR2 API"));
	}
	
	@Override
	public void delete(String uuid) {
		Obs existingObject = uuid == null ? null : getDao().get(uuid);
		if (isFinalImagingNarrative(existingObject)) {
			throw new InvalidRequestException("A final imaging narrative Observation cannot be deleted");
		}
		super.delete(uuid);
	}
	
	private boolean isFinalImagingNarrative(Obs obs) {
		return hasImagingOrder(obs) && !obs.getVoided() && obs.getStatus() == Obs.Status.FINAL && obs.getConcept() != null
		        && obs.getUuid() != null && obs.getUuid().equals(obs.getOrder().getUuid())
		        && FhirConstants.RADIOLOGY_RESULTS_CONCEPT_UUID.equals(obs.getConcept().getUuid());
	}
	
	private boolean hasImagingOrder(Obs obs) {
		return obs != null && obs.getOrder() != null && obs.getOrder().getOrderType() != null
		        && FhirConstants.IMAGING_ORDER_TYPE_UUID.equals(obs.getOrder().getOrderType().getUuid());
	}
	
	private void validateImagingNarrative(Obs obs, String expectedUuid, boolean creating, int basedOnCount) {
		if (isBlank(expectedUuid) || basedOnCount != 1 || !expectedUuid.equals(obs.getUuid())
		        || !expectedUuid.equals(obs.getOrder().getUuid())) {
			throw new InvalidRequestException("An imaging narrative Observation must use its exact order UUID");
		}
		if (!sameUuid(obs.getOrder().getPatient(), obs.getPerson())) {
			throw new InvalidRequestException("An imaging narrative Observation must use its order patient");
		}
		if (!sameUuid(obs.getOrder().getEncounter(), obs.getEncounter())) {
			throw new InvalidRequestException("An imaging narrative Observation must use its order encounter");
		}
		if (obs.getConcept() == null || !FhirConstants.RADIOLOGY_RESULTS_CONCEPT_UUID.equals(obs.getConcept().getUuid())) {
			throw new InvalidRequestException("An imaging narrative Observation must use the radiology results concept");
		}
		if (obs.getStatus() != Obs.Status.PRELIMINARY && obs.getStatus() != Obs.Status.FINAL) {
			throw new InvalidRequestException("An imaging narrative Observation must be preliminary or final");
		}
		if (creating && obs.getStatus() != Obs.Status.PRELIMINARY) {
			throw new InvalidRequestException("An imaging narrative Observation must begin as preliminary");
		}
		if (isBlank(obs.getValueText())) {
			throw new InvalidRequestException("An imaging narrative Observation requires a nonblank narrative");
		}
	}
	
	private boolean isBlank(String value) {
		return value == null || value.trim().isEmpty();
	}
	
	private boolean sameUuid(org.openmrs.OpenmrsObject left, org.openmrs.OpenmrsObject right) {
		return left != null && right != null && !isBlank(left.getUuid()) && left.getUuid().equals(right.getUuid());
	}
}
