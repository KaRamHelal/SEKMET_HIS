package org.openmrs.module.initializer.api.beds;

import org.openmrs.annotation.OpenmrsProfile;
import org.openmrs.module.bedmanagement.entity.BedType;
import org.openmrs.module.initializer.api.BaseLineProcessor;
import org.openmrs.module.initializer.api.CsvLine;

@OpenmrsProfile(modules = { "bedmanagement:*" })
public class BedTypesLineProcessor extends BaseLineProcessor<BedType> {
	
	protected static final String HEADER_DISPLAY_NAME = "display name";
	
	@Override
	public BedType fill(BedType bedType, CsvLine line) throws IllegalArgumentException {
		bedType.setName(line.get(HEADER_NAME, true));
		bedType.setDisplayName(line.get(HEADER_DISPLAY_NAME, true));
		bedType.setDescription(line.getString(HEADER_DESC));
		return bedType;
	}
}
