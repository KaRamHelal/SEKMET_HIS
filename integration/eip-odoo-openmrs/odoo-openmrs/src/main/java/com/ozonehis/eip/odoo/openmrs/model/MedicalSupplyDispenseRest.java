/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.model;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import lombok.Data;

@Data
@JsonIgnoreProperties(ignoreUnknown = true)
public class MedicalSupplyDispenseRest {

    private String uuid;

    private Long revision;

    private RestReference patient;

    private RestReference encounter;

    private RestReference medicalSupplyOrder;

    private RestReference concept;

    private Double quantity;

    private RestReference quantityUnits;

    private String status;

    private RestReference location;

    @Data
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class RestReference {

        private String uuid;
    }
}
