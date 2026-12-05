package org.openmrs.module.orderexpansion.api;

import java.util.List;
import java.util.Optional;

import org.openmrs.annotation.Authorized;
import org.openmrs.module.orderexpansion.api.model.MedicalSupplyDispense;
import org.openmrs.util.PrivilegeConstants;
import org.springframework.lang.NonNull;

public interface MedicalSupplyDispenseService {
	
	@Authorized(PrivilegeConstants.GET_MEDICATION_DISPENSE)
	Optional<MedicalSupplyDispense> getMedicalSupplyDispenseByUuid(@NonNull String uuid);
	
	@Authorized(PrivilegeConstants.GET_MEDICATION_DISPENSE)
	List<MedicalSupplyDispense> getMedicalSupplyDispensesByMedicalSupplyOrderUuid(@NonNull String uuid);
	
	@Authorized(PrivilegeConstants.EDIT_MEDICATION_DISPENSE)
	MedicalSupplyDispense saveOrUpdate(@NonNull MedicalSupplyDispense medicalSupplyDispense);
	
}
