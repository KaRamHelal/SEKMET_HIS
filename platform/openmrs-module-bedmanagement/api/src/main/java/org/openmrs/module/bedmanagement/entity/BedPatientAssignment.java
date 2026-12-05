package org.openmrs.module.bedmanagement.entity;

import org.openmrs.BaseOpenmrsData;
import org.openmrs.Encounter;
import org.openmrs.Patient;

import java.util.Date;

public class BedPatientAssignment extends BaseOpenmrsData {
	
	private Integer id;

	private Integer revision;
	
	private Bed bed;
	
	private Patient patient;
	
	private Date startDatetime;
	
	private Date endDatetime;
	
	private Encounter encounter;

	private String bedUuidSnapshot;

	private String bedTypeUuidSnapshot;

	private String wardLocationUuidSnapshot;

	private String roomLocationUuidSnapshot;
	
	public Integer getId() {
		return id;
	}
	
	public void setId(Integer id) {
		this.id = id;
	}

	public Integer getRevision() {
		return revision;
	}

	public void setRevision(Integer revision) {
		this.revision = revision;
	}
	
	public Bed getBed() {
		return bed;
	}
	
	public void setBed(Bed bed) {
		this.bed = bed;
	}
	
	public Patient getPatient() {
		return patient;
	}
	
	public void setPatient(Patient patient) {
		this.patient = patient;
	}
	
	public Date getStartDatetime() {
		return startDatetime;
	}
	
	public void setStartDatetime(Date startDatetime) {
		this.startDatetime = startDatetime;
	}
	
	public Date getEndDatetime() {
		return endDatetime;
	}
	
	public void setEndDatetime(Date endDatetime) {
		this.endDatetime = endDatetime;
	}
	
	public Encounter getEncounter() {
		return encounter;
	}
	
	public void setEncounter(Encounter encounter) {
		this.encounter = encounter;
	}

	public String getBedUuidSnapshot() {
		return bedUuidSnapshot;
	}

	public void setBedUuidSnapshot(String bedUuidSnapshot) {
		this.bedUuidSnapshot = bedUuidSnapshot;
	}

	public String getBedTypeUuidSnapshot() {
		return bedTypeUuidSnapshot;
	}

	public void setBedTypeUuidSnapshot(String bedTypeUuidSnapshot) {
		this.bedTypeUuidSnapshot = bedTypeUuidSnapshot;
	}

	public String getWardLocationUuidSnapshot() {
		return wardLocationUuidSnapshot;
	}

	public void setWardLocationUuidSnapshot(String wardLocationUuidSnapshot) {
		this.wardLocationUuidSnapshot = wardLocationUuidSnapshot;
	}

	public String getRoomLocationUuidSnapshot() {
		return roomLocationUuidSnapshot;
	}

	public void setRoomLocationUuidSnapshot(String roomLocationUuidSnapshot) {
		this.roomLocationUuidSnapshot = roomLocationUuidSnapshot;
	}
}
