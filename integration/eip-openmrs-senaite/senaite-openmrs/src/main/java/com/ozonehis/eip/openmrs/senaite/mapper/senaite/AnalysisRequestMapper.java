/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.mapper.senaite;

import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.request.AnalysisRequest;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequestTemplate.AnalysisRequestTemplateDTO;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequestTemplate.response.Analyses;
import com.ozonehis.eip.openmrs.senaite.model.contact.ContactDTO;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.Arrays;
import java.util.Date;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class AnalysisRequestMapper {

    private static final String SENAITE_HIGHEST_PRIORITY = "1";

    private static final String SENAITE_DEFAULT_PRIORITY = "3";

    private static final String FULFILLMENT_EXTENSION =
            "https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment";

    public AnalysisRequest toSenaite(
            ContactDTO contactDTO,
            AnalysisRequestTemplateDTO analysisRequestTemplateDTO,
            ServiceRequest serviceRequest) {
        if (serviceRequest == null) {
            return null;
        }
        AnalysisRequest analysisRequest = new AnalysisRequest();
        analysisRequest.setContact(contactDTO.getUid());
        analysisRequest.setDateSampled(convertOpenmrsDateToSenaiteDate(
                serviceRequest.getOccurrencePeriod().getStart()));
        analysisRequest.setClientSampleID(serviceRequest.getIdPart());
        analysisRequest.setReviewState("sample_due");
        boolean stat = serviceRequest.getPriority() == ServiceRequest.ServiceRequestPriority.STAT;
        analysisRequest.setPriority(stat ? SENAITE_HIGHEST_PRIORITY : SENAITE_DEFAULT_PRIORITY);
        org.hl7.fhir.r4.model.Extension fulfillment = serviceRequest.getExtensionByUrl(FULFILLMENT_EXTENSION);
        if (fulfillment != null) {
            String destination = childValue(fulfillment, "fulfillmentDestination");
            if ("external".equals(destination)) {
                analysisRequest.setOperatingOrganization(childValue(fulfillment, "operatingOrganization"));
                analysisRequest.setServiceLocation(childValue(fulfillment, "serviceLocation"));
            }
        }

        if (analysisRequestTemplateDTO != null) {

            analysisRequest.setTemplate(analysisRequestTemplateDTO.getUid());

            if (analysisRequestTemplateDTO.getSampleType() != null) {
                analysisRequest.setSampleType(
                        analysisRequestTemplateDTO.getSampleType().getUid());
            }
            if (analysisRequestTemplateDTO.getAnalysisProfile() != null) {
                analysisRequest.setProfiles(
                        analysisRequestTemplateDTO.getAnalysisProfile().getUid());
            }
            if (analysisRequestTemplateDTO.getAnalyses() != null) {
                analysisRequest.setAnalyses(getAnalysesUids(analysisRequestTemplateDTO.getAnalyses()));
            }
        }

        return analysisRequest;
    }

    private String childValue(org.hl7.fhir.r4.model.Extension parent, String url) {
        return parent.getExtension().stream()
                .filter(child -> url.equals(child.getUrl()))
                .map(org.hl7.fhir.r4.model.Extension::getValue)
                .filter(java.util.Objects::nonNull)
                .map(value -> {
                    if (value instanceof org.hl7.fhir.r4.model.Identifier) {
                        return ((org.hl7.fhir.r4.model.Identifier) value).getValue();
                    }
                    if (value instanceof org.hl7.fhir.r4.model.Reference) {
                        return ((org.hl7.fhir.r4.model.Reference) value).getReference();
                    }
                    return value.primitiveValue();
                })
                .findFirst()
                .orElse(null);
    }

    private String[] getAnalysesUids(Analyses[] analysesList) {

        return Arrays.stream(analysesList).map(Analyses::getServiceUid).toArray(String[]::new);
    }

    public String convertOpenmrsDateToSenaiteDate(Date openmrsDate) {
        long timestampInSeconds = openmrsDate.toInstant().getEpochSecond();
        Instant instant = Instant.ofEpochSecond(timestampInSeconds);

        return DateTimeFormatter.ISO_OFFSET_DATE_TIME.withZone(ZoneOffset.UTC).format(instant);
    }
}
