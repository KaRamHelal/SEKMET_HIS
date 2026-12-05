package org.openmrs.module.initializer.api.appt.servicedefinitions;

import org.apache.commons.lang3.StringUtils;
import org.openmrs.annotation.OpenmrsProfile;
import org.openmrs.api.context.Context;
import org.openmrs.customdatatype.CustomDatatypeUtil;
import org.openmrs.module.appointments.model.AppointmentServiceAttribute;
import org.openmrs.module.appointments.model.AppointmentServiceAttributeType;
import org.openmrs.module.appointments.model.AppointmentServiceDefinition;
import org.openmrs.module.appointments.service.AppointmentServiceAttributeTypeService;
import org.openmrs.module.initializer.api.BaseAttributeLineProcessor;
import org.openmrs.module.initializer.api.CsvLine;

/**
 * Processes the {@code Attribute|<type>} columns of appointment service definitions, like the locations domain does
 * for Location attributes.
 */
@OpenmrsProfile(modules = { "appointments:*" })
public class AppointmentServiceAttributeLineProcessor extends BaseAttributeLineProcessor<AppointmentServiceDefinition, AppointmentServiceAttributeType, AppointmentServiceAttribute> {
	
	@Override
	public AppointmentServiceAttributeType getAttributeType(String identifier) {
		if (StringUtils.isBlank(identifier)) {
			throw new IllegalArgumentException("A blank attribute type identifier was provided.");
		}
		AppointmentServiceAttributeTypeService service = Context.getService(AppointmentServiceAttributeTypeService.class);
		AppointmentServiceAttributeType ret = service.getAttributeTypeByUuid(identifier);
		if (ret == null) {
			for (AppointmentServiceAttributeType candidate : service.getAllAttributeTypes(false)) {
				if (identifier.equals(candidate.getName())) {
					return candidate;
				}
			}
		}
		return ret;
	}
	
	/**
	 * Core services serialize new attribute values on save; the Appointments service does not, so the value reference
	 * is set here before the definition is saved.
	 */
	@Override
	public AppointmentServiceDefinition fill(AppointmentServiceDefinition instance, CsvLine line)
	        throws IllegalArgumentException {
		super.fill(instance, line);
		CustomDatatypeUtil.saveAttributesIfNecessary(instance);
		return instance;
	}

	@Override
	public AppointmentServiceAttribute newAttribute() {
		return new AppointmentServiceAttribute();
	}
}
