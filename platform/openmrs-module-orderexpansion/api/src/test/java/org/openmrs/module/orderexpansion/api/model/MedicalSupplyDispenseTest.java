package org.openmrs.module.orderexpansion.api.model;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertThrows;

import javax.persistence.Column;
import javax.persistence.Version;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.Collections;
import java.util.Date;
import java.util.List;
import java.util.Optional;

import org.junit.Test;
import org.openmrs.Concept;
import org.openmrs.Encounter;
import org.openmrs.Location;
import org.openmrs.Patient;
import org.openmrs.User;
import org.openmrs.annotation.Authorized;
import org.openmrs.module.orderexpansion.api.MedicalSupplyDispenseService;
import org.openmrs.module.orderexpansion.api.dao.MedicalSupplyDispenseDao;
import org.openmrs.module.orderexpansion.api.impl.MedicalSupplyDispenseServiceImpl;
import org.openmrs.module.orderexpansion.api.model.MedicalSupplyDispense.MedicalSupplyStatus;
import org.openmrs.util.PrivilegeConstants;

public class MedicalSupplyDispenseTest {
	
	@Test
	public void shouldExposeThePersistedRevisionAsTheHibernateVersion() throws Exception {
		Field revision = MedicalSupplyDispense.class.getDeclaredField("revision");
		
		assertNotNull(revision.getAnnotation(Version.class));
		assertEquals("revision", revision.getAnnotation(Column.class).name());
	}
	
	@Test
	public void shouldProtectReadsAndWritesWithNativeMedicationDispensePrivileges() throws Exception {
		Method getByUuid = MedicalSupplyDispenseService.class.getMethod("getMedicalSupplyDispenseByUuid", String.class);
		Method getByOrder = MedicalSupplyDispenseService.class.getMethod("getMedicalSupplyDispensesByMedicalSupplyOrderUuid",
		    String.class);
		Method save = MedicalSupplyDispenseService.class.getMethod("saveOrUpdate", MedicalSupplyDispense.class);
		
		assertArrayEquals(new String[] { PrivilegeConstants.GET_MEDICATION_DISPENSE },
		    getByUuid.getAnnotation(Authorized.class).value());
		assertArrayEquals(new String[] { PrivilegeConstants.GET_MEDICATION_DISPENSE },
		    getByOrder.getAnnotation(Authorized.class).value());
		assertArrayEquals(new String[] { PrivilegeConstants.EDIT_MEDICATION_DISPENSE },
		    save.getAnnotation(Authorized.class).value());
	}
	
	@Test
	public void shouldSaveACompleteFulfillmentWithinTheOrderedQuantity() {
		RecordingDao dao = new RecordingDao();
		MedicalSupplyDispenseServiceImpl service = serviceWith(dao);
		MedicalSupplyDispense dispense = dispenseFor(orderWithQuantity(5), "dispense-uuid", 3,
		    MedicalSupplyStatus.COMPLETED);
		
		assertSame(dispense, service.saveOrUpdate(dispense));
		assertSame(dispense, dao.saved);
	}
	
	@Test
	public void shouldRejectFulfillmentWhoseCumulativeEffectExceedsTheOrder() {
		MedicalSupplyOrder order = orderWithQuantity(5);
		RecordingDao dao = new RecordingDao();
		dao.existing = Collections.singletonList(dispenseFor(order, "existing-uuid", 4, MedicalSupplyStatus.COMPLETED));
		MedicalSupplyDispenseServiceImpl service = serviceWith(dao);
		MedicalSupplyDispense next = dispenseFor(order, "next-uuid", 2, MedicalSupplyStatus.COMPLETED);
		
		IllegalArgumentException error = assertThrows(IllegalArgumentException.class, () -> service.saveOrUpdate(next));
		
		assertEquals("MedicalSupplyDispense total exceeds the MedicalSupplyOrder quantity", error.getMessage());
	}
	
	@Test
	public void shouldReplaceTheSelectedCumulativeFactWhenCorrectingIt() {
		MedicalSupplyOrder order = orderWithQuantity(3);
		RecordingDao dao = new RecordingDao();
		dao.existing = Collections.singletonList(dispenseFor(order, "dispense-uuid", 3, MedicalSupplyStatus.COMPLETED));
		MedicalSupplyDispenseServiceImpl service = serviceWith(dao);
		MedicalSupplyDispense correction = dispenseFor(order, "dispense-uuid", 2, MedicalSupplyStatus.COMPLETED);
		
		assertSame(correction, service.saveOrUpdate(correction));
	}
	
	@Test
	public void shouldRejectMismatchedOrInvalidClinicalFacts() {
		MedicalSupplyOrder order = orderWithQuantity(5);
		MedicalSupplyDispense mismatch = dispenseFor(order, "mismatch-uuid", 2, MedicalSupplyStatus.COMPLETED);
		Patient otherPatient = new Patient();
		otherPatient.setUuid("other-patient-uuid");
		mismatch.setPatient(otherPatient);
		MedicalSupplyDispense invalidQuantity = dispenseFor(order, "invalid-uuid", -1, MedicalSupplyStatus.COMPLETED);
		MedicalSupplyDispenseServiceImpl service = serviceWith(new RecordingDao());
		
		assertThrows(IllegalArgumentException.class, () -> service.saveOrUpdate(mismatch));
		assertThrows(IllegalArgumentException.class, () -> service.saveOrUpdate(invalidQuantity));
	}
	
	private static MedicalSupplyDispenseServiceImpl serviceWith(RecordingDao dao) {
		MedicalSupplyDispenseServiceImpl service = new MedicalSupplyDispenseServiceImpl();
		service.setMedicalSupplyDispenseDao(dao);
		return service;
	}
	
	private static MedicalSupplyOrder orderWithQuantity(double quantity) {
		Patient patient = new Patient();
		patient.setUuid("patient-uuid");
		Encounter encounter = new Encounter();
		encounter.setUuid("encounter-uuid");
		Concept concept = new Concept();
		concept.setUuid("concept-uuid");
		Concept quantityUnits = new Concept();
		quantityUnits.setUuid("unit-uuid");
		MedicalSupplyOrder order = new MedicalSupplyOrder();
		order.setUuid("medical-supply-order-uuid");
		order.setPatient(patient);
		order.setEncounter(encounter);
		order.setConcept(concept);
		order.setQuantity(quantity);
		order.setQuantityUnits(quantityUnits);
		return order;
	}
	
	private static MedicalSupplyDispense dispenseFor(MedicalSupplyOrder order, String uuid, double quantity,
	        MedicalSupplyStatus status) {
		Location location = new Location();
		location.setUuid("location-uuid");
		User dispenser = new User();
		dispenser.setUuid("dispenser-uuid");
		MedicalSupplyDispense dispense = new MedicalSupplyDispense();
		dispense.setUuid(uuid);
		dispense.setPatient(order.getPatient());
		dispense.setEncounter(order.getEncounter());
		dispense.setMedicalSupplyOrder(order);
		dispense.setConcept(order.getConcept());
		dispense.setQuantity(quantity);
		dispense.setQuantityUnits(order.getQuantityUnits());
		dispense.setDateDispensed(new Date());
		dispense.setStatus(status);
		dispense.setLocation(location);
		dispense.setDispenser(dispenser);
		return dispense;
	}
	
	private static class RecordingDao implements MedicalSupplyDispenseDao {
		
		private List<MedicalSupplyDispense> existing = Collections.emptyList();
		
		private MedicalSupplyDispense saved;
		
		@Override
		public Optional<MedicalSupplyDispense> get(int id) {
			return Optional.empty();
		}
		
		@Override
		public Optional<MedicalSupplyDispense> getMedicalSupplyDispenseByUuid(String uuid) {
			return Optional.empty();
		}
		
		@Override
		public List<MedicalSupplyDispense> getMedicalSupplyDispensesByMedicalSupplyOrderUuid(String uuid) {
			return existing;
		}
		
		@Override
		public MedicalSupplyDispense saveOrUpdate(MedicalSupplyDispense medicalSupplyDispense) {
			saved = medicalSupplyDispense;
			return medicalSupplyDispense;
		}
	}
}
