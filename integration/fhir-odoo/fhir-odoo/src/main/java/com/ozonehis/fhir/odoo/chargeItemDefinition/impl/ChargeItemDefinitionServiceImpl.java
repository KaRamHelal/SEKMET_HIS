/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.chargeItemDefinition.impl;

import com.ozonehis.fhir.odoo.api.OdooReadFacadeException;
import com.ozonehis.fhir.odoo.api.ProductService;
import com.ozonehis.fhir.odoo.chargeItemDefinition.ChargeItemDefinitionService;
import com.ozonehis.fhir.odoo.mappers.ChargeItemDefinitionMapper;
import com.ozonehis.fhir.odoo.model.OrderHint;
import com.ozonehis.fhir.odoo.util.OrderHintSupport;
import org.hl7.fhir.r4.model.Bundle;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

@Service
public class ChargeItemDefinitionServiceImpl implements ChargeItemDefinitionService {

    private final ProductService productService;

    private final ChargeItemDefinitionMapper chargeItemDefinitionMapper;

    @Autowired
    public ChargeItemDefinitionServiceImpl(
            ProductService productService, ChargeItemDefinitionMapper chargeItemDefinitionMapper) {
        this.productService = productService;
        this.chargeItemDefinitionMapper = chargeItemDefinitionMapper;
    }

    @Override
    public Bundle searchForChargeItemDefinitions(String orderableUuid, String patientUuid, String locationUuid) {
        try {
            OrderHint hint = productService.getPatientOrderPrice(orderableUuid, patientUuid, locationUuid);
            hint.setContextDigest(OrderHintSupport.contextDigest(
                    "price",
                    hint.getOrderableUuid(),
                    hint.getPatientUuid(),
                    hint.getLocationUuid(),
                    hint.getProductUomCode(),
                    hint.getCurrency(),
                    hint.getValue().toPlainString(),
                    hint.getQuantityBasis().toPlainString(),
                    hint.getTaxTreatment(),
                    hint.getPricelistRuleId() == null ? "" : hint.getPricelistRuleId().toString(),
                    Long.toString(hint.getComputedAt().getTime())));
            return OrderHintSupport.single(chargeItemDefinitionMapper.toFhir(hint));
        } catch (OdooReadFacadeException error) {
            throw error;
        } catch (RuntimeException error) {
            throw new OdooReadFacadeException("SRX_PRICE_READ_FAILED", error);
        }
    }
}
