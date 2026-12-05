/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.chargeItemDefinition;

import org.hl7.fhir.r4.model.Bundle;

public interface ChargeItemDefinitionService {

    /**
     * Read the one Odoo-computed price for an exact clinical order context.
     *
     * @param orderableUuid exact OpenMRS orderable UUID
     * @param patientUuid exact OpenMRS patient UUID
     * @param locationUuid exact OpenMRS order location UUID
     * @return Bundle of ChargeItemDefinitions
     */
    Bundle searchForChargeItemDefinitions(String orderableUuid, String patientUuid, String locationUuid);
}
