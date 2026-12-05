package org.openmrs.module.initializer.api.beds;

import org.openmrs.annotation.OpenmrsProfile;
import org.openmrs.module.bedmanagement.entity.BedType;
import org.openmrs.module.initializer.api.loaders.BaseCsvLoader;
import org.springframework.beans.factory.annotation.Autowired;

@OpenmrsProfile(modules = { "bedmanagement:*" })
public class BedTypesLoader extends BaseCsvLoader<BedType, BedTypesCsvParser> {
	
	@Autowired
	public void setParser(BedTypesCsvParser parser) {
		this.parser = parser;
	}
}
