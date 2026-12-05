/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.handlers.openmrs;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ozonehis.eip.openmrs.orthanc.config.OpenmrsConfig;
import com.ozonehis.eip.openmrs.orthanc.models.obs.Attachment;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.Set;
import okhttp3.HttpUrl;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import org.openmrs.eip.EIPException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
public class OpenmrsObsHandler {

    private final ObjectMapper objectMapper = new ObjectMapper();

    private final OkHttpClient httpClient = new OkHttpClient();

    @Autowired
    private OpenmrsConfig openmrsConfig;

    public List<Attachment> getAttachments(String patientID) {
        HttpUrl next = HttpUrl.get(openmrsConfig.getOpenmrsBaseUrl()).newBuilder()
                .addPathSegments("ws/rest/v1/attachment")
                .addQueryParameter("patient", patientID)
                .addQueryParameter("v", "full")
                .addQueryParameter("limit", "100")
                .build();
        List<Attachment> attachments = new ArrayList<>();
        Set<String> visited = new HashSet<>();
        while (next != null && visited.add(next.toString())) {
            JsonNode page = readPage(next);
            if (page == null) {
                break;
            }
            JsonNode results = page.path("results");
            if (!results.isArray()) {
                throw new EIPException("OpenMRS attachment search response is invalid");
            }
            for (JsonNode result : results) {
                attachments.add(objectMapper.convertValue(result, Attachment.class));
            }
            next = nextLink(page);
        }
        return attachments;
    }

    private JsonNode readPage(HttpUrl url) {
        Request request = new Request.Builder()
                .url(url)
                .header("Accept", "application/json")
                .header("Authorization", openmrsConfig.authHeader())
                .build();
        try (Response response = httpClient.newCall(request).execute()) {
            if (response.code() == 404) {
                return null;
            }
            if (!response.isSuccessful()) {
                throw new EIPException("OpenMRS attachment search failed with HTTP " + response.code());
            }
            return objectMapper.readTree(Objects.requireNonNull(response.body()).string());
        } catch (IOException e) {
            throw new EIPException("OpenMRS attachment search failed: " + e.getMessage());
        }
    }

    private HttpUrl nextLink(JsonNode page) {
        JsonNode links = page.path("links");
        if (!links.isArray()) {
            return null;
        }
        for (JsonNode link : links) {
            if ("next".equals(link.path("rel").asText())) {
                String uri = link.path("uri").asText();
                if (uri.isBlank()) {
                    throw new EIPException("OpenMRS attachment next link is invalid");
                }
                HttpUrl next = HttpUrl.get(uri);
                HttpUrl base = HttpUrl.get(openmrsConfig.getOpenmrsBaseUrl());
                if (!next.scheme().equals(base.scheme())
                        || !next.host().equals(base.host())
                        || next.port() != base.port()) {
                    throw new EIPException("OpenMRS attachment next link changed authority");
                }
                return next;
            }
        }
        return null;
    }
}
