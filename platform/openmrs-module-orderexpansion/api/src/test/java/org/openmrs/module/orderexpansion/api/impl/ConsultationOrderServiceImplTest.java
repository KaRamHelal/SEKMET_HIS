package org.openmrs.module.orderexpansion.api.impl;

import static java.util.Collections.emptyList;
import static java.util.Collections.singletonList;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.mockito.Matchers.any;
import static org.mockito.Matchers.anyString;
import static org.mockito.Matchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.Arrays;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicReference;

import org.hibernate.Session;
import org.hibernate.SessionFactory;
import org.hibernate.query.NativeQuery;
import org.junit.Before;
import org.junit.Test;
import org.mockito.Mock;
import org.mockito.MockitoAnnotations;
import org.openmrs.CareSetting;
import org.openmrs.Concept;
import org.openmrs.ConceptName;
import org.openmrs.Encounter;
import org.openmrs.EncounterType;
import org.openmrs.Location;
import org.openmrs.Order;
import org.openmrs.OrderAttribute;
import org.openmrs.OrderAttributeType;
import org.openmrs.OrderType;
import org.openmrs.Patient;
import org.openmrs.Person;
import org.openmrs.Provider;
import org.openmrs.ReferralOrder;
import org.openmrs.User;
import org.openmrs.Visit;
import org.openmrs.api.ConceptService;
import org.openmrs.api.EncounterService;
import org.openmrs.api.OrderService;
import org.openmrs.api.PatientService;
import org.openmrs.api.ProviderService;
import org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants;
import org.openmrs.module.orderexpansion.api.model.ConsultationOrderContext;
import org.openmrs.module.queue.api.QueueEntryService;
import org.openmrs.module.queue.model.Queue;
import org.openmrs.module.queue.model.QueueEntry;

public class ConsultationOrderServiceImplTest {
	
	@Mock
	private QueueEntryService queueEntryService;
	
	@Mock
	private OrderService orderService;
	
	@Mock
	private EncounterService encounterService;
	
	@Mock
	private PatientService patientService;
	
	@Mock
	private ProviderService providerService;

	@Mock
	private ConceptService conceptService;

	@Mock
	private SessionFactory sessionFactory;
	
	@Mock
	private Session session;
	
	@Mock
	private NativeQuery acquireLockQuery;
	
	@Mock
	private NativeQuery releaseLockQuery;
	
	private ConsultationOrderServiceImpl service;
	
	@Before
	public void setup() {
		MockitoAnnotations.initMocks(this);
		User user = new User(new Person(8));
		service = new ConsultationOrderServiceImpl() {
			
			@Override
			protected User authenticatedUser() {
				return user;
			}
		};
		service.setQueueEntryService(queueEntryService);
		service.setOrderService(orderService);
		service.setEncounterService(encounterService);
		service.setPatientService(patientService);
		service.setProviderService(providerService);
		service.setConceptService(conceptService);
		service.setSessionFactory(sessionFactory);
		when(sessionFactory.getCurrentSession()).thenReturn(session);
		when(session.createSQLQuery("SELECT GET_LOCK(:lockName, 5)")).thenReturn(acquireLockQuery);
		when(session.createSQLQuery("SELECT RELEASE_LOCK(:lockName)")).thenReturn(releaseLockQuery);
		when(acquireLockQuery.setString(eq("lockName"), anyString())).thenReturn(acquireLockQuery);
		when(releaseLockQuery.setString(eq("lockName"), anyString())).thenReturn(releaseLockQuery);
		when(acquireLockQuery.uniqueResult()).thenReturn(1);
		when(releaseLockQuery.uniqueResult()).thenReturn(1);
	}
	
	@Test
	public void ensureForQueueEntry_shouldCreateOneNativeConsultationReferralOrder() {
		Patient patient = new Patient(7);
		patient.setUuid("33333333-3333-4333-8333-333333333333");
		Visit visit = new Visit();
		visit.setUuid("44444444-4444-4444-8444-444444444444");
		Concept serviceConcept = new Concept(10);
		serviceConcept.setUuid(ConsultationOrderServiceImpl.OUTPATIENT_CONSULTATION_CONCEPT_UUID);
		serviceConcept.addName(new org.openmrs.ConceptName("Outpatient Consultation", java.util.Locale.ENGLISH));
		Location location = new Location(1);
		location.setUuid("55555555-5555-4555-8555-555555555555");
		Queue queue = new Queue();
		queue.setService(serviceConcept);
		queue.setLocation(location);
		QueueEntry entry = new QueueEntry();
		entry.setUuid("22222222-2222-4222-8222-222222222222");
		entry.setPatient(patient);
		entry.setVisit(visit);
		entry.setQueue(queue);
		entry.setStartedAt(new Date());
		when(queueEntryService.getQueueEntryByUuid(entry.getUuid())).thenReturn(java.util.Optional.of(entry));
		when(patientService.getPatient(patient.getId())).thenReturn(patient);
		AtomicReference<Order> savedOrder = new AtomicReference<>();
		when(orderService.getAllOrdersByPatient(patient))
		        .thenAnswer(invocation -> savedOrder.get() == null ? emptyList() : singletonList(savedOrder.get()));
		OrderType referral = new OrderType();
		referral.setUuid(ConsultationOrderServiceImpl.REFERRAL_ORDER_TYPE_UUID);
		when(orderService.getOrderTypeByUuid(referral.getUuid())).thenReturn(referral);
		CareSetting outpatient = new CareSetting();
		outpatient.setUuid(ConsultationOrderServiceImpl.OUTPATIENT_CARE_SETTING_UUID);
		when(orderService.getCareSettingByUuid(outpatient.getUuid())).thenReturn(outpatient);
		EncounterType orderEncounterType = new EncounterType();
		orderEncounterType.setUuid(ConsultationOrderServiceImpl.ORDER_ENCOUNTER_TYPE_UUID);
		when(encounterService.getEncounterTypeByUuid(orderEncounterType.getUuid())).thenReturn(orderEncounterType);
		Provider provider = new Provider(2);
		when(providerService.getProvidersByPerson(any(Person.class), eq(false))).thenReturn(singletonList(provider));
		for (String typeUuid : Arrays.asList(ConsultationOrderServiceImpl.CONSULTATION_CONTEXT_ATTRIBUTE_TYPE_UUID,
		    ServiceFulfillmentConstants.DESTINATION_ATTRIBUTE_TYPE_UUID,
		    ServiceFulfillmentConstants.SERVICE_LOCATION_ATTRIBUTE_TYPE_UUID,
		    ServiceFulfillmentConstants.BILLING_ATTRIBUTE_TYPE_UUID)) {
			OrderAttributeType type = new OrderAttributeType();
			type.setUuid(typeUuid);
			when(orderService.getOrderAttributeTypeByUuid(typeUuid)).thenReturn(type);
		}
		AtomicReference<Encounter> savedEncounter = new AtomicReference<>();
		when(encounterService.saveEncounter(any(Encounter.class))).thenAnswer(invocation -> {
			Encounter encounter = invocation.getArgument(0);
			Order order = encounter.getOrders().iterator().next();
			order.setUuid("11111111-1111-4111-8111-111111111111");
			encounter.setUuid("66666666-6666-4666-8666-666666666666");
			savedOrder.set(order);
			savedEncounter.set(encounter);
			return encounter;
		});
		
		ConsultationOrderContext result = service.ensureForQueueEntry(entry.getUuid());
		ConsultationOrderContext replay = service.ensureForQueueEntry(entry.getUuid());
		
		assertEquals("11111111-1111-4111-8111-111111111111", result.getServiceRequestUuid());
		assertEquals(result.getServiceRequestUuid(), replay.getServiceRequestUuid());
		assertEquals(entry.getUuid(), result.getQueueEntryUuid());
		assertEquals(patient.getUuid(), result.getPatientUuid());
		assertEquals(visit.getUuid(), result.getVisitUuid());
		assertTrue(result.getDisplay().contains("Outpatient Consultation"));
		Encounter encounter = savedEncounter.get();
		assertEquals(patient, encounter.getPatient());
		assertEquals(visit, encounter.getVisit());
		assertEquals(location, encounter.getLocation());
		assertEquals(orderEncounterType, encounter.getEncounterType());
		assertEquals(encounter.getEncounterDatetime(), savedOrder.get().getDateActivated());
		assertEquals(encounter, savedOrder.get().getEncounter());
		verify(encounterService, times(1)).saveEncounter(any(Encounter.class));
		verify(acquireLockQuery, times(2)).setString("lockName", "srx-consultation:" + entry.getUuid());
		verify(releaseLockQuery, times(2)).setString("lockName", "srx-consultation:" + entry.getUuid());
	}

	private static final String SET_UUID = ConsultationOrderServiceImpl.CONSULTATION_SERVICES_SET_CONCEPT_UUID;

	private static Concept concept(int id, String uuid, String englishName) {
		Concept concept = new Concept(id);
		concept.setUuid(uuid);
		concept.addName(new ConceptName(englishName, Locale.ENGLISH));
		return concept;
	}

	private static Concept serviceSet(Concept... members) {
		Concept set = new Concept(90);
		set.setUuid(SET_UUID);
		set.setSet(true);
		for (Concept member : members) {
			set.addSetMember(member);
		}
		return set;
	}

	private static QueueEntry openEntry(String uuid, Patient patient, Concept serviceConcept) {
		Visit visit = new Visit();
		visit.setUuid("44444444-4444-4444-8444-444444444444");
		Location location = new Location(1);
		location.setUuid("55555555-5555-4555-8555-555555555555");
		Queue queue = new Queue();
		queue.setService(serviceConcept);
		queue.setLocation(location);
		QueueEntry entry = new QueueEntry();
		entry.setUuid(uuid);
		entry.setPatient(patient);
		entry.setVisit(visit);
		entry.setQueue(queue);
		entry.setStartedAt(new Date());
		return entry;
	}

	private static ReferralOrder consultationOrder(String uuid, Patient patient, Concept serviceConcept,
	        String queueEntryUuid) {
		ReferralOrder order = new ReferralOrder();
		order.setUuid(uuid);
		order.setPatient(patient);
		order.setConcept(serviceConcept);
		order.setDateActivated(new Date(System.currentTimeMillis() - 60000));
		OrderAttributeType type = new OrderAttributeType();
		type.setUuid(ConsultationOrderServiceImpl.CONSULTATION_CONTEXT_ATTRIBUTE_TYPE_UUID);
		OrderAttribute attribute = new OrderAttribute();
		attribute.setAttributeType(type);
		attribute.setValueReferenceInternal(queueEntryUuid);
		order.addAttribute(attribute);
		return order;
	}

	@Test
	public void isBillableService_shouldAcceptTheOutpatientConsultationConceptAndSetMembersOnly() {
		Concept legacy = concept(10, ConsultationOrderServiceImpl.OUTPATIENT_CONSULTATION_CONCEPT_UUID,
		    "Outpatient Consultation");
		Concept eye = concept(11, "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "Eye Consultation");
		Concept triage = concept(12, "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "Triage");
		when(conceptService.getConceptByUuid(SET_UUID)).thenReturn(serviceSet(eye));

		assertTrue(service.isBillableService(legacy));
		assertTrue(service.isBillableService(eye));
		assertFalse(service.isBillableService(triage));
	}

	@Test
	public void isBillableService_shouldRejectEveryOtherServiceWhenTheSetDoesNotExist() {
		Concept eye = concept(11, "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "Eye Consultation");
		when(conceptService.getConceptByUuid(SET_UUID)).thenReturn(null);

		assertFalse(service.isBillableService(eye));
	}

	@Test
	public void ensureIfBillable_shouldCreateNothingForANonBillableQueueService() {
		Patient patient = new Patient(7);
		patient.setUuid("33333333-3333-4333-8333-333333333333");
		Concept triage = concept(12, "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "Triage");
		QueueEntry entry = openEntry("22222222-2222-4222-8222-222222222222", patient, triage);
		when(queueEntryService.getQueueEntryByUuid(entry.getUuid())).thenReturn(java.util.Optional.of(entry));
		when(conceptService.getConceptByUuid(SET_UUID)).thenReturn(serviceSet());

		assertFalse(service.ensureIfBillable(entry.getUuid()).isPresent());
		verify(encounterService, never()).saveEncounter(any(Encounter.class));
	}

	@Test
	public void getActiveForPatient_shouldListEveryOpenConsultationAndSkipEndedEntries() {
		Patient patient = new Patient(7);
		patient.setUuid("33333333-3333-4333-8333-333333333333");
		Concept eye = concept(11, "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "Eye Consultation");
		Concept ortho = concept(13, "cccccccc-cccc-4ccc-8ccc-cccccccccccc", "Orthopedic Consultation");
		Concept legacy = concept(10, ConsultationOrderServiceImpl.OUTPATIENT_CONSULTATION_CONCEPT_UUID,
		    "Outpatient Consultation");
		when(conceptService.getConceptByUuid(SET_UUID)).thenReturn(serviceSet(eye, ortho));
		QueueEntry eyeEntry = openEntry("21111111-1111-4111-8111-111111111111", patient, eye);
		QueueEntry orthoEntry = openEntry("22222222-2222-4222-8222-222222222222", patient, ortho);
		QueueEntry endedEntry = openEntry("23333333-3333-4333-8333-333333333333", patient, legacy);
		endedEntry.setEndedAt(new Date());
		for (QueueEntry entry : Arrays.asList(eyeEntry, orthoEntry, endedEntry)) {
			when(queueEntryService.getQueueEntryByUuid(entry.getUuid())).thenReturn(java.util.Optional.of(entry));
		}
		when(patientService.getPatientByUuid(patient.getUuid())).thenReturn(patient);
		when(orderService.getAllOrdersByPatient(patient)).thenReturn(Arrays.<Order> asList(
		    consultationOrder("31111111-1111-4111-8111-111111111111", patient, eye, eyeEntry.getUuid()),
		    consultationOrder("32222222-2222-4222-8222-222222222222", patient, ortho, orthoEntry.getUuid()),
		    consultationOrder("33333333-3333-4333-8333-333333333334", patient, legacy, endedEntry.getUuid())));

		List<ConsultationOrderContext> active = service.getActiveForPatient(patient.getUuid());

		assertEquals(2, active.size());
		assertEquals("31111111-1111-4111-8111-111111111111", active.get(0).getServiceRequestUuid());
		assertEquals("32222222-2222-4222-8222-222222222222", active.get(1).getServiceRequestUuid());
		assertEquals("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", active.get(0).getOrderableUuid());
		assertEquals("cccccccc-cccc-4ccc-8ccc-cccccccccccc", active.get(1).getOrderableUuid());
	}
}
