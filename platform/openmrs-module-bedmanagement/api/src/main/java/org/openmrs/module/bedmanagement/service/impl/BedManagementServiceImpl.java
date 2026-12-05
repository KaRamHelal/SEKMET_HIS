/**
 * The contents of this file are subject to the OpenMRS Public License
 * Version 1.0 (the "License"); you may not use this file except in
 * compliance with the License. You may obtain a copy of the License at
 * http://license.openmrs.org
 *
 * Software distributed under the License is distributed on an "AS IS"
 * basis, WITHOUT WARRANTY OF ANY KIND, either express or implied. See the
 * License for the specific language governing rights and limitations
 * under the License.
 *
 * Copyright (C) OpenMRS, LLC.  All Rights Reserved.
 */
package org.openmrs.module.bedmanagement.service.impl;

import org.apache.commons.lang3.StringUtils;
import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;
import org.openmrs.Encounter;
import org.openmrs.Location;
import org.openmrs.LocationTag;
import org.openmrs.Patient;
import org.openmrs.Visit;
import org.openmrs.api.APIException;
import org.openmrs.api.LocationService;
import org.openmrs.api.context.Context;
import org.openmrs.api.impl.BaseOpenmrsService;
import org.openmrs.module.bedmanagement.AdmissionLocation;
import org.openmrs.module.bedmanagement.BedDetails;
import org.openmrs.module.bedmanagement.constants.BedManagementApiConstants;
import org.openmrs.module.bedmanagement.constants.BedStatus;
import org.openmrs.module.bedmanagement.dao.BedManagementDao;
import org.openmrs.module.bedmanagement.entity.Bed;
import org.openmrs.module.bedmanagement.entity.BedLocationMapping;
import org.openmrs.module.bedmanagement.entity.BedPatientAssignment;
import org.openmrs.module.bedmanagement.entity.BedTag;
import org.openmrs.module.bedmanagement.entity.BedType;
import org.openmrs.module.bedmanagement.exception.BedOccupiedException;
import org.openmrs.module.bedmanagement.service.BedManagementService;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@Transactional
public class BedManagementServiceImpl extends BaseOpenmrsService implements BedManagementService {
	
	private BedManagementDao bedManagementDao;
	
	private LocationService locationService;
	
	private final Log log = LogFactory.getLog(getClass());
	
	public void setDao(BedManagementDao dao) {
		this.bedManagementDao = dao;
	}
	
	public void setLocationService(LocationService locationService) {
		this.locationService = locationService;
	}
	
	@Override
	@Transactional(readOnly = true)
	public List<AdmissionLocation> getAdmissionLocations() {
		LocationTag admissionLocationTag = locationService
		        .getLocationTagByName(BedManagementApiConstants.LOCATION_TAG_SUPPORTS_ADMISSION);
		List<Location> locations = locationService.getLocationsByTag(admissionLocationTag);
		return bedManagementDao.getAdmissionLocations(locations);
	}
	
	@Override
	@Transactional(readOnly = true)
	public List<BedLocationMapping> getBedLocationMappingsByLocation(Location location) {
		return bedManagementDao.getBedLocationMappingsByLocation(location);
	}
	
	@Override
	@Transactional(readOnly = true)
	public AdmissionLocation getAdmissionLocationByLocation(Location location) {
		return bedManagementDao.getAdmissionLocationForLocation(location);
	}
	
	@Override
	@Transactional
	public AdmissionLocation saveAdmissionLocation(AdmissionLocation admissionLocation) {
		Location location = admissionLocation.getWard();
		locationService.saveLocation(location);
		admissionLocation = bedManagementDao.getAdmissionLocationForLocation(location);
		return admissionLocation;
	}
	
	@Override
	@Transactional
	public AdmissionLocation setBedLayoutForAdmissionLocation(AdmissionLocation admissionLocation, Integer row,
	        Integer column) {
		Location location = admissionLocation.getWard();
		for (int i = 1; i <= row; i++) {
			for (int j = 1; j <= column; j++) {
				BedLocationMapping bedLocationMapping = bedManagementDao
				        .getBedLocationMappingByLocationAndRowAndColumn(location, i, j);
				if (bedLocationMapping == null) {
					bedLocationMapping = new BedLocationMapping();
					bedLocationMapping.setLocation(location);
					bedLocationMapping.setRow(i);
					bedLocationMapping.setColumn(j);
					bedManagementDao.saveBedLocationMapping(bedLocationMapping);
				}
			}
		}
		
		List<BedLocationMapping> bedLocationMappings = bedManagementDao
		        .getBedLocationMappingsByLocation(admissionLocation.getWard());
		for (BedLocationMapping bedlocationMapping : bedLocationMappings) {
			if (bedlocationMapping.getRow() > row || bedlocationMapping.getColumn() > column) {
				if (bedlocationMapping.getBed() == null) {
					bedManagementDao.deleteBedLocationMapping(bedlocationMapping);
				} else {
					throw new APIException("Cannot downsize bed layout with existing bed in the way at row "
					        + bedlocationMapping.getRow() + " and column " + bedlocationMapping.getColumn());
				}
			}
		}
		
		admissionLocation = bedManagementDao.getAdmissionLocationForLocation(location);
		return admissionLocation;
	}
	
	@Override
	@Transactional
	public BedDetails assignPatientToBed(Patient patient, Encounter encounter, String bedId) {
		if (patient == null || patient.getPatientId() == null || encounter == null || encounter.getEncounterDatetime() == null) {
			throw new APIException("Patient and encounter with encounter datetime are required for bed assignment");
		}
		int targetBedId = Integer.parseInt(bedId);
		bedManagementDao.lockPatient(patient);
		Bed currentBed = bedManagementDao.getBedByPatient(patient);
		List<Integer> bedIdsToLock = new ArrayList<>();
		bedIdsToLock.add(targetBedId);
		if (currentBed != null && !Integer.valueOf(targetBedId).equals(currentBed.getId())) {
			bedIdsToLock.add(currentBed.getId());
		}
		bedIdsToLock.sort(Integer::compareTo);
		List<Bed> lockedBeds = bedManagementDao.getBedsByIdsForUpdate(bedIdsToLock);
		Bed targetBed = findBedById(lockedBeds, targetBedId);
		if (targetBed == null) {
			throw new APIException("Bed does not exist: " + targetBedId);
		}

		List<BedPatientAssignment> targetAssignments = bedManagementDao
		        .getCurrentAssignmentsByBedForUpdate(targetBed);
		boolean alreadyAssignedToPatient = false;
		for (BedPatientAssignment assignment : targetAssignments) {
			if (!assignment.getPatient().equals(patient)) {
				throw new BedOccupiedException(targetBed);
			}
			alreadyAssignedToPatient = true;
		}
		if (alreadyAssignedToPatient) {
			if (targetAssignments.size() > 1) {
				throw new APIException("Bed has multiple active assignments: " + targetBedId);
			}
			if (!BedStatus.OCCUPIED.toString().equals(targetBed.getStatus())) {
				targetBed.setStatus(BedStatus.OCCUPIED.toString());
				bedManagementDao.saveBed(targetBed);
			}
			return getBedDetails(targetBed);
		}
		if (BedStatus.OCCUPIED.toString().equals(targetBed.getStatus())) {
			throw new BedOccupiedException(targetBed);
		}

		Bed lockedCurrentBed = currentBed == null ? null : findBedById(lockedBeds, currentBed.getId());
		List<BedPatientAssignment> currentBedAssignments = lockedCurrentBed == null ? Collections.emptyList()
		        : bedManagementDao.getCurrentAssignmentsByBedForUpdate(lockedCurrentBed);
		Date transitionTime = new Date();
		BedDetails prev = unassignBed(lockedCurrentBed, patient, transitionTime, currentBedAssignments);
		
		BedPatientAssignment bedPatientAssignment = new BedPatientAssignment();
		bedPatientAssignment.setPatient(patient);
		bedPatientAssignment.setEncounter(encounter);
		bedPatientAssignment.setBed(targetBed);
		bedPatientAssignment.setStartDatetime(transitionTime);
		snapshotAssignmentContext(bedPatientAssignment, targetBed);
		bedManagementDao.saveBedPatientAssignment(bedPatientAssignment);
		
		targetBed.setStatus(BedStatus.OCCUPIED.toString());
		targetBed = bedManagementDao.saveBed(targetBed);
		
		BedDetails current = getBedDetails(targetBed);
		BedPatientAssignment prevAssignment = (prev != null) ? prev.getLastAssignment() : null;
		current.setLastAssignment(prevAssignment);
		return current;
	}
	
	@Override
	@Transactional(readOnly = true)
	public Bed getBedById(int id) {
		return bedManagementDao.getBedById(id);
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedDetails getBedAssignmentDetailsByPatient(Patient patient) {
		Bed bed = bedManagementDao.getBedByPatient(patient);
		return getBedDetails(bed);
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedDetails getBedDetailsById(String id) {
		Bed bed = bedManagementDao.getBedById(Integer.parseInt(id));
		return getBedDetails(bed);
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedDetails getBedDetailsByUuid(String uuid) {
		Bed bed = bedManagementDao.getBedByUuid(uuid);
		return getBedDetails(bed);
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedPatientAssignment getBedPatientAssignmentByUuid(String uuid) {
		return bedManagementDao.getBedPatientAssignmentByUuid(uuid);
	}
	
	@Override
	public List<BedPatientAssignment> getBedPatientAssignmentByPatient(String patientUuid, boolean includeEnded) {
		return bedManagementDao.getBedPatientAssignmentByPatient(patientUuid, includeEnded);
	}
	
	@Override
	@Transactional(readOnly = true)
	public List<BedPatientAssignment> getBedPatientAssignmentByEncounter(String encounterUuid, boolean includeEnded) {
		return bedManagementDao.getBedPatientAssignmentByEncounter(encounterUuid, includeEnded);
	}
	
	@Override
	@Transactional(readOnly = true)
	public List<BedPatientAssignment> getBedPatientAssignmentByVisit(String visitUuid, boolean includeEnded) {
		return bedManagementDao.getBedPatientAssignmentByVisit(visitUuid, includeEnded);
	}
	
	@Override
	@Transactional
	public BedDetails unAssignPatientFromBed(Patient patient) {
		if (patient == null || patient.getPatientId() == null) {
			throw new APIException("Patient is required for bed unassignment");
		}
		bedManagementDao.lockPatient(patient);
		Bed bed = bedManagementDao.getBedByPatient(patient);
		if (bed != null) {
			bed = findBedById(bedManagementDao.getBedsByIdsForUpdate(java.util.Collections.singletonList(bed.getId())),
			    bed.getId());
		}
		List<BedPatientAssignment> currentAssignments = bed == null ? Collections.emptyList()
		        : bedManagementDao.getCurrentAssignmentsByBedForUpdate(bed);
		return unassignBed(bed, patient, new Date(), currentAssignments);
	}
	
	private BedDetails unassignBed(Bed bed, Patient patient, Date bedAssignmentEndDatetime,
	        List<BedPatientAssignment> currentAssignments) {
		BedPatientAssignment endedAssignment = null;
		if (bed != null) {
			BedStatus finalStatus = BedStatus.AVAILABLE;
			for (BedPatientAssignment assignment : currentAssignments) {
				if (assignment.getPatient().equals(patient)) {
					assignment.setEndDatetime(bedAssignmentEndDatetime);
					endedAssignment = bedManagementDao.saveBedPatientAssignment(assignment);
				} else {
					finalStatus = BedStatus.OCCUPIED;
				}
			}
			bed.setStatus(finalStatus.toString());
			bedManagementDao.saveBed(bed);
		}
		BedDetails bedDetails = getBedDetails(bed);
		if (bedDetails != null) {
			bedDetails.setLastAssignment(endedAssignment);
		}
		return bedDetails;
	}
	
	@Override
	@Transactional
	public List<BedDetails> unAssignBedsInEndedVisit(Visit visit) {
		if (visit == null || visit.getId() == null || visit.getStopDatetime() == null) {
			throw new APIException("Visit does not exist or has not ended");
		}
		Patient patient = visit.getPatient();
		bedManagementDao.lockPatient(patient);
		List<BedPatientAssignment> bedassignments = bedManagementDao.getBedPatientAssignmentByVisit(visit.getUuid(), false);
		if (!bedassignments.isEmpty()) {
			Context.requirePrivilege("Assign Beds");
		}
		List<Integer> bedIds = new ArrayList<>();
		for (BedPatientAssignment assignment : bedassignments) {
			if (!bedIds.contains(assignment.getBed().getId())) {
				bedIds.add(assignment.getBed().getId());
			}
		}
		bedIds.sort(Integer::compareTo);
		List<Bed> lockedBeds = bedManagementDao.getBedsByIdsForUpdate(bedIds);
		Map<Integer, List<BedPatientAssignment>> assignmentsByBed = new LinkedHashMap<>();
		for (Bed bed : lockedBeds) {
			assignmentsByBed.put(bed.getId(), bedManagementDao.getCurrentAssignmentsByBedForUpdate(bed));
		}
		Date transitionTime = new Date();
		List<BedDetails> unassignedBeds = new ArrayList<>();
		for (Bed bed : lockedBeds) {
			BedDetails unassignedBed = unassignBed(bed, patient, transitionTime, assignmentsByBed.get(bed.getId()));
			log.debug("Unassigned bed " + unassignedBed);
			unassignedBeds.add(unassignedBed);
		}
		return unassignedBeds;
	}
	
	@Override
	@Transactional
	public BedPatientAssignment saveBedPatientAssignment(BedPatientAssignment bpa) {
		return bedManagementDao.saveBedPatientAssignment(bpa);
	}

	@Override
	@Transactional
	public BedPatientAssignment correctBedPatientAssignment(String uuid, Date startDatetime, Date endDatetime,
	        String correctionReason) {
		if (StringUtils.isBlank(uuid) || startDatetime == null || StringUtils.isBlank(correctionReason)) {
			throw new APIException("Assignment, startDatetime and correctionReason are required");
		}
		if (endDatetime != null && endDatetime.before(startDatetime)) {
			throw new APIException("Bed assignment endDatetime cannot be before startDatetime");
		}

		BedPatientAssignment observed = bedManagementDao.getBedPatientAssignmentByUuid(uuid);
		if (observed == null || observed.getVoided()) {
			throw new APIException("Bed patient assignment does not exist: " + uuid);
		}
		if (observed.getEncounter() == null || observed.getEncounter().getVisit() == null) {
			throw new APIException("Bed patient assignment is not correlated to a visit: " + uuid);
		}

		Patient patient = observed.getPatient();
		String visitUuid = observed.getEncounter().getVisit().getUuid();
		bedManagementDao.lockPatient(patient);
		List<BedPatientAssignment> observedVisitAssignments = bedManagementDao
		        .getBedPatientAssignmentByVisit(visitUuid, true);
		List<Integer> bedIds = new ArrayList<>();
		for (BedPatientAssignment assignment : observedVisitAssignments) {
			if (!bedIds.contains(assignment.getBed().getId())) {
				bedIds.add(assignment.getBed().getId());
			}
		}
		bedIds.sort(Integer::compareTo);
		List<Bed> lockedBeds = bedManagementDao.getBedsByIdsForUpdate(bedIds);
		List<BedPatientAssignment> visitAssignments = bedManagementDao
		        .getBedPatientAssignmentsByVisitForUpdate(visitUuid);
		BedPatientAssignment assignment = findAssignmentByUuid(visitAssignments, uuid);
		if (assignment == null) {
			throw new APIException("Bed patient assignment does not exist: " + uuid);
		}
		if (assignment.getEndDatetime() != null && endDatetime == null) {
			throw new APIException("A closed bed assignment cannot be reopened");
		}
		for (BedPatientAssignment other : visitAssignments) {
			if (!other.getUuid().equals(uuid)
			        && intervalsOverlap(startDatetime, endDatetime, other.getStartDatetime(), other.getEndDatetime())) {
				throw new APIException("Bed assignment overlaps another interval in the same visit");
			}
		}

		Date previousStart = assignment.getStartDatetime();
		Date previousEnd = assignment.getEndDatetime();
		assignment.setStartDatetime(startDatetime);
		assignment.setEndDatetime(endDatetime);
		assignment.setChangedBy(Context.getAuthenticatedUser());
		assignment.setDateChanged(new Date());
		BedPatientAssignment corrected = bedManagementDao.saveBedPatientAssignment(assignment);
		if (previousEnd == null && endDatetime != null) {
			Bed bed = findBedById(lockedBeds, assignment.getBed().getId());
			List<BedPatientAssignment> currentAssignments = bedManagementDao.getCurrentAssignmentsByBedForUpdate(bed);
			BedStatus status = BedStatus.AVAILABLE;
			for (BedPatientAssignment current : currentAssignments) {
				if (!uuid.equals(current.getUuid())) {
					status = BedStatus.OCCUPIED;
					break;
				}
			}
			bed.setStatus(status.toString());
			bedManagementDao.saveBed(bed);
		}
		log.info("Corrected bed assignment " + uuid + " from [" + previousStart + ", " + previousEnd + "] to ["
		        + startDatetime + ", " + endDatetime + "] by " + Context.getAuthenticatedUser().getUuid() + ": "
		        + correctionReason);
		return corrected;
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedDetails getLatestBedDetailsByVisit(String visitUuid) {
		Bed bed = bedManagementDao.getLatestBedByVisit(visitUuid);
		return getBedDetails(bed);
	}
	
	@Override
	@Transactional(readOnly = true)
	public List<BedTag> getAllBedTags() {
		return bedManagementDao.getAllBedTags();
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedLocationMapping getBedLocationMappingByBedId(Integer bedId) {
		Bed bed = bedManagementDao.getBedById(bedId);
		return bedManagementDao.getBedLocationMappingByBed(bed);
	}
	
	@Override
	@Transactional(readOnly = true)
	public List<Bed> getBeds(Integer limit, Integer offset) {
		return bedManagementDao.getBeds(null, null, null, limit, offset);
	}
	
	@Override
	@Transactional(readOnly = true)
	public List<Bed> getBeds(String locationUuid, String bedTypeName, BedStatus status, Integer limit, Integer offset) {
		Location location = locationUuid != null ? locationService.getLocationByUuid(locationUuid) : null;
		BedType bedType = null;
		if (bedTypeName != null) {
			List<BedType> bedTypes = bedManagementDao.getBedTypes(bedTypeName, 1, 0);
			if (bedTypes.size() == 0)
				throw new APIException("Invalid bed type name");
			bedType = bedTypes.get(0);
		}
		
		return bedManagementDao.getBeds(location, bedType, status, limit, offset);
	}
	
	@Override
	@Transactional(readOnly = true)
	public Bed getBedByUuid(String uuid) {
		return bedManagementDao.getBedByUuid(uuid);
	}
	
	@Override
	@Transactional
	public void deleteBed(Bed bed, String reason) throws BedOccupiedException {
		if (BedStatus.OCCUPIED.toString().equals(bed.getStatus())) {
			throw new BedOccupiedException(bed);
		}
		BedLocationMapping bedLocationMapping = bedManagementDao.getBedLocationMappingByBed(bed);
		if (bedLocationMapping != null) {
			bedManagementDao.deleteBedLocationMapping(bedLocationMapping);
		}
		
		bed.setVoided(true);
		bed.setDateVoided(new Date());
		bed.setVoidReason(reason);
		bed.setVoidedBy(Context.getAuthenticatedUser());
		bedManagementDao.saveBed(bed);
	}
	
	@Override
	@Transactional
	public Bed saveBed(Bed bed) {
		return bedManagementDao.saveBed(bed);
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedTag getBedTagByName(String name) {
		return bedManagementDao.getBedTagByName(name);
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedTag getBedTagByUuid(String uuid) {
		return bedManagementDao.getBedTagByUuid(uuid);
	}
	
	@Override
	@Transactional(readOnly = true)
	public List<BedTag> getBedTags(String name, Integer limit, Integer offset) {
		return bedManagementDao.getBedTags(name, limit, offset);
	}
	
	@Override
	@Transactional
	public BedTag saveBedTag(BedTag bedTag) {
		return bedManagementDao.saveBedTag(bedTag);
	}
	
	@Override
	@Transactional
	public void deleteBedTag(BedTag bedTag, String reason) {
		bedTag.setVoided(true);
		bedTag.setVoidReason(reason);
		bedTag.setVoidedBy(Context.getAuthenticatedUser());
		bedManagementDao.saveBedTag(bedTag);
	}
	
	@Override
	@Transactional
	public BedLocationMapping saveBedLocationMapping(BedLocationMapping bedLocationMapping) {
		Location location = bedLocationMapping.getLocation();
		validateRoomLocation(location, bedLocationMapping.getRoom());
		BedLocationMapping existingBedLocationMapping = bedManagementDao.getBedLocationMappingByLocationAndRowAndColumn(
		    location, bedLocationMapping.getRow(), bedLocationMapping.getColumn());
		
		if (existingBedLocationMapping != null && existingBedLocationMapping.getBed() == null) {
			existingBedLocationMapping.setBed(bedLocationMapping.getBed());
			if (bedLocationMapping.getRoom() != null) {
				existingBedLocationMapping.setRoom(bedLocationMapping.getRoom());
			}
			bedLocationMapping = existingBedLocationMapping;
		} else if (existingBedLocationMapping != null && existingBedLocationMapping.getBed() != null
		        && !existingBedLocationMapping.getBed().getId().equals(bedLocationMapping.getBed().getId())) {
			throw new APIException("Already bed assign to give row & column");
		}
		
		return bedManagementDao.saveBedLocationMapping(bedLocationMapping);
	}

	private void validateRoomLocation(Location ward, Location room) {
		if (room == null) {
			return;
		}
		if (ward == null || Boolean.TRUE.equals(room.getRetired())) {
			throw new APIException("Bed room must be an active descendant of its admission ward");
		}
		Location ancestor = room.getParentLocation();
		while (ancestor != null) {
			if (ward.equals(ancestor)) {
				return;
			}
			ancestor = ancestor.getParentLocation();
		}
		throw new APIException("Bed room must be an active descendant of its admission ward");
	}
	
	@Override
	@Transactional(readOnly = true)
	public List<BedType> getBedTypes(String name, Integer limit, Integer offset) {
		return bedManagementDao.getBedTypes(name, limit, offset);
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedLocationMapping getBedLocationMappingByLocationUuidAndRowColumn(String locationUuid, Integer row,
	        Integer column) {
		Location location = locationService.getLocationByUuid(locationUuid);
		return bedManagementDao.getBedLocationMappingByLocationAndRowAndColumn(location, row, column);
	}
	
	@Override
	@Transactional(readOnly = true)
	public BedType getBedTypeByUuid(String uuid) {
		return bedManagementDao.getBedTypeByUuid(uuid);
	}
	
	@Override
	@Transactional
	public BedType saveBedType(BedType bedType) {
		if (bedType.getRetired()) {
			return getBedManagementService().retireBedType(bedType, bedType.getRetireReason());
		}
		return bedManagementDao.saveBedType(bedType);
	}
	
	@Override
	@Transactional
	public void deleteBedType(BedType bedType) {
		bedManagementDao.deleteBedType(bedType);
	}
	
	@Override
	@Transactional
	public BedType retireBedType(BedType bedType, String retireReason) {
		if (StringUtils.isBlank(retireReason)) {
			throw new APIException("BedType.retiring.reason.required", (Object[]) null);
		}
		bedType.setRetired(true);
		bedType.setRetireReason(retireReason);
		bedType.setRetiredBy(Context.getAuthenticatedUser());
		bedType.setDateRetired(new Date());
		return bedManagementDao.saveBedType(bedType);
	}
	
	@Override
	@Transactional
	public void deleteBedPatientAssignment(BedPatientAssignment bpa, String reason) {
		
		bpa.setVoided(true);
		bpa.setDateVoided(new Date());
		bpa.setVoidReason(reason);
		bpa.setVoidedBy(Context.getAuthenticatedUser());
		bedManagementDao.saveBedPatientAssignment(bpa);
	}
	
	private BedDetails getBedDetails(Bed bed) {
		if (bed == null) {
			return null;
		}
		List<BedPatientAssignment> currentAssignments = bedManagementDao.getCurrentAssignmentsByBed(bed);
		Location location = bedManagementDao.getWardForBed(bed);
		BedDetails bedDetails = new BedDetails();
		bedDetails.setBed(bed);
		bedDetails.setBedNumber(bed.getBedNumber());
		List<Patient> patients = new ArrayList<>();
		for (BedPatientAssignment assignment : currentAssignments) {
			patients.add(assignment.getPatient());
		}
		bedDetails.setPatients(patients);
		bedDetails.setCurrentAssignments(currentAssignments);
		bedDetails.setPhysicalLocation(location);
		bedDetails.setBedType(bed.getBedType());
		return bedDetails;
	}

	private Bed findBedById(List<Bed> beds, Integer bedId) {
		for (Bed bed : beds) {
			if (bedId.equals(bed.getId())) {
				return bed;
			}
		}
		return null;
	}

	private BedPatientAssignment findAssignmentByUuid(List<BedPatientAssignment> assignments, String uuid) {
		for (BedPatientAssignment assignment : assignments) {
			if (uuid.equals(assignment.getUuid())) {
				return assignment;
			}
		}
		return null;
	}

	private boolean intervalsOverlap(Date firstStart, Date firstEnd, Date secondStart, Date secondEnd) {
		return (secondEnd == null || firstStart.before(secondEnd))
		        && (firstEnd == null || secondStart.before(firstEnd));
	}

	private void snapshotAssignmentContext(BedPatientAssignment assignment, Bed bed) {
		assignment.setBedUuidSnapshot(bed.getUuid());
		assignment.setBedTypeUuidSnapshot(bed.getBedType() == null ? null : bed.getBedType().getUuid());
		BedLocationMapping mapping = bedManagementDao.getBedLocationMappingByBed(bed);
		assignment.setWardLocationUuidSnapshot(
		    mapping == null || mapping.getLocation() == null ? null : mapping.getLocation().getUuid());
		assignment
		        .setRoomLocationUuidSnapshot(mapping == null || mapping.getRoom() == null ? null : mapping.getRoom().getUuid());
	}
	
	protected BedManagementService getBedManagementService() {
		return Context.getService(BedManagementService.class);
	}
}
