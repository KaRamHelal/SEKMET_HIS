package org.openmrs.module.initializer.attributes.types;

import java.util.Set;

import org.openmrs.annotation.OpenmrsProfile;
import org.openmrs.api.context.Context;
import org.openmrs.attribute.BaseAttributeType;
import org.openmrs.module.appointments.model.AppointmentServiceAttributeType;
import org.openmrs.module.appointments.service.AppointmentServiceAttributeTypeService;
import org.openmrs.module.initializer.api.attributes.types.AttributeTypeEntity;

/**
 * Saves and fetches appointment service attribute types through the Appointments module's own service.
 */
@OpenmrsProfile(openmrsPlatformVersion = "2.2.0", modules = { "appointments:*" })
public class AttributeTypesProxyServiceImpl2_2Appointments extends AttributeTypesProxyServiceImpl2_2 {
	
	private AppointmentServiceAttributeTypeService service() {
		return Context.getService(AppointmentServiceAttributeTypeService.class);
	}
	
	@Override
	public Set<AttributeTypeEntity> getSupportedTypes() {
		Set<AttributeTypeEntity> types = super.getSupportedTypes();
		types.add(AttributeTypeEntity.APPOINTMENT_SERVICE);
		return types;
	}
	
	@Override
	protected BaseAttributeType<?> save(BaseAttributeType<?> instance) {
		if (instance instanceof AppointmentServiceAttributeType) {
			return service().save((AppointmentServiceAttributeType) instance);
		}
		return super.save(instance);
	}
	
	@Override
	protected BaseAttributeType<?> getByUuid(String uuid, AttributeTypeEntity typeEnum) {
		if (typeEnum == AttributeTypeEntity.APPOINTMENT_SERVICE) {
			return service().getAttributeTypeByUuid(uuid);
		}
		return super.getByUuid(uuid, typeEnum);
	}
	
	@Override
	protected BaseAttributeType<?> getByName(String name, AttributeTypeEntity typeEnum) {
		if (typeEnum == AttributeTypeEntity.APPOINTMENT_SERVICE) {
			for (AppointmentServiceAttributeType candidate : service().getAllAttributeTypes(true)) {
				if (name.equals(candidate.getName())) {
					return candidate;
				}
			}
			return null;
		}
		return super.getByName(name, typeEnum);
	}
}
