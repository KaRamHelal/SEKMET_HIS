package org.openmrs.module.initializer.api.beds;

import org.apache.commons.lang3.StringUtils;
import org.openmrs.annotation.OpenmrsProfile;
import org.openmrs.module.bedmanagement.entity.Bed;
import org.openmrs.module.bedmanagement.entity.BedLocationMapping;
import org.openmrs.module.bedmanagement.service.BedManagementService;
import org.openmrs.module.initializer.Domain;
import org.openmrs.module.initializer.api.BaseLineProcessor;
import org.openmrs.module.initializer.api.CsvLine;
import org.openmrs.module.initializer.api.CsvParser;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;

@OpenmrsProfile(modules = { "bedmanagement:*" })
public class BedsCsvParser extends CsvParser<Bed, BaseLineProcessor<Bed>> {
	
	private final BedManagementService bedManagementService;
	
	private final BedsLineProcessor processor;
	
	@Autowired
	public BedsCsvParser(@Qualifier("bedManagementService") BedManagementService bedManagementService,
	    BedsLineProcessor processor) {
		super(processor);
		this.bedManagementService = bedManagementService;
		this.processor = processor;
	}
	
	@Override
	public Domain getDomain() {
		return Domain.BEDS;
	}
	
	@Override
	public Bed bootstrap(CsvLine line) throws IllegalArgumentException {
		String uuid = line.getUuid();
		Bed bed = StringUtils.isNotBlank(uuid) ? bedManagementService.getBedByUuid(uuid) : null;
		if (bed == null) {
			bed = new Bed();
			if (StringUtils.isNotBlank(uuid)) {
				bed.setUuid(uuid);
			}
		}
		return bed;
	}
	
	@Override
	public Bed save(Bed bed) {
		BedsLineProcessor.Placement placement = processor.takePlacement(bed);
		if (Boolean.TRUE.equals(bed.getVoided())) {
			if (bed.getId() != null) {
				// Bed Management refuses to remove an occupied bed.
				bedManagementService.deleteBed(bed, bed.getVoidReason());
			}
			return bed;
		}
		Bed saved = bedManagementService.saveBed(bed);
		if (placement != null) {
			place(saved, placement);
		}
		return saved;
	}
	
	/**
	 * Writes the bed's ward, room and layout cell only when they differ from its current mapping:
	 * saving the bed's own unchanged cell again would add a second mapping row for it.
	 */
	private void place(Bed bed, BedsLineProcessor.Placement placement) {
		BedLocationMapping current = bedManagementService.getBedLocationMappingByBedId(bed.getId());
		if (current != null && placement.isHeldBy(current)) {
			return;
		}
		if (current != null) {
			// The bed moves: its previous cell stays in the ward layout as an empty cell.
			current.setBed(null);
			bedManagementService.saveBedLocationMapping(current);
		}
		BedLocationMapping mapping = new BedLocationMapping();
		mapping.setBed(bed);
		mapping.setLocation(placement.ward);
		mapping.setRoom(placement.room);
		mapping.setRow(placement.row);
		mapping.setColumn(placement.column);
		bedManagementService.saveBedLocationMapping(mapping);
	}
}
