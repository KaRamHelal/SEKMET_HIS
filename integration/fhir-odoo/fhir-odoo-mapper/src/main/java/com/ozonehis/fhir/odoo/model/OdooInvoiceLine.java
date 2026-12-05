/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.model;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.io.Serial;
import java.math.BigDecimal;
import lombok.Data;
import lombok.EqualsAndHashCode;

/** The immutable commercial values projected from one account.move.line. */
@Data
@EqualsAndHashCode(callSuper = true)
public class OdooInvoiceLine extends BaseOdooModel {

    @Serial
    private static final long serialVersionUID = 1L;

    @JsonProperty("sequence")
    private Integer sequence;

    @JsonProperty("display_type")
    private String displayType;

    @JsonProperty("product_id")
    private Integer productId;

    private String productDisplay;

    @JsonProperty("product_uom_id")
    private Integer productUomId;

    @JsonProperty("quantity")
    private BigDecimal quantity;

    @JsonProperty("price_unit")
    private BigDecimal priceUnit;

    @JsonProperty("discount")
    private BigDecimal discount;

    @JsonProperty("price_subtotal")
    private BigDecimal priceSubtotal;

    @JsonProperty("price_total")
    private BigDecimal priceTotal;

    @JsonProperty("srx_source_resource_type")
    private String sourceResourceType;

    @JsonProperty("srx_source_resource_uuid")
    private String sourceResourceUuid;

    private String productUom;
}
