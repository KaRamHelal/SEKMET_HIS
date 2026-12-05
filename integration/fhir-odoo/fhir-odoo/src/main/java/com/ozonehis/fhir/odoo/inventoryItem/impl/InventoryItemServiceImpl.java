/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.inventoryItem.impl;

import com.ozonehis.fhir.odoo.api.OdooReadFacadeException;
import com.ozonehis.fhir.odoo.api.ProductService;
import com.ozonehis.fhir.odoo.inventoryItem.InventoryItemService;
import com.ozonehis.fhir.odoo.mappers.InventoryItemMapper;
import com.ozonehis.fhir.odoo.model.OrderHint;
import com.ozonehis.fhir.odoo.util.OrderHintSupport;
import org.hl7.fhir.r4.model.Bundle;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

@Service
public class InventoryItemServiceImpl implements InventoryItemService {

    private final ProductService productService;

    private final InventoryItemMapper inventoryItemMapper;

    @Autowired
    public InventoryItemServiceImpl(ProductService productService, InventoryItemMapper inventoryItemMapper) {
        this.productService = productService;
        this.inventoryItemMapper = inventoryItemMapper;
    }

    @Override
    public Bundle searchForInventoryItems(String orderableUuid, String locationUuid) {
        try {
            OrderHint hint = productService.getAvailableToDispense(orderableUuid, locationUuid);
            if (!hint.isApplicable()) {
                return OrderHintSupport.nonStockable();
            }
            hint.setContextDigest(OrderHintSupport.contextDigest(
                    "availability",
                    hint.getOrderableUuid(),
                    hint.getLocationUuid(),
                    hint.getProductUomCode(),
                    hint.getValue().toPlainString(),
                    Long.toString(hint.getComputedAt().getTime())));
            return OrderHintSupport.single(inventoryItemMapper.toFhir(hint));
        } catch (OdooReadFacadeException error) {
            throw error;
        } catch (RuntimeException error) {
            throw new OdooReadFacadeException("SRX_AVAILABILITY_READ_FAILED", error);
        }
    }
}
