package org.openmrs.module.orderexpansion.api;

import java.util.List;
import java.util.Optional;

import org.openmrs.annotation.Authorized;
import org.openmrs.module.orderexpansion.api.model.ConsultationOrderContext;
import org.openmrs.util.PrivilegeConstants;
import org.springframework.lang.NonNull;

public interface ConsultationOrderService {
	
	@Authorized({ PrivilegeConstants.ADD_ORDERS, PrivilegeConstants.GET_ORDERS })
	ConsultationOrderContext ensureForQueueEntry(@NonNull String queueEntryUuid);
	
	/**
	 * Creates or reuses the Consultation ServiceRequest when the queue entry's service is a billable
	 * consultation service; returns empty (and creates nothing) for any other queue service.
	 */
	@Authorized({ PrivilegeConstants.ADD_ORDERS, PrivilegeConstants.GET_ORDERS })
	Optional<ConsultationOrderContext> ensureIfBillable(@NonNull String queueEntryUuid);

	@Authorized(PrivilegeConstants.GET_ORDERS)
	ConsultationOrderContext getByOrderUuid(@NonNull String orderUuid);

	/** Every active Consultation ServiceRequest whose queue entry is still open. */
	@Authorized(PrivilegeConstants.GET_ORDERS)
	List<ConsultationOrderContext> getActiveForPatient(@NonNull String patientUuid);
}
