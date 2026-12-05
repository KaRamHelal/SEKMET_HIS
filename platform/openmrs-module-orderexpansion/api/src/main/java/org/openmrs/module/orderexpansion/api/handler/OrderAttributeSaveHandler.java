/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.orderexpansion.api.handler;

import java.util.Date;

import org.openmrs.Order;
import org.openmrs.User;
import org.openmrs.annotation.Handler;
import org.openmrs.api.handler.SaveHandler;
import org.openmrs.customdatatype.CustomDatatypeUtil;
import org.springframework.stereotype.Component;

@Handler(supports = Order.class, order = 100)
@Component("orderExpansionOrderAttributeSaveHandler")
public class OrderAttributeSaveHandler implements SaveHandler<Order> {
	
	@Override
	public void handle(Order order, User creator, Date dateCreated, String other) {
		CustomDatatypeUtil.saveAttributesIfNecessary(order);
	}
}
