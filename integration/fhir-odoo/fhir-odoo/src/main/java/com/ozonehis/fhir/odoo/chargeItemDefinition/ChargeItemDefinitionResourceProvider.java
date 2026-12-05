/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.chargeItemDefinition;

import static com.ozonehis.fhir.odoo.util.FhirRequestValidator.canonicalUuid;
import static com.ozonehis.fhir.odoo.util.FhirRequestValidator.orderableUuid;
import static com.ozonehis.fhir.odoo.util.FhirRequestValidator.requirePostFormSearch;
import static com.ozonehis.fhir.odoo.util.FhirRequestValidator.single;

import ca.uhn.fhir.rest.annotation.Search;
import ca.uhn.fhir.rest.api.server.RequestDetails;
import ca.uhn.fhir.rest.server.IResourceProvider;
import com.ozonehis.fhir.annotations.FhirOdooProvider;
import com.ozonehis.fhir.odoo.api.OdooReadFacadeException;
import com.ozonehis.fhir.odoo.util.FhirReadErrors;
import java.util.Map;
import java.util.Set;
import org.hl7.fhir.instance.model.api.IBaseResource;
import org.hl7.fhir.r4.model.Bundle;
import org.hl7.fhir.r4.model.ChargeItemDefinition;
import org.springframework.beans.factory.annotation.Autowired;

@FhirOdooProvider
@SuppressWarnings("unused")
public class ChargeItemDefinitionResourceProvider implements IResourceProvider {

    private static final Set<String> PARAMETERS = Set.of("code", "subject", "location");

    private final ChargeItemDefinitionService chargeItemDefinitionService;

    @Autowired
    public ChargeItemDefinitionResourceProvider(ChargeItemDefinitionService chargeItemDefinitionService) {
        this.chargeItemDefinitionService = chargeItemDefinitionService;
    }

    @Override
    public Class<? extends IBaseResource> getResourceType() {
        return ChargeItemDefinition.class;
    }

    @Search(allowUnknownParams = true)
    public Bundle searchForChargeItemDefinitions(RequestDetails requestDetails) {
        requirePostFormSearch(requestDetails, PARAMETERS, PARAMETERS);
        Map<String, String[]> parameters = requestDetails.getParameters();
        String code = orderableUuid(single(parameters, "code", 36), "ORDERABLE");
        String subject = canonicalUuid(single(parameters, "subject", 36), "PATIENT");
        String location = canonicalUuid(single(parameters, "location", 36), "LOCATION");
        try {
            return chargeItemDefinitionService.searchForChargeItemDefinitions(code, subject, location);
        } catch (OdooReadFacadeException error) {
            throw FhirReadErrors.publicError(error, "SRX_ODOO_PRICE_UNAVAILABLE");
        }
    }
}
