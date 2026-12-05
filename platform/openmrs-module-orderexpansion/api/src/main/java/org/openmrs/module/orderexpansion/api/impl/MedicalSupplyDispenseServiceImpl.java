package org.openmrs.module.orderexpansion.api.impl;

import javax.transaction.Transactional;

import java.math.BigDecimal;
import java.util.List;
import java.util.Objects;
import java.util.Optional;

import org.openmrs.Order;
import org.openmrs.module.orderexpansion.api.MedicalSupplyDispenseService;
import org.openmrs.module.orderexpansion.api.dao.MedicalSupplyDispenseDao;
import org.openmrs.module.orderexpansion.api.model.MedicalSupplyDispense;
import org.openmrs.module.orderexpansion.api.model.MedicalSupplyDispense.MedicalSupplyStatus;
import org.openmrs.module.orderexpansion.api.model.MedicalSupplyOrder;

@Transactional
public class MedicalSupplyDispenseServiceImpl implements MedicalSupplyDispenseService {
	
	private MedicalSupplyDispenseDao medicalSupplyDispenseDao;
	
	public void setMedicalSupplyDispenseDao(MedicalSupplyDispenseDao medicalSupplyDispenseDao) {
		this.medicalSupplyDispenseDao = medicalSupplyDispenseDao;
	}
	
	@Override
	public Optional<MedicalSupplyDispense> getMedicalSupplyDispenseByUuid(String uuid) {
		return medicalSupplyDispenseDao.getMedicalSupplyDispenseByUuid(uuid);
	}
	
	@Override
	public List<MedicalSupplyDispense> getMedicalSupplyDispensesByMedicalSupplyOrderUuid(String uuid) {
		return medicalSupplyDispenseDao.getMedicalSupplyDispensesByMedicalSupplyOrderUuid(uuid);
	}
	
	@Override
	public MedicalSupplyDispense saveOrUpdate(MedicalSupplyDispense medicalSupplyDispense) {
		validate(medicalSupplyDispense);
		return medicalSupplyDispenseDao.saveOrUpdate(medicalSupplyDispense);
	}
	
	private void validate(MedicalSupplyDispense dispense) {
		if (dispense.getPatient() == null || dispense.getEncounter() == null || dispense.getMedicalSupplyOrder() == null
		        || dispense.getConcept() == null || dispense.getQuantityUnits() == null || dispense.getStatus() == null
		        || dispense.getLocation() == null || dispense.getDispenser() == null
		        || dispense.getDateDispensed() == null) {
			throw new IllegalArgumentException("MedicalSupplyDispense requires complete clinical references");
		}
		if (dispense.getQuantity() == null || !Double.isFinite(dispense.getQuantity()) || dispense.getQuantity() < 0) {
			throw new IllegalArgumentException("MedicalSupplyDispense quantity must be a finite non-negative number");
		}
		
		Order order = dispense.getMedicalSupplyOrder();
		if (!(order instanceof MedicalSupplyOrder)) {
			throw new IllegalArgumentException("MedicalSupplyDispense must reference a MedicalSupplyOrder");
		}
		MedicalSupplyOrder medicalSupplyOrder = (MedicalSupplyOrder) order;
		if (medicalSupplyOrder.getUuid() == null || medicalSupplyOrder.getPatient() == null
		        || medicalSupplyOrder.getEncounter() == null || medicalSupplyOrder.getConcept() == null
		        || medicalSupplyOrder.getQuantityUnits() == null || medicalSupplyOrder.getQuantity() == null
		        || !Double.isFinite(medicalSupplyOrder.getQuantity()) || medicalSupplyOrder.getQuantity() < 0) {
			throw new IllegalArgumentException("MedicalSupplyOrder is missing canonical fulfillment data");
		}
		if (!sameUuid(dispense.getPatient().getUuid(), medicalSupplyOrder.getPatient().getUuid())
		        || !sameUuid(dispense.getEncounter().getUuid(), medicalSupplyOrder.getEncounter().getUuid())
		        || !sameUuid(dispense.getConcept().getUuid(), medicalSupplyOrder.getConcept().getUuid())
		        || !sameUuid(dispense.getQuantityUnits().getUuid(), medicalSupplyOrder.getQuantityUnits().getUuid())) {
			throw new IllegalArgumentException("MedicalSupplyDispense references do not match its MedicalSupplyOrder");
		}
		
		BigDecimal desiredTotal = desiredQuantity(dispense);
		for (MedicalSupplyDispense existing : medicalSupplyDispenseDao
		        .getMedicalSupplyDispensesByMedicalSupplyOrderUuid(medicalSupplyOrder.getUuid())) {
			if (samePersistentFact(dispense, existing)) {
				continue;
			}
			desiredTotal = desiredTotal.add(desiredQuantity(existing));
		}
		if (desiredTotal.compareTo(BigDecimal.valueOf(medicalSupplyOrder.getQuantity())) > 0) {
			throw new IllegalArgumentException("MedicalSupplyDispense total exceeds the MedicalSupplyOrder quantity");
		}
	}
	
	private static boolean sameUuid(String left, String right) {
		return left != null && left.equals(right);
	}
	
	private static boolean samePersistentFact(MedicalSupplyDispense left, MedicalSupplyDispense right) {
		return (left.getId() != null && Objects.equals(left.getId(), right.getId()))
		        || (left.getUuid() != null && left.getUuid().equals(right.getUuid()));
	}
	
	private static BigDecimal desiredQuantity(MedicalSupplyDispense dispense) {
		if (dispense.getQuantity() == null || !Double.isFinite(dispense.getQuantity()) || dispense.getQuantity() < 0
		        || dispense.getStatus() == null) {
			throw new IllegalArgumentException("Stored MedicalSupplyDispense state is invalid");
		}
		return dispense.getStatus() == MedicalSupplyStatus.COMPLETED || dispense.getStatus() == MedicalSupplyStatus.STOPPED
		        ? BigDecimal.valueOf(dispense.getQuantity())
		        : BigDecimal.ZERO;
	}
	
}
