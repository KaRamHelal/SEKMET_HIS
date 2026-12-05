package org.openmrs.module.appointments.web.contract;

import org.codehaus.jackson.annotate.JsonIgnoreProperties;

import java.util.ArrayList;
import java.util.List;

@JsonIgnoreProperties(ignoreUnknown = true)
public class AppointmentProviderSubstitutionRequest {

    private List<String> appointmentUuids = new ArrayList<>();
    private String sourceProviderUuid;
    private String replacementProviderUuid;
    private String reason;

    public List<String> getAppointmentUuids() {
        return appointmentUuids;
    }

    public void setAppointmentUuids(List<String> appointmentUuids) {
        this.appointmentUuids = appointmentUuids;
    }

    public String getSourceProviderUuid() {
        return sourceProviderUuid;
    }

    public void setSourceProviderUuid(String sourceProviderUuid) {
        this.sourceProviderUuid = sourceProviderUuid;
    }

    public String getReplacementProviderUuid() {
        return replacementProviderUuid;
    }

    public void setReplacementProviderUuid(String replacementProviderUuid) {
        this.replacementProviderUuid = replacementProviderUuid;
    }

    public String getReason() {
        return reason;
    }

    public void setReason(String reason) {
        this.reason = reason;
    }
}
