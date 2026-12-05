/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.invoice;

import com.ozonehis.fhir.odoo.model.OdooInvoice;
import java.util.List;

public record InvoicePage(List<OdooInvoice> invoices, int total) {}
