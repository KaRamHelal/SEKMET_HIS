package org.openmrs.module.initializer.api.beds;

import org.apache.commons.lang3.StringUtils;
import org.openmrs.annotation.OpenmrsProfile;
import org.openmrs.module.bedmanagement.entity.BedType;
import org.openmrs.module.bedmanagement.service.BedManagementService;
import org.openmrs.module.initializer.Domain;
import org.openmrs.module.initializer.api.BaseLineProcessor;
import org.openmrs.module.initializer.api.CsvLine;
import org.openmrs.module.initializer.api.CsvParser;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;

@OpenmrsProfile(modules = { "bedmanagement:*" })
public class BedTypesCsvParser extends CsvParser<BedType, BaseLineProcessor<BedType>> {
	
	private final BedManagementService bedManagementService;
	
	@Autowired
	public BedTypesCsvParser(@Qualifier("bedManagementService") BedManagementService bedManagementService,
	    BedTypesLineProcessor processor) {
		super(processor);
		this.bedManagementService = bedManagementService;
	}
	
	@Override
	public Domain getDomain() {
		return Domain.BED_TYPES;
	}
	
	@Override
	public BedType bootstrap(CsvLine line) throws IllegalArgumentException {
		String uuid = line.getUuid();
		BedType bedType = StringUtils.isNotBlank(uuid) ? bedManagementService.getBedTypeByUuid(uuid) : null;
		if (bedType == null) {
			bedType = new BedType();
			if (StringUtils.isNotBlank(uuid)) {
				bedType.setUuid(uuid);
			}
		}
		return bedType;
	}
	
	@Override
	public BedType save(BedType instance) {
		return bedManagementService.saveBedType(instance);
	}
}
