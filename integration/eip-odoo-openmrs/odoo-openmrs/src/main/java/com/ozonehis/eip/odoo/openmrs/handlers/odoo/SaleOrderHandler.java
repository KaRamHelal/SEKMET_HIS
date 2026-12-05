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
import com.ozonehis.eip.odoo.openmrs.mapper.odoo.SaleOrderMapper;
import com.ozonehis.eip.odoo.openmrs.model.Partner;
import com.ozonehis.eip.odoo.openmrs.model.Product;
import com.ozonehis.eip.odoo.openmrs.model.SaleOrder;
import com.ozonehis.eip.odoo.openmrs.model.SaleOrderLine;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.apache.camel.ProducerTemplate;
import org.hl7.fhir.r4.model.Encounter;
import org.hl7.fhir.r4.model.MedicationRequest;
import org.hl7.fhir.r4.model.Resource;
import org.hl7.fhir.r4.model.ServiceRequest;
import org.openmrs.eip.EIPException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Slf4j
@Setter
@Component
public class SaleOrderHandler {

    @Autowired
    private OdooClient odooClient;

    @Autowired
    private SaleOrderLineHandler saleOrderLineHandler;

    @Autowired
    private SaleOrderMapper saleOrderMapper;

    @Autowired
    private ProductHandler productHandler;

    @Autowired
    private OdooUtils odooUtils;

    public List<String> orderDefaultAttributes;

    public SaleOrder getDraftSaleOrderIfExistsByVisitId(String visitId, Integer companyId) {
        return getSaleOrderIfExistsByVisitId(visitId, companyId, "draft");
    }

    private SaleOrder getSaleOrderIfExistsByVisitId(String visitId, Integer companyId, String state) {
        orderDefaultAttributes = asList(
                "id",
                "srx_openmrs_patient_uuid",
                "srx_openmrs_visit_uuid",
                "srx_openmrs_encounter_uuid",
                "srx_charge_state",
                "partner_id",
                "state",
                "order_line",
                "company_id");
        List<Object> criteria = new ArrayList<>();
        criteria.add(asList("srx_openmrs_visit_uuid", "=", visitId));
        if (state != null) {
            criteria.add(asList("state", "=", state));
        }
        if (companyId != null) {
            criteria.add(asList("company_id", "=", companyId));
        }
        Object[] records = odooClient.searchAndRead(Constants.SALE_ORDER_MODEL, criteria, orderDefaultAttributes);
        if (records == null) {
            throw new EIPException(
                    String.format("Got null response while fetching Sale order for OpenMRS visit %s", visitId));
        } else if (records.length == 1) {
            SaleOrder saleOrder = odooUtils.convertToObject((Map<String, Object>) records[0], SaleOrder.class);
            log.debug("Sale order exists for OpenMRS visit {} sale order {}", visitId, saleOrder);
            return saleOrder;
        } else if (records.length == 0) {
            log.warn("No Sale order found for OpenMRS visit {}", visitId);
            return null;
        } else {
            log.warn("Multiple Sale orders exist for OpenMRS visit {}", visitId);
            throw new EIPException(String.format("Multiple Sale orders found for OpenMRS visit %s", visitId));
        }
    }

    public void sendSaleOrder(ProducerTemplate producerTemplate, String endpointUri, SaleOrder saleOrder) {
        Map<String, Object> saleOrderHeaders = new HashMap<>();
        if (endpointUri.contains("update")) {
            saleOrderHeaders.put(Constants.HEADER_ODOO_ID_ATTRIBUTE_VALUE, List.of(saleOrder.getOrderId()));
            // Apache XML-RPC returns many2one fields as Object[] while JSON test
            // fixtures commonly represent them as List. Odoo write requires a
            // bare id and false means "no relation", not an id.
            saleOrder.setCompanyId(toMany2oneId(saleOrder.getCompanyId()));
            saleOrder.setOrderPartnerId(toMany2oneId(saleOrder.getOrderPartnerId()));
        }
        producerTemplate.sendBodyAndHeaders(endpointUri, saleOrder, saleOrderHeaders);
    }

    public void updateSaleOrderIfExistsWithSaleOrderLine(
            Resource resource,
            SaleOrder saleOrder,
            String encounterVisitUuid,
            int partnerId,
            String patientID,
            Integer companyId,
            ProducerTemplate producerTemplate) {
        // If sale order exists create sale order line and link it to sale order
        SaleOrderLine saleOrderLine = saleOrderLineHandler.buildSaleOrderLineIfProductExists(resource, saleOrder);
        if (saleOrderLine == null) {
            requireReplacementLine(resource);
            log.info(
                    "{}: Skipping create sale order line for encounter Visit {}",
                    resource.getClass().getName(),
                    encounterVisitUuid);
            return;
        }
        saleOrderLine.setSaleOrderLineCompanyId(companyId);

        sendSaleOrderLineUpsert(producerTemplate, saleOrderLine);
        log.debug(
                "{}: Created sale order line {} and linked to sale order {}",
                resource.getClass().getName(),
                saleOrderLine,
                saleOrder);
    }

    public void updateExistingSaleOrderLine(
            Resource resource,
            SaleOrder saleOrder,
            String encounterVisitUuid,
            String patientID,
            Integer companyId,
            ProducerTemplate producerTemplate) {
        SaleOrderLine saleOrderLine = saleOrderLineHandler.buildSaleOrderLineIfProductExists(resource, saleOrder);
        if (saleOrderLine == null || saleOrderLine.getSaleOrderLineId() == null) {
            log.info(
                    "{}: Skipping completed update because no existing sale order line exists for visit {}",
                    resource.getClass().getName(),
                    encounterVisitUuid);
            return;
        }
        saleOrderLine.setSaleOrderLineCompanyId(companyId);
        saleOrderLineHandler.sendSaleOrderLine(
                producerTemplate, "direct:odoo-update-sale-order-line-route", saleOrderLine);
    }

    public void createSaleOrderWithSaleOrderLine(
            Resource resource,
            Encounter encounter,
            Partner partner,
            String encounterVisitUuid,
            String patientID,
            Integer companyId,
            ProducerTemplate producerTemplate) {
        // A visit has one durable hospital order. Cancellation means that its
        // last provisional line was removed; a later clinical order for the
        // same visit must reopen that order instead of violating Odoo's unique
        // visit boundary by creating a replacement.
        SaleOrder existingSaleOrder = getSaleOrderIfExistsByVisitId(encounterVisitUuid, companyId, null);
        if (existingSaleOrder != null) {
            if ("cancel".equals(existingSaleOrder.getOrderState())
                    || "sent".equals(existingSaleOrder.getOrderState())) {
                odooClient.executeAction(
                        Constants.SALE_ORDER_MODEL,
                        Constants.SALE_ORDER_ACTION_DRAFT_METHOD,
                        List.of(existingSaleOrder.getOrderId()));
                existingSaleOrder.setOrderState("draft");
            } else if (!"draft".equals(existingSaleOrder.getOrderState())) {
                throw new EIPException(String.format(
                        "Cannot add a clinical charge to sale order %s for visit %s in state %s",
                        existingSaleOrder.getOrderId(), encounterVisitUuid, existingSaleOrder.getOrderState()));
            }
            updateSaleOrderIfExistsWithSaleOrderLine(
                    resource,
                    existingSaleOrder,
                    encounterVisitUuid,
                    partner.getPartnerId(),
                    patientID,
                    companyId,
                    producerTemplate);
            return;
        }

        // If the sale order does not exist, create it, then create sale order line and link it to sale order
        SaleOrder newSaleOrder = saleOrderMapper.toOdoo(encounter);
        newSaleOrder.setOrderPartnerId(partner.getPartnerId());
        newSaleOrder.setOpenmrsPatientUuid(patientID);
        newSaleOrder.setOpenmrsVisitUuid(encounterVisitUuid);
        newSaleOrder.setOpenmrsEncounterUuid(encounter.getIdPart());
        newSaleOrder.setChargeState("open");
        newSaleOrder.setOrderState("draft");
        newSaleOrder.setCompanyId(companyId);
        sendSaleOrder(producerTemplate, "direct:odoo-create-sale-order-route", newSaleOrder);
        log.debug(
                "{}: Created sale order with partner_id {}", resource.getClass().getName(), partner.getPartnerId());

        SaleOrder fetchedSaleOrder = getDraftSaleOrderIfExistsByVisitId(encounterVisitUuid, companyId);
        if (fetchedSaleOrder != null) {
            SaleOrderLine saleOrderLine =
                    saleOrderLineHandler.buildSaleOrderLineIfProductExists(resource, fetchedSaleOrder);
            if (saleOrderLine == null) {
                requireReplacementLine(resource);
                log.info(
                        "{}: Skipping create sale order line and sale order for partner_id {}",
                        resource.getClass().getName(),
                        partner.getPartnerId());
                return;
            }
            saleOrderLine.setSaleOrderLineCompanyId(companyId);

            sendSaleOrderLineUpsert(producerTemplate, saleOrderLine);
            log.debug(
                    "{}: Created sale order {} and sale order line {} and linked to sale order",
                    resource.getClass().getName(),
                    fetchedSaleOrder.getOrderId(),
                    saleOrderLine);
        } else {
            requireReplacementLine(resource);
        }
    }

    public void deleteSaleOrderLine(
            Resource resource, String encounterVisitUuid, Integer companyId, ProducerTemplate producerTemplate) {
        SaleOrder saleOrder = getDraftSaleOrderIfExistsByVisitId(encounterVisitUuid, companyId);
        if (saleOrder != null) {
            Product product = productHandler.getProduct(resource);
            if (product != null) {
                SaleOrderLine saleOrderLine =
                        saleOrderLineHandler.getSaleOrderLineIfExists(saleOrder.getOrderId(), resource);
                if (saleOrderLine != null) {
                    saleOrderLineHandler.sendSaleOrderLine(
                            producerTemplate, "direct:odoo-delete-sale-order-line-route", saleOrderLine);
                }
            }
        }
    }

    public void deleteSaleOrderLineBySourceIdentity(
            String sourceResourceType, String sourceResourceUuid, ProducerTemplate producerTemplate) {
        SaleOrderLine saleOrderLine =
                saleOrderLineHandler.getSaleOrderLineIfExists(sourceResourceType, sourceResourceUuid);
        if (saleOrderLine == null) {
            return;
        }
        if ("provisional".equals(saleOrderLine.getChargeState())) {
            saleOrderLineHandler.sendSaleOrderLine(
                    producerTemplate, "direct:odoo-delete-sale-order-line-route", saleOrderLine);
            return;
        }
        if ("billable".equals(saleOrderLine.getChargeState())
                || "billed".equals(saleOrderLine.getChargeState())) {
            log.info(
                    "Preserving {} charge for {}/{} during request cancellation",
                    saleOrderLine.getChargeState(),
                    sourceResourceType,
                    sourceResourceUuid);
            return;
        }
        throw new EIPException(String.format(
                "Cannot cancel %s/%s with unknown Odoo charge state %s",
                sourceResourceType, sourceResourceUuid, saleOrderLine.getChargeState()));
    }

    // Check if sale order has no sale order line, then cancel the sale order
    public void cancelSaleOrderWhenNoSaleOrderLine(
            String encounterVisitUuid, Integer companyId, ProducerTemplate producerTemplate) {
        SaleOrder saleOrder = getDraftSaleOrderIfExistsByVisitId(encounterVisitUuid, companyId);
        if (saleOrder != null
                && (saleOrder.getOrderLine() == null || saleOrder.getOrderLine().isEmpty())) {
            log.debug("SaleOrderHandler: Count of sale order line {}", saleOrder.getOrderLine());
            SaleOrder update = new SaleOrder();
            update.setOrderId(saleOrder.getOrderId());
            update.setOrderState("cancel");
            sendSaleOrder(producerTemplate, "direct:odoo-update-sale-order-route", update);
        }
    }

    private Object toMany2oneId(Object value) {
        if (value instanceof List<?> pair && !pair.isEmpty()) {
            return pair.get(0);
        }
        if (value instanceof Object[] pair && pair.length > 0) {
            return pair[0];
        }
        if (Boolean.FALSE.equals(value)) {
            return null;
        }
        return value;
    }

    private void sendSaleOrderLineUpsert(ProducerTemplate producerTemplate, SaleOrderLine line) {
        String route = line.getSaleOrderLineId() == null
                ? "direct:odoo-create-sale-order-line-route"
                : "direct:odoo-update-sale-order-line-route";
        saleOrderLineHandler.sendSaleOrderLine(producerTemplate, route, line);
    }

    private void requireReplacementLine(Resource resource) {
        boolean replacesExisting = (resource instanceof ServiceRequest serviceRequest
                        && serviceRequest.hasReplaces()
                        && serviceRequest.getReplacesFirstRep().hasReference())
                || (resource instanceof MedicationRequest medicationRequest
                        && medicationRequest.hasPriorPrescription()
                        && medicationRequest.getPriorPrescription().hasReference());
        if (replacesExisting) {
            throw new EIPException(String.format(
                    "No Odoo product mapping exists for replacement %s/%s",
                    resource.getClass().getSimpleName(), resource.getIdElement().getIdPart()));
        }
    }
}
