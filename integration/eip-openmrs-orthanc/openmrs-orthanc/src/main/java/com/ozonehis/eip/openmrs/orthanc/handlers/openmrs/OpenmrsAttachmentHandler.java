/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.openmrs.orthanc.handlers.openmrs;

import com.ozonehis.eip.openmrs.orthanc.config.OpenmrsConfig;
import java.io.IOException;
import java.util.Objects;
import lombok.extern.slf4j.Slf4j;
import okhttp3.MediaType;
import okhttp3.MultipartBody;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Slf4j
@Component
public class OpenmrsAttachmentHandler {

    private static final String ATTACHMENT_FHIR_ENDPOINT = "%s/ws/rest/v1/attachment";

    private static final String ORTHANC_VIEWER_BASE_URL = "%s/stone-webviewer/index.html?study=%s";

    @Value("${orthanc.publicUrl}")
    private String orthancPublicUrl;

    @Autowired
    private OpenmrsConfig openmrsConfig;

    private final OkHttpClient httpClient = new OkHttpClient();

    // TODO: Use Apache Camel Route instead of okhttp3 (Error: payload content too big)
    public void saveAttachment(byte[] binaryData, String patientID, String orderID, String studyID) throws IOException {
        MultipartBody requestBody = new MultipartBody.Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart("fileCaption", viewerCaption(studyID))
                .addFormDataPart("patient", patientID)
                .addFormDataPart("order", orderID)
                .addFormDataPart(
                        "file", "radiology-image.png", RequestBody.create(binaryData, MediaType.parse("image/png")))
                .build();

        Request request = new Request.Builder()
                .url(String.format(ATTACHMENT_FHIR_ENDPOINT, openmrsConfig.getOpenmrsBaseUrl()))
                .header("Accept", "application/json")
                .header("Authorization", openmrsConfig.authHeader())
                .post(requestBody)
                .build();

        try (Response response = httpClient.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                throw new IOException("OpenMRS attachment upload failed with HTTP " + response.code());
            }
            Objects.requireNonNull(response.body()).close();
        }
        log.info("OpenMRS imaging attachment upload accepted orderUuid={} reason=single_attempt", orderID);
    }

    public String viewerCaption(String studyID) {
        String base = orthancPublicUrl.endsWith("/")
                ? orthancPublicUrl.substring(0, orthancPublicUrl.length() - 1)
                : orthancPublicUrl;
        return String.format(ORTHANC_VIEWER_BASE_URL, base, studyID);
    }
}
