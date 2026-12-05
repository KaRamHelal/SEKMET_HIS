/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.mappers;

import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.model.OrderHint;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.ChargeItemDefinition;
import org.hl7.fhir.r4.model.Enumerations;
import org.hl7.fhir.r4.model.Extension;
import org.hl7.fhir.r4.model.IntegerType;
import org.hl7.fhir.r4.model.Money;
import org.hl7.fhir.r4.model.Quantity;
import org.hl7.fhir.r4.model.StringType;
import org.springframework.stereotype.Component;

@Component
public class ChargeItemDefinitionMapper {

    /** Maps the canonical patient-and-location price result, never a generic product cost. */
    public ChargeItemDefinition toFhir(OrderHint hint) {
        ChargeItemDefinition resource = new ChargeItemDefinition();
        resource.setId(hint.getOrderableUuid());
        resource.setStatus(Enumerations.PublicationStatus.ACTIVE);
        resource.setName(hint.getProductName());
        resource.setDate(hint.getComputedAt());
        resource.getMeta().setLastUpdated(hint.getComputedAt());

        CodeableConcept code = new CodeableConcept();
        code.addCoding(new Coding()
                .setSystem(OdooConstants.FHIR_OPENMRS_INVENTORY_ITEM)
                .setCode(hint.getOrderableUuid())
                .setDisplay(hint.getProductName()));
        resource.setCode(code);

        Money money = new Money().setValue(hint.getValue()).setCurrency(hint.getCurrency());
        ChargeItemDefinition.ChargeItemDefinitionPropertyGroupPriceComponentComponent component =
                new ChargeItemDefinition.ChargeItemDefinitionPropertyGroupPriceComponentComponent()
                        .setType(ChargeItemDefinition.ChargeItemDefinitionPriceComponentType.BASE)
                        .setAmount(money);
        resource.addPropertyGroup().addPriceComponent(component);

        Extension context = new Extension(OdooConstants.FHIR_SRX_ORDER_HINT_CONTEXT);
        context.addExtension("patient", new StringType(hint.getPatientUuid()));
        context.addExtension("orderable", new StringType(hint.getOrderableUuid()));
        context.addExtension("location", new StringType(hint.getLocationUuid()));
        context.addExtension("productUom", new StringType(hint.getProductUom()));
        context.addExtension(
                "quantityBasis",
                new Quantity()
                        .setValue(hint.getQuantityBasis())
                        .setUnit(hint.getProductUom())
                        .setSystem(OdooConstants.FHIR_SRX_ODOO_UOM)
                        .setCode(hint.getProductUomCode()));
        context.addExtension("taxTreatment", new StringType(hint.getTaxTreatment()));
        if (hint.getPricelistRuleId() != null) {
            context.addExtension("pricelistRuleId", new IntegerType(hint.getPricelistRuleId()));
        }
        context.addExtension("computedAt", new org.hl7.fhir.r4.model.InstantType(hint.getComputedAt()));
        context.addExtension("contextDigest", new StringType(hint.getContextDigest()));
        resource.addExtension(context);
        return resource;
    }
}
