package org.openmrs.module.initializer.api.beds;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;

import java.util.List;
import java.util.stream.Collectors;

import org.junit.Before;
import org.junit.Test;
import org.openmrs.Location;
import org.openmrs.api.LocationService;
import org.openmrs.module.bedmanagement.entity.Bed;
import org.openmrs.module.bedmanagement.entity.BedLocationMapping;
import org.openmrs.module.bedmanagement.entity.BedType;
import org.openmrs.module.bedmanagement.service.BedManagementService;
import org.openmrs.module.initializer.DomainBaseModuleContextSensitive_2_7_Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;

public class BedsLoaderIntegrationTest extends DomainBaseModuleContextSensitive_2_7_Test {
	
	private static final String WARD = "5d1d7c7e-6f3e-4c55-9d47-1b8a3a3e0101";
	
	private static final String ROOM = "5d1d7c7e-6f3e-4c55-9d47-1b8a3a3e0102";
	
	private static final String SECOND_WARD = "5d1d7c7e-6f3e-4c55-9d47-1b8a3a3e0103";
	
	private static final String SECOND_ROOM = "5d1d7c7e-6f3e-4c55-9d47-1b8a3a3e0104";
	
	@Autowired
	@Qualifier("bedManagementService")
	private BedManagementService bedManagementService;
	
	@Autowired
	@Qualifier("locationService")
	private LocationService locationService;
	
	@Autowired
	private BedTypesLoader bedTypesLoader;
	
	@Autowired
	private BedsLoader bedsLoader;
	
	@Before
	public void setup() throws Exception {
		executeDataSet("testdata/test-beds-2.7.xml");
	}
	
	@Test
	public void load_shouldCreateAndEditBedTypesAndBeds() {
		bedTypesLoader.load();
		bedsLoader.load();
		
		BedType created = bedManagementService.getBedTypeByUuid("7a2f4f0e-2b1c-4d8e-9f3a-5c6d7e8f9002");
		assertEquals("Inpatient Bed", created.getName());
		assertEquals("INPATIENT", created.getDisplayName());
		BedType edited = bedManagementService.getBedTypeByUuid("7a2f4f0e-2b1c-4d8e-9f3a-5c6d7e8f9001");
		assertEquals("Existing Type (edited)", edited.getName());
		assertEquals("EDITED", edited.getDisplayName());
		
		// A new bed starts available in its declared ward, room and cell.
		Bed newBed = bedManagementService.getBedByUuid("7a2f4f0e-2b1c-4d8e-9f3a-5c6d7e8f9104");
		assertEquals("NEW-1", newBed.getBedNumber());
		assertEquals("AVAILABLE", newBed.getStatus());
		assertEquals(created, newBed.getBedType());
		assertPlaced(newBed, WARD, ROOM, 4, 1);
		
		// Bed type and ward may be named instead of identified.
		Bed namedBed = bedManagementService.getBedByUuid("7a2f4f0e-2b1c-4d8e-9f3a-5c6d7e8f9105");
		assertEquals(created, namedBed.getBedType());
		assertPlaced(namedBed, WARD, null, 5, 1);
	}
	
	@Test
	public void load_shouldKeepTheOccupancyOfAnExistingBed() {
		bedTypesLoader.load();
		bedsLoader.load();
		
		assertEquals("OCCUPIED", bedManagementService.getBedByUuid("7a2f4f0e-2b1c-4d8e-9f3a-5c6d7e8f9101").getStatus());
	}
	
	@Test
	public void load_shouldKeepOneMappingForABedRedeclaredInItsOwnCell() {
		bedTypesLoader.load();
		bedsLoader.load();
		
		assertPlaced(bedManagementService.getBedByUuid("7a2f4f0e-2b1c-4d8e-9f3a-5c6d7e8f9101"), WARD, ROOM, 1, 1);
	}
	
	@Test
	public void load_shouldMoveABedAndLeaveItsPreviousCellEmpty() {
		bedTypesLoader.load();
		bedsLoader.load();
		
		Bed moved = bedManagementService.getBedByUuid("7a2f4f0e-2b1c-4d8e-9f3a-5c6d7e8f9102");
		assertPlaced(moved, SECOND_WARD, SECOND_ROOM, 1, 1);
		BedLocationMapping previousCell = bedManagementService.getBedLocationMappingByLocationUuidAndRowColumn(WARD, 2,
		    1);
		assertNotNull(previousCell);
		assertNull(previousCell.getBed());
	}
	
	@Test
	public void load_shouldNotVoidAnOccupiedBed() {
		bedTypesLoader.load();
		bedsLoader.load();
		
		Bed stillOccupied = bedManagementService.getBedByUuid("7a2f4f0e-2b1c-4d8e-9f3a-5c6d7e8f9103");
		assertFalse(stillOccupied.getVoided());
		assertPlaced(stillOccupied, WARD, null, 3, 1);
	}
	
	private void assertPlaced(Bed bed, String wardUuid, String roomUuid, int row, int column) {
		Location ward = locationService.getLocationByUuid(wardUuid);
		List<BedLocationMapping> mappings = bedManagementService.getBedLocationMappingsByLocation(ward).stream()
		        .filter(m -> m.getBed() != null && m.getBed().getId().equals(bed.getId())).collect(Collectors.toList());
		assertEquals("exactly one mapping for " + bed.getBedNumber(), 1, mappings.size());
		BedLocationMapping mapping = mappings.get(0);
		assertEquals(roomUuid, mapping.getRoom() == null ? null : mapping.getRoom().getUuid());
		assertEquals(row, mapping.getRow());
		assertEquals(column, mapping.getColumn());
	}
}
