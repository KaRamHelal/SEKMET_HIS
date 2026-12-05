package org.openmrs.module.initializer.api.beds;

import org.openmrs.annotation.OpenmrsProfile;
import org.openmrs.module.bedmanagement.entity.Bed;
import org.openmrs.module.initializer.api.loaders.BaseCsvLoader;
import org.springframework.beans.factory.annotation.Autowired;

@OpenmrsProfile(modules = { "bedmanagement:*" })
public class BedsLoader extends BaseCsvLoader<Bed, BedsCsvParser> {
	
	@Autowired
	public void setParser(BedsCsvParser parser) {
		this.parser = parser;
	}
}
