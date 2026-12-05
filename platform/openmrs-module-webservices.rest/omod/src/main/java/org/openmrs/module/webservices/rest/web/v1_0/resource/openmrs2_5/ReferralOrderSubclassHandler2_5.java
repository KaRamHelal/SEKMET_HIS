/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.webservices.rest.web.v1_0.resource.openmrs2_5;

import io.swagger.models.Model;
import io.swagger.models.ModelImpl;
import io.swagger.models.properties.IntegerProperty;
import io.swagger.models.properties.RefProperty;
import io.swagger.models.properties.StringProperty;
import org.openmrs.Order;
import org.openmrs.ReferralOrder;
import org.openmrs.api.context.Context;
import org.openmrs.module.webservices.docs.swagger.core.property.EnumProperty;
import org.openmrs.module.webservices.rest.web.RequestContext;
import org.openmrs.module.webservices.rest.web.annotation.PropertyGetter;
import org.openmrs.module.webservices.rest.web.annotation.SubClassHandler;
import org.openmrs.module.webservices.rest.web.api.RestService;
import org.openmrs.module.webservices.rest.web.representation.DefaultRepresentation;
import org.openmrs.module.webservices.rest.web.representation.FullRepresentation;
import org.openmrs.module.webservices.rest.web.representation.Representation;
import org.openmrs.module.webservices.rest.web.resource.api.PageableResult;
import org.openmrs.module.webservices.rest.web.resource.impl.BaseDelegatingSubclassHandler;
import org.openmrs.module.webservices.rest.web.resource.impl.DelegatingResourceDescription;
import org.openmrs.module.webservices.rest.web.resource.impl.DelegatingSubclassHandler;
import org.openmrs.module.webservices.rest.web.response.ResourceDoesNotSupportOperationException;
import org.openmrs.module.webservices.rest.web.v1_0.resource.openmrs1_10.OrderResource1_10;

/**
 * Exposes the core {@link ReferralOrder} through the existing order resource.
 */
@SubClassHandler(supportedClass = ReferralOrder.class, supportedOpenmrsVersions = { "2.5.* - 9.*" })
public class ReferralOrderSubclassHandler2_5 extends BaseDelegatingSubclassHandler<Order, ReferralOrder> implements DelegatingSubclassHandler<Order, ReferralOrder> {
	
	@Override
	public String getTypeName() {
		return "referralorder";
	}
	
	@Override
	public ReferralOrder newDelegate() {
		return new ReferralOrder();
	}
	
	@Override
	public PageableResult getAllByType(RequestContext context) throws ResourceDoesNotSupportOperationException {
		throw new ResourceDoesNotSupportOperationException();
	}
	
	@Override
	public DelegatingResourceDescription getRepresentationDescription(Representation rep) {
		DelegatingResourceDescription description = orderResource().getRepresentationDescription(rep);
		if (description == null) {
			return null;
		}
		if (rep instanceof DefaultRepresentation) {
			description.addProperty("specimenSource", Representation.REF);
			description.addProperty("frequency", Representation.REF);
			description.addProperty("location", Representation.REF);
		} else if (rep instanceof FullRepresentation) {
			description.addProperty("specimenSource", Representation.FULL);
			description.addProperty("frequency", Representation.DEFAULT);
			description.addProperty("location", Representation.FULL);
		} else {
			return null;
		}
		description.addProperty("laterality");
		description.addProperty("clinicalHistory");
		description.addProperty("numberOfRepeats");
		return description;
	}
	
	@Override
	public DelegatingResourceDescription getCreatableProperties() {
		DelegatingResourceDescription description = orderResource().getCreatableProperties();
		description.addProperty("specimenSource");
		description.addProperty("laterality");
		description.addProperty("clinicalHistory");
		description.addProperty("frequency");
		description.addProperty("numberOfRepeats");
		description.addProperty("location");
		return description;
	}
	
	@Override
	public DelegatingResourceDescription getUpdatableProperties() throws ResourceDoesNotSupportOperationException {
		return orderResource().getUpdatableProperties();
	}
	
	@Override
	public Model getGETModel(Representation rep) {
		ModelImpl model = (ModelImpl) orderResource().getGETModel(rep);
		model.property("laterality", new EnumProperty(ReferralOrder.Laterality.class))
		        .property("clinicalHistory", new StringProperty()).property("numberOfRepeats", new IntegerProperty());
		if (rep instanceof DefaultRepresentation) {
			model.property("specimenSource", new RefProperty("#/definitions/ConceptGetRef"))
			        .property("frequency", new RefProperty("#/definitions/OrderfrequencyGetRef"))
			        .property("location", new RefProperty("#/definitions/ConceptGetRef"));
		} else if (rep instanceof FullRepresentation) {
			model.property("specimenSource", new RefProperty("#/definitions/ConceptGet"))
			        .property("frequency", new RefProperty("#/definitions/OrderfrequencyGet"))
			        .property("location", new RefProperty("#/definitions/ConceptGet"));
		}
		return model;
	}
	
	@Override
	public Model getCREATEModel(Representation rep) {
		ModelImpl model = (ModelImpl) orderResource().getCREATEModel(rep);
		return model.property("specimenSource", new StringProperty().example("uuid"))
		        .property("laterality", new EnumProperty(ReferralOrder.Laterality.class))
		        .property("clinicalHistory", new StringProperty())
		        .property("frequency", new StringProperty().example("uuid"))
		        .property("numberOfRepeats", new IntegerProperty())
		        .property("location", new StringProperty().example("uuid"));
	}
	
	@PropertyGetter("display")
	public static String getDisplay(ReferralOrder delegate) {
		return orderResource().getDisplayString(delegate);
	}
	
	private static OrderResource1_10 orderResource() {
		return (OrderResource1_10) Context.getService(RestService.class).getResourceBySupportedClass(Order.class);
	}
}
