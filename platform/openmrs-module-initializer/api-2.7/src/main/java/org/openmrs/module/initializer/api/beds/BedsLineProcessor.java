package org.openmrs.module.initializer.api.beds;

import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import org.apache.commons.lang3.StringUtils;
import org.openmrs.Location;
import org.openmrs.annotation.OpenmrsProfile;
import org.openmrs.api.LocationService;
import org.openmrs.module.bedmanagement.constants.BedStatus;
import org.openmrs.module.bedmanagement.entity.Bed;
import org.openmrs.module.bedmanagement.entity.BedLocationMapping;
import org.openmrs.module.bedmanagement.entity.BedType;
import org.openmrs.module.bedmanagement.service.BedManagementService;
import org.openmrs.module.initializer.api.BaseLineProcessor;
import org.openmrs.module.initializer.api.CsvLine;
import org.openmrs.module.initializer.api.utils.Utils;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;

/**
 * Fills a bed from its CSV line. A bed's ward, room and layout cell live in Bed Management's separate
 * bed-location mapping, which can only be written once the bed is saved, so the declared placement is
 * held here until {@link BedsCsvParser#save(Bed)} takes it.
 */
@OpenmrsProfile(modules = { "bedmanagement:*" })
public class BedsLineProcessor extends BaseLineProcessor<Bed> {
	
	protected static final String HEADER_BED_NUMBER = "bed number";
	
	protected static final String HEADER_BED_TYPE = "bed type";
	
	protected static final String HEADER_LOCATION = "location";
	
	protected static final String HEADER_ROOM = "room";
	
	protected static final String HEADER_ROW = "row";
	
	protected static final String HEADER_COLUMN = "column";
	
	private final BedManagementService bedManagementService;
	
	private final LocationService locationService;
	
	private final Map<Bed, Placement> placements = new IdentityHashMap<>();
	
	@Autowired
	public BedsLineProcessor(@Qualifier("bedManagementService") BedManagementService bedManagementService,
	    @Qualifier("locationService") LocationService locationService) {
		super();
		this.bedManagementService = bedManagementService;
		this.locationService = locationService;
	}
	
	@Override
	public Bed fill(Bed bed, CsvLine line) throws IllegalArgumentException {
		bed.setBedNumber(line.get(HEADER_BED_NUMBER, true));
		bed.setBedType(fetchBedType(line.get(HEADER_BED_TYPE, true)));
		if (bed.getStatus() == null) {
			// A bed's status is its occupancy, owned by admission and discharge once the bed exists.
			bed.setStatus(BedStatus.AVAILABLE.toString());
		}
		Location ward = fetchLocation(line.get(HEADER_LOCATION, true));
		String roomId = line.getString(HEADER_ROOM);
		Location room = StringUtils.isBlank(roomId) ? null : fetchLocation(roomId);
		Integer row = line.getInt(HEADER_ROW);
		Integer column = line.getInt(HEADER_COLUMN);
		if (row == null || column == null) {
			throw new IllegalArgumentException("Bed " + bed.getBedNumber() + " needs a row and a column.");
		}
		placements.put(bed, new Placement(ward, room, row, column));
		return bed;
	}
	
	Placement takePlacement(Bed bed) {
		return placements.remove(bed);
	}
	
	private BedType fetchBedType(String id) {
		BedType bedType = bedManagementService.getBedTypeByUuid(id);
		if (bedType == null) {
			List<BedType> named = bedManagementService.getBedTypes(id, 1, 0);
			bedType = named.isEmpty() ? null : named.get(0);
		}
		if (bedType == null) {
			throw new IllegalArgumentException("No bed type could be fetched from: " + id);
		}
		return bedType;
	}
	
	private Location fetchLocation(String id) {
		Location location = Utils.fetchLocation(id, locationService);
		if (location == null) {
			throw new IllegalArgumentException("No location could be fetched from: " + id);
		}
		return location;
	}
	
	static class Placement {
		
		final Location ward;
		
		final Location room;
		
		final int row;
		
		final int column;
		
		Placement(Location ward, Location room, int row, int column) {
			this.ward = ward;
			this.room = room;
			this.row = row;
			this.column = column;
		}
		
		boolean isHeldBy(BedLocationMapping mapping) {
			return mapping.getLocation() != null && mapping.getLocation().equals(ward)
			        && Objects.equals(mapping.getRoom(), room) && mapping.getRow() == row
			        && mapping.getColumn() == column;
		}
	}
}
