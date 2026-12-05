package org.openmrs.module.initializer.attributes.types;

import static org.openmrs.module.initializer.api.attributes.types.AttributeTypeEntity.APPOINTMENT_SERVICE;

import org.openmrs.annotation.OpenmrsProfile;
import org.openmrs.attribute.BaseAttributeType;
import org.openmrs.module.appointments.model.AppointmentServiceAttributeType;
import org.openmrs.module.initializer.api.attributes.types.AttributeTypeEntity;

/**
 * Adds appointment service attribute types when the Appointments module is running. The entity name is
 * {@code AppointmentService}.
 */
@OpenmrsProfile(openmrsPlatformVersion = "2.2.0", modules = { "appointments:*" })
public class AttributeTypeCsvLineHandlerImpl2_2Appointments extends AttributeTypeCsvLineHandlerImpl2_2 {
	
	@Override
	protected AttributeTypeEntity getType(String attributeDomain) {
		AttributeTypeEntity type = super.getType(attributeDomain);
		if ("AppointmentService".equalsIgnoreCase(attributeDomain)
		        || APPOINTMENT_SERVICE.toString().equalsIgnoreCase(attributeDomain)) {
			type = APPOINTMENT_SERVICE;
		}
		return type;
	}
	
	@Override
	protected BaseAttributeType<?> newType(AttributeTypeEntity type) {
		if (type == APPOINTMENT_SERVICE) {
			return new AppointmentServiceAttributeType();
		}
		return super.newType(type);
	}
}
