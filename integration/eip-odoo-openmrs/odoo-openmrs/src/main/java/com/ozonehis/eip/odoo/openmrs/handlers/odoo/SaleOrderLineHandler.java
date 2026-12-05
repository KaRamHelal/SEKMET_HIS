/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.handlers.odoo;

import static java.util.Arrays.asList;

import com.ozonehis.eip.odoo.openmrs.Constants;
import com.ozonehis.eip.odoo.openmrs.client.OdooClient;
import com.ozonehis.eip.odoo.openmrs.client.OdooUtils;
import com.ozonehis.eip.odoo.openmrs.mapper.odoo.SaleOrderLineMapper;
import com.ozonehis.eip.odoo.openmrs.model.Product;
import com.ozonehis.eip.odoo.openmrs.model.SaleOrder;
import com.ozonehis.eip.odoo.openmrs.model.SaleOrderLine;
import com.ozonehis.eip.odoo.openmrs.model.Uom;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.apache.camel.ProducerTemplate;
import org.hl7.fhir.r4.model.MedicationRequest;
import org.hl7.fhir.r4.model.Procedure;
import org.hl7.fhir.r4.model.Resource;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.hl7.fhir.r4.model.SupplyRequest;
import org.openmrs.eip.EIPException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class SaleOrderLineHandler {

    @Autowired
    private OdooClient odooClient;

    @Autowired
    private ProductHandler productHandler;

    @Autowired
    private UomHandler uomHandler;

    @Autowired
    private SaleOrderLineMapper<Resource> saleOrderLineMapper;

    @Autowired
    private OdooUtils odooUtils;

    public SaleOrderLine buildSaleOrderLineIfProductExists(Resource resource, SaleOrder saleOrder) {
        if (!resource.hasIdElement()
                || resource.getIdElement().getIdPart() == null
                || resource.getIdElement().getIdPart().isBlank()) {
            throw new EIPException("Clinical charge resource must have a canonical FHIR id");
        }
        Product product = productHandler.getProduct(resource);
        log.debug("SaleOrderLineHandler: Fetched Product {}", product);
        if (product == null) { // TODO: Check should we allow product not found
            log.debug("SaleOrderLineHandler: No product found");
            return null;
        }

        // Source resource identity, not product identity, is the idempotency key.
        // Two clinical orders for the same product are two valid charge lines.
        SaleOrderLine fetchedSaleOrderLine = getSaleOrderLineIfExists(
                saleOrder.getOrderId(),
                resource.getClass().getSimpleName(),
                resource.getIdElement().getIdPart());

        SaleOrderLine saleOrderLine = saleOrderLineMapper.toOdoo(resource);
        saleOrderLine.setSaleOrderLineProductId(product.getProductResId());
        saleOrderLine.setSaleOrderLineOrderId(saleOrder.getOrderId());
        if (fetchedSaleOrderLine != null) {
            saleOrderLine.setSaleOrderLineId(fetchedSaleOrderLine.getSaleOrderLineId());
        }
        if (resource instanceof MedicationRequest || resource instanceof SupplyRequest) {
            String uomExternalId = (String) saleOrderLine.getSaleOrderLineProductUom();
            Uom uom = uomHandler.getUom(uomExternalId);
            log.debug("SaleOrderLineHandler: Fetched Uom {}", uom);
            // Store Uom res_id in productUom to display unit in Odoo
            saleOrderLine.setSaleOrderLineProductUom(uom.getUomResId());
        } else if (resource instanceof ServiceRequest || resource instanceof Procedure) {
            // Hardcoded to 1 so that `Units` is shown for clinical services.
            saleOrderLine.setSaleOrderLineProductUom(1);
        }

        return saleOrderLine;
    }

    public SaleOrderLine getSaleOrderLineIfExists(int saleOrderId, Resource resource) {
        if (!resource.hasIdElement()
                || resource.getIdElement().getIdPart() == null
                || resource.getIdElement().getIdPart().isBlank()) {
            throw new EIPException("Clinical charge resource must have a canonical FHIR id");
        }
        return getSaleOrderLineIfExists(
                saleOrderId,
                resource.getClass().getSimpleName(),
                resource.getIdElement().getIdPart());
    }

    public SaleOrderLine getSaleOrderLineIfExists(int saleOrderId, String resourceType, String resourceUuid) {
        Object[] records = odooClient.searchAndRead(
                Constants.SALE_ORDER_LINE_MODEL,
                asList(
                        asList("order_id", "=", saleOrderId),
                        asList("srx_source_resource_type", "=", resourceType),
                        asList("srx_source_resource_uuid", "=", resourceUuid)),
                null);
        if (records == null) {
            throw new EIPException(String.format(
                    "Got null response for %s/%s in sale order %s", resourceType, resourceUuid, saleOrderId));
        }
        if (records.length == 0) {
            return null;
        }
        if (records.length > 1) {
            throw new EIPException(String.format(
                    "Multiple sale order lines found for %s/%s in sale order %s",
                    resourceType, resourceUuid, saleOrderId));
        }
        return odooUtils.convertToObject((Map<String, Object>) records[0], SaleOrderLine.class);
    }

    public SaleOrderLine getSaleOrderLineIfExists(String resourceType, String resourceUuid) {
        Object[] records = odooClient.searchAndRead(
                Constants.SALE_ORDER_LINE_MODEL,
                asList(
                        asList("srx_source_resource_type", "=", resourceType),
                        asList("srx_source_resource_uuid", "=", resourceUuid)),
                null);
        if (records == null) {
            throw new EIPException(String.format("Got null response for %s/%s", resourceType, resourceUuid));
        }
        if (records.length == 0) {
            return null;
        }
        if (records.length > 1) {
            throw new EIPException(
                    String.format("Multiple sale order lines found for %s/%s", resourceType, resourceUuid));
        }
        return odooUtils.convertToObject((Map<String, Object>) records[0], SaleOrderLine.class);
    }

    public void sendSaleOrderLine(ProducerTemplate producerTemplate, String endpointUri, SaleOrderLine saleOrderLine) {
        Map<String, Object> saleOrderLineHeaders = new HashMap<>();
        if (endpointUri.contains("update") || endpointUri.contains("delete")) {
            saleOrderLineHeaders.put(
                    com.ozonehis.eip.odoo.openmrs.Constants.HEADER_ODOO_ID_ATTRIBUTE_VALUE,
                    List.of(saleOrderLine.getSaleOrderLineId()));
        }
        producerTemplate.sendBodyAndHeaders(endpointUri, saleOrderLine, saleOrderLineHeaders);
    }
}
