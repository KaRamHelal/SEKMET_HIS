/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.senaite.handlers.senaite;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ozonehis.eip.openmrs.senaite.Constants;
import com.ozonehis.eip.openmrs.senaite.model.SenaiteResponseWrapper;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.AnalysisRequestDTO;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.AnalysisRequestMapper;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.request.AnalysisRequest;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.request.CancelAnalysisRequest;
import com.ozonehis.eip.openmrs.senaite.model.analysisRequest.response.AnalysisRequestItem;
import java.util.HashMap;
import java.util.Map;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.apache.camel.ProducerTemplate;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class AnalysisRequestHandler {

    private static final ObjectMapper objectMapper = new ObjectMapper();

    public AnalysisRequestDTO sendAnalysisRequest(
            ProducerTemplate producerTemplate, AnalysisRequest analysisRequest, String clientUID)
            throws JsonProcessingException {
        Map<String, Object> headers = new HashMap<>();
        headers.put(Constants.HEADER_CLIENT_UID, clientUID);
        String response = producerTemplate.requestBodyAndHeaders(
                "direct:senaite-create-analysis-request-route", analysisRequest, headers, String.class);
        TypeReference<SenaiteResponseWrapper<AnalysisRequestItem>> typeReference = new TypeReference<>() {};
        SenaiteResponseWrapper<AnalysisRequestItem> responseWrapper = objectMapper.readValue(response, typeReference);
        return AnalysisRequestMapper.map(responseWrapper);
    }

    public AnalysisRequestDTO getAnalysisRequestByClientIDAndClientSampleID(
            ProducerTemplate producerTemplate, String clientID, String clientSampleID) throws JsonProcessingException {
        Map<String, Object> headers = new HashMap<>();
        headers.put(Constants.HEADER_CLIENT_ID, clientID);
        headers.put(Constants.HEADER_CLIENT_SAMPLE_ID, clientSampleID);
        String response = producerTemplate.requestBodyAndHeaders(
                "direct:senaite-get-analysis-request-route", null, headers, String.class);

        TypeReference<SenaiteResponseWrapper<AnalysisRequestItem>> typeReference = new TypeReference<>() {};
        SenaiteResponseWrapper<AnalysisRequestItem> responseWrapper = objectMapper.readValue(response, typeReference);
        return AnalysisRequestMapper.map(responseWrapper);
    }

    public AnalysisRequestDTO getAnalysisRequestByClientSampleID(
            ProducerTemplate producerTemplate, String clientSampleID) throws JsonProcessingException {
        Map<String, Object> headers = new HashMap<>();
        headers.put(Constants.HEADER_CLIENT_SAMPLE_ID, clientSampleID);
        String response = producerTemplate.requestBodyAndHeaders(
                "direct:senaite-get-analysis-request-by-client-sample-id-route", null, headers, String.class);

        TypeReference<SenaiteResponseWrapper<AnalysisRequestItem>> typeReference = new TypeReference<>() {};
        SenaiteResponseWrapper<AnalysisRequestItem> responseWrapper = objectMapper.readValue(response, typeReference);
        return AnalysisRequestMapper.map(responseWrapper);
    }

    public SenaiteResponseWrapper<AnalysisRequestItem> getModifiedAnalysisRequests(
            ProducerTemplate producerTemplate, int batchStart) throws JsonProcessingException {
        Map<String, Object> headers = Map.of(Constants.HEADER_BATCH_START, batchStart);
        String response = producerTemplate.requestBodyAndHeaders(
                "direct:senaite-get-modified-analysis-requests-route", null, headers, String.class);
        TypeReference<SenaiteResponseWrapper<AnalysisRequestItem>> typeReference = new TypeReference<>() {};
        return objectMapper.readValue(response, typeReference);
    }

    public AnalysisRequestDTO getAnalysisRequestByUID(ProducerTemplate producerTemplate, String analysisRequestUID)
            throws JsonProcessingException {
        Map<String, Object> headers = Map.of(Constants.HEADER_ANALYSIS_REQUEST_UID, analysisRequestUID);
        String response = producerTemplate.requestBodyAndHeaders(
                "direct:senaite-get-analysis-request-by-uid-route", null, headers, String.class);
        TypeReference<SenaiteResponseWrapper<AnalysisRequestItem>> typeReference = new TypeReference<>() {};
        return AnalysisRequestMapper.map(objectMapper.readValue(response, typeReference));
    }

    public Map<String, Object> getAttachmentByUID(ProducerTemplate producerTemplate, String attachmentUID)
            throws JsonProcessingException {
        Map<String, Object> headers = Map.of(Constants.HEADER_ATTACHMENT_UID, attachmentUID);
        String response = producerTemplate.requestBodyAndHeaders(
                "direct:senaite-get-attachment-by-uid-route", null, headers, String.class);
        TypeReference<SenaiteResponseWrapper<Map<String, Object>>> typeReference = new TypeReference<>() {};
        SenaiteResponseWrapper<Map<String, Object>> wrapper = objectMapper.readValue(response, typeReference);
        if (wrapper.getItems() == null || wrapper.getItems().isEmpty()) {
            return null;
        }
        if (wrapper.getItems().size() != 1) {
            throw new IllegalStateException("Multiple SENAITE Attachments returned for one UID");
        }
        Map<String, Object> attachment = wrapper.getItems().get(0);
        if (!attachmentUID.equals(attachment.get("uid"))) {
            return null;
        }
        return attachment;
    }

    public AnalysisRequestDTO cancelAnalysisRequest(
            ProducerTemplate producerTemplate, CancelAnalysisRequest cancelAnalysisRequest, String analysisRequestUID)
            throws JsonProcessingException {
        Map<String, Object> headers = new HashMap<>();
        headers.put(Constants.HEADER_ANALYSIS_REQUEST_UID, analysisRequestUID);
        String response = producerTemplate.requestBodyAndHeaders(
                "direct:senaite-update-analysis-request-route", cancelAnalysisRequest, headers, String.class);
        TypeReference<SenaiteResponseWrapper<AnalysisRequestItem>> typeReference = new TypeReference<>() {};
        SenaiteResponseWrapper<AnalysisRequestItem> responseWrapper = objectMapper.readValue(response, typeReference);
        return AnalysisRequestMapper.map(responseWrapper);
    }

    public boolean doesAnalysisRequestExists(AnalysisRequestDTO analysisRequestDTO) {
        return analysisRequestDTO != null
                && analysisRequestDTO.getContact() != null
                && !analysisRequestDTO.getContact().isEmpty();
    }
}
