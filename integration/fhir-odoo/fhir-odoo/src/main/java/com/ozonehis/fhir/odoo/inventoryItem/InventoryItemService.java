/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.inventoryItem;

import org.hl7.fhir.r4.model.Bundle;

public interface InventoryItemService {

    /**
     * Read the one Odoo-computed availability projection for an exact order context.
     *
     * @param orderableUuid exact OpenMRS orderable UUID
     * @param locationUuid exact OpenMRS order location UUID
     * @return Bundle of InventoryItems
     */
    Bundle searchForInventoryItems(String orderableUuid, String locationUuid);
}
