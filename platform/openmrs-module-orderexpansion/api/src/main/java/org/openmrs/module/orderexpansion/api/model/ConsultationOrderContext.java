package org.openmrs.module.orderexpansion.api.model;

public class ConsultationOrderContext {
	
	private final String serviceRequestUuid;
	
	private final String queueEntryUuid;
	
	private final String patientUuid;
	
	private final String visitUuid;
	
	private final String orderableUuid;
	
	private final String display;
	
	public ConsultationOrderContext(String serviceRequestUuid, String queueEntryUuid, String patientUuid, String visitUuid,
	    String orderableUuid, String display) {
		this.serviceRequestUuid = serviceRequestUuid;
		this.queueEntryUuid = queueEntryUuid;
		this.patientUuid = patientUuid;
		this.visitUuid = visitUuid;
		this.orderableUuid = orderableUuid;
		this.display = display;
	}
	
	public String getServiceRequestUuid() {
		return serviceRequestUuid;
	}
	
	public String getQueueEntryUuid() {
		return queueEntryUuid;
	}
	
	public String getPatientUuid() {
		return patientUuid;
	}
	
	public String getVisitUuid() {
		return visitUuid;
	}
	
	public String getOrderableUuid() {
		return orderableUuid;
	}
	
	public String getDisplay() {
		return display;
	}
}
