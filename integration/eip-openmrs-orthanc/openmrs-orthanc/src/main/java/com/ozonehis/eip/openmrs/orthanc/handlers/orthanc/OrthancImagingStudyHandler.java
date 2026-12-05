/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.handlers.orthanc;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.ozonehis.eip.openmrs.orthanc.Constants;
import com.ozonehis.eip.openmrs.orthanc.config.OrthancConfig;
import com.ozonehis.eip.openmrs.orthanc.models.imagingStudy.Study;
import com.ozonehis.eip.openmrs.orthanc.models.series.Series;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import lombok.extern.slf4j.Slf4j;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import org.apache.camel.ProducerTemplate;
import org.openmrs.eip.EIPException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Slf4j
@Component
public class OrthancImagingStudyHandler {

    private static final MediaType JSON = MediaType.parse(Constants.APPLICATION_JSON);

    private final ObjectMapper objectMapper = new ObjectMapper();

    private final OkHttpClient httpClient = new OkHttpClient();

    @Autowired
    private OrthancConfig orthancConfig;

    public byte[] fetchStudyBinaryData(String studyUrl) throws IOException {
        Request request = new Request.Builder()
                .header(Constants.AUTHORIZATION, orthancConfig.authHeader())
                .url(studyUrl)
                .build();

        try (Response response = httpClient.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                throw new IOException("Orthanc preview request failed with HTTP " + response.code());
            }
            return Objects.requireNonNull(response.body()).bytes();
        }
    }

    public Series getSeriesByID(ProducerTemplate producerTemplate, String seriesID) throws JsonProcessingException {
        Map<String, Object> headers = new HashMap<>();
        headers.put(Constants.HEADER_SERIES_ID, seriesID);
        String response =
                producerTemplate.requestBodyAndHeaders("direct:orthanc-get-series-route", null, headers, String.class);
        return objectMapper.readValue(response, Series.class);
    }

    public String getDatabaseServerIdentifier() {
        JsonNode system = readJson("/system", false);
        String identifier = system.path("DatabaseServerIdentifier").asText();
        if (identifier.isBlank()) {
            throw new EIPException("Orthanc system response has no database server identifier");
        }
        return identifier;
    }

    public long getLastChangeSequence() {
        JsonNode last = readJson("/changes?last", false);
        if (!last.has("Last") || !last.path("Last").canConvertToLong()) {
            throw new EIPException("Orthanc last-change response is invalid");
        }
        return last.path("Last").asLong();
    }

    public Study getStudy(String studyId) {
        JsonNode study = readJson("/studies/" + requirePathPart(studyId, "study id"), true);
        return study == null ? null : objectMapper.convertValue(study, Study.class);
    }

    public List<String> getStudyIds() {
        return studyIds(readJson("/studies?expand=false", false));
    }

    List<String> studyIds(JsonNode studies) {
        if (!studies.isArray()) {
            throw new EIPException("Orthanc study list response is invalid");
        }
        List<String> ids = new ArrayList<>();
        for (JsonNode study : studies) {
            if (!study.isTextual() || study.asText().isBlank()) {
                throw new EIPException("Orthanc study list contains an invalid identifier");
            }
            ids.add(study.asText());
        }
        return ids;
    }

    public String getParentStudyId(String instanceId) {
        JsonNode instance = readJson("/instances/" + requirePathPart(instanceId, "instance id"), true);
        if (instance == null) {
            return null;
        }
        String studyId = instance.path("ParentStudy").asText();
        return studyId.isBlank() ? null : studyId;
    }

    public String getPreviewInstanceId(Study study) {
        if (study == null || study.getSeries() == null || study.getSeries().isEmpty()) {
            throw new EIPException("Stable Orthanc study has no series for preview");
        }
        JsonNode series = readJson("/series/" + requirePathPart(study.getSeries().get(0), "series id"), false);
        JsonNode instances = series.path("Instances");
        if (!instances.isArray() || instances.isEmpty()) {
            throw new EIPException("Stable Orthanc study has no instance for preview");
        }
        return instances.get(0).asText();
    }

    public JsonNode getWorklistTags(String orderUuid) {
        JsonNode worklist = readJson("/worklists/" + requirePathPart(orderUuid, "worklist id") + "?format=Simplify", true);
        return worklist == null ? null : worklist.path("Tags");
    }

    public List<String> getWorklistIds() {
        JsonNode worklists = readJson("/worklists?format=Short", false);
        if (!worklists.isArray()) {
            throw new EIPException("Orthanc worklist list response is invalid");
        }
        List<String> ids = new ArrayList<>();
        for (JsonNode worklist : worklists) {
            String id = worklist.path("ID").asText();
            if (!id.isBlank()) {
                ids.add(id);
            }
        }
        return ids;
    }

    public ObjectNode createOrUpdateWorklist(String orderUuid, ObjectNode requestedTags) {
        JsonNode existing = getWorklistTags(orderUuid);
        ObjectNode tags = requestedTags.deepCopy();
        if (existing != null && !existing.path("StudyInstanceUID").asText().isBlank()) {
            tags.put("StudyInstanceUID", existing.path("StudyInstanceUID").asText());
        }
        executeWithoutResponse(
                Constants.PUT,
                "/worklists/" + requirePathPart(orderUuid, "worklist id"),
                buildWorklistRequest(tags),
                false);
        JsonNode readback = getWorklistTags(orderUuid);
        if (readback == null
                || !readback.isObject()
                || readback.path("StudyInstanceUID").asText().isBlank()
                || !containsMaterialTags(readback, tags)) {
            throw new EIPException("Orthanc worklist readback mismatch for order " + orderUuid);
        }
        return (ObjectNode) readback;
    }

    public void deleteWorklistIfPresent(String orderUuid) {
        if (getWorklistTags(orderUuid) == null) {
            return;
        }
        deleteWorklistAndVerifyAbsent(orderUuid);
    }

    public void deleteWorklistAndVerifyAbsent(String orderUuid) {
        executeWithoutResponse(
                Constants.DELETE, "/worklists/" + requirePathPart(orderUuid, "worklist id"), null, true);
        if (getWorklistTags(orderUuid) != null) {
            throw new EIPException("Orthanc worklist remains after deletion for order " + orderUuid);
        }
    }

    ObjectNode buildWorklistRequest(ObjectNode tags) {
        ObjectNode request = objectMapper.createObjectNode();
        request.put("Force", false);
        request.set("Tags", tags);
        return request;
    }

    private boolean containsMaterialTags(JsonNode actual, JsonNode expected) {
        if (expected.isObject()) {
            Iterator<Map.Entry<String, JsonNode>> fields = expected.fields();
            while (fields.hasNext()) {
                Map.Entry<String, JsonNode> field = fields.next();
                if (!actual.has(field.getKey())
                        || !containsMaterialTags(actual.get(field.getKey()), field.getValue())) {
                    return false;
                }
            }
            return true;
        }
        if (expected.isArray()) {
            if (!actual.isArray() || actual.size() != expected.size()) {
                return false;
            }
            for (int index = 0; index < expected.size(); index++) {
                if (!containsMaterialTags(actual.get(index), expected.get(index))) {
                    return false;
                }
            }
            return true;
        }
        return expected.equals(actual);
    }

    private JsonNode readJson(String path, boolean allowNotFound) {
        try (Response response = execute(Constants.GET, path, null, allowNotFound)) {
            if (response.code() == 404 && allowNotFound) {
                return null;
            }
            return objectMapper.readTree(Objects.requireNonNull(response.body()).string());
        } catch (IOException e) {
            throw new EIPException("Orthanc JSON request failed: " + e.getMessage());
        }
    }

    private void executeWithoutResponse(String method, String path, JsonNode body, boolean allowNotFound) {
        try (Response ignored = execute(method, path, body, allowNotFound)) {
            // The status is validated by execute(); these mutations have no response payload owner.
        }
    }

    private Response execute(String method, String path, JsonNode body, boolean allowNotFound) {
        Request.Builder builder = new Request.Builder()
                .header(Constants.AUTHORIZATION, orthancConfig.authHeader())
                .header(Constants.CONTENT_TYPE, Constants.APPLICATION_JSON)
                .url(baseUrl() + path);
        if (Constants.PUT.equals(method)) {
            builder.put(RequestBody.create(body.toString(), JSON));
        } else if (Constants.DELETE.equals(method)) {
            builder.delete();
        } else {
            builder.get();
        }
        try {
            Response response = httpClient.newCall(builder.build()).execute();
            if (!response.isSuccessful() && !(allowNotFound && response.code() == 404)) {
                int code = response.code();
                response.close();
                throw new EIPException("Orthanc request failed with HTTP " + code);
            }
            return response;
        } catch (IOException e) {
            throw new EIPException("Orthanc request failed: " + e.getMessage());
        }
    }

    private String baseUrl() {
        String value = orthancConfig.getOrthancBaseUrl();
        return value.endsWith("/") ? value.substring(0, value.length() - 1) : value;
    }

    private String requirePathPart(String value, String label) {
        if (value == null || value.isBlank() || value.contains("/") || value.contains("?")) {
            throw new EIPException("Invalid Orthanc " + label);
        }
        return value;
    }
}
