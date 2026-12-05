/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.orderexpansion.web.resources;

import java.util.ArrayList;

import org.openmrs.Order;
import org.openmrs.OrderAttribute;
import org.openmrs.OrderAttributeType;
import org.openmrs.api.context.Context;
import org.openmrs.module.webservices.rest.web.RequestContext;
import org.openmrs.module.webservices.rest.web.annotation.PropertySetter;
import org.openmrs.module.webservices.rest.web.annotation.SubResource;
import org.openmrs.module.webservices.rest.web.resource.impl.NeedsPaging;
import org.openmrs.module.webservices.rest.web.response.ResourceDoesNotSupportOperationException;
import org.openmrs.module.webservices.rest.web.response.ResponseException;
import org.openmrs.module.webservices.rest.web.v1_0.resource.openmrs1_9.BaseAttributeCrudResource1_9;
import org.openmrs.util.PrivilegeConstants;

@SubResource(parent = OrderResource2_3.class, path = "attribute", supportedClass = OrderAttribute.class, supportedOpenmrsVersions = {
        "2.5.* - 9.*" })
public class OrderAttributeResource2_5 extends BaseAttributeCrudResource1_9<OrderAttribute, Order, OrderResource2_3> {

	@PropertySetter("attributeType")
	public static void setAttributeType(OrderAttribute attribute, OrderAttributeType attributeType) {
		attribute.setAttributeType(attributeType);
	}

	@Override
	public String getRequiredGetPrivilege() {
		return PrivilegeConstants.GET_ORDERS;
	}

	@Override
	public Order getParent(OrderAttribute attribute) {
		return attribute.getOrder();
	}

	@Override
	public void setParent(OrderAttribute attribute, Order order) {
		attribute.setOrder(order);
	}

	@Override
	public OrderAttribute getByUniqueId(String uuid) {
		return Context.getOrderService().getOrderAttributeByUuid(uuid);
	}

	@Override
	public NeedsPaging<OrderAttribute> doGetAll(Order parent, RequestContext context) throws ResponseException {
		return new NeedsPaging<>(new ArrayList<>(parent.getActiveAttributes()), context);
	}

	@Override
	public OrderAttribute newDelegate() {
		return new OrderAttribute();
	}

	@Override
	public OrderAttribute save(OrderAttribute delegate) {
		throw new ResourceDoesNotSupportOperationException();
	}

	@Override
	protected void delete(OrderAttribute delegate, String reason, RequestContext context) throws ResponseException {
		throw new ResourceDoesNotSupportOperationException();
	}

	@Override
	public void purge(OrderAttribute delegate, RequestContext context) throws ResponseException {
		throw new ResourceDoesNotSupportOperationException();
	}
}
