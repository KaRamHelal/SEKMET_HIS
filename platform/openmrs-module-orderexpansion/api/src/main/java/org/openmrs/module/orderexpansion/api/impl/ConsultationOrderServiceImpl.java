package org.openmrs.module.orderexpansion.api.impl;

import java.util.Collection;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.UUID;
import java.util.stream.Collectors;

import org.hibernate.SQLQuery;
import org.hibernate.SessionFactory;
import org.openmrs.CareSetting;
import org.openmrs.Concept;
import org.openmrs.ConceptName;
import org.openmrs.Encounter;
import org.openmrs.EncounterType;
import org.openmrs.Order;
import org.openmrs.OrderAttribute;
import org.openmrs.OrderAttributeType;
import org.openmrs.OrderType;
import org.openmrs.Provider;
import org.openmrs.ReferralOrder;
import org.openmrs.User;
import org.openmrs.api.APIException;
import org.openmrs.api.ConceptService;
import org.openmrs.api.EncounterService;
import org.openmrs.api.OrderService;
import org.openmrs.api.PatientService;
import org.openmrs.api.ProviderService;
import org.openmrs.api.context.Context;
import org.openmrs.module.orderexpansion.api.ConsultationOrderService;
import org.openmrs.module.orderexpansion.api.ServiceFulfillmentConstants;
import org.openmrs.module.orderexpansion.api.model.ConsultationOrderContext;
import org.openmrs.module.queue.api.QueueEntryService;
import org.openmrs.module.queue.model.QueueEntry;
import org.springframework.transaction.annotation.Transactional;

@Transactional
public class ConsultationOrderServiceImpl implements ConsultationOrderService {
	
	public static final String CONSULTATION_CONTEXT_ATTRIBUTE_TYPE_UUID = "5461e57d-f7cd-4b1e-b7e3-8acee1145441";
	
	public static final String REFERRAL_ORDER_TYPE_UUID = "f1b63696-2b6c-11ec-8d3d-0242ac130003";
	
	public static final String OUTPATIENT_CARE_SETTING_UUID = "6f0c9a92-6f24-11e3-af88-005056821db0";
	
	public static final String OUTPATIENT_CONSULTATION_CONCEPT_UUID = "e96e2ce6-e326-46f2-8015-17572689c401";

	/**
	 * Concept set whose members are the billable outpatient consultation services (for example a
	 * specialty clinic). A queue service that is neither the Outpatient Consultation concept nor a
	 * member of this set is never charged.
	 */
	public static final String CONSULTATION_SERVICES_SET_CONCEPT_UUID = "2f4b9a7e-3c1d-4e58-9b6a-8d5c7e1a4f30";

	public static final String ORDER_ENCOUNTER_TYPE_UUID = "39da3525-afe4-45ff-8977-c53b7b359158";
	
	private static final String LOCK_PREFIX = "srx-consultation:";
	
	private QueueEntryService queueEntryService;
	
	private OrderService orderService;
	
	private EncounterService encounterService;
	
	private PatientService patientService;
	
	private ProviderService providerService;

	private ConceptService conceptService;

	private SessionFactory sessionFactory;

	public void setConceptService(ConceptService conceptService) {
		this.conceptService = conceptService;
	}

	public void setQueueEntryService(QueueEntryService queueEntryService) {
		this.queueEntryService = queueEntryService;
	}
	
	public void setOrderService(OrderService orderService) {
		this.orderService = orderService;
	}
	
	public void setEncounterService(EncounterService encounterService) {
		this.encounterService = encounterService;
	}
	
	public void setPatientService(PatientService patientService) {
		this.patientService = patientService;
	}
	
	public void setProviderService(ProviderService providerService) {
		this.providerService = providerService;
	}
	
	public void setSessionFactory(SessionFactory sessionFactory) {
		this.sessionFactory = sessionFactory;
	}
	
	@Override
	public ConsultationOrderContext ensureForQueueEntry(String queueEntryUuid) {
		requireUuid(queueEntryUuid, "queueEntryUuid");
		acquireLock(queueEntryUuid);
		try {
			QueueEntry entry = queueEntryService.getQueueEntryByUuid(queueEntryUuid)
			        .orElseThrow(() -> new APIException("The queue entry does not exist"));
			validateQueueEntry(entry);
			List<Order> existing = matchingOrders(entry.getPatient().getId(), queueEntryUuid);
			if (existing.size() > 1) {
				throw new APIException("More than one Consultation ServiceRequest exists for the queue entry");
			}
			if (existing.size() == 1) {
				return context(existing.get(0), entry);
			}
			Date now = new Date();
			ReferralOrder order = new ReferralOrder();
			order.setPatient(entry.getPatient());
			order.setConcept(entry.getQueue().getService());
			order.setOrderType(requiredOrderType());
			order.setCareSetting(requiredCareSetting());
			order.setOrderer(requiredCurrentProvider());
			order.setAction(Order.Action.NEW);
			order.setUrgency(Order.Urgency.ROUTINE);
			order.setDateActivated(now);
			order.setInstructions("Queue consultation " + queueEntryUuid);
			addAttribute(order, CONSULTATION_CONTEXT_ATTRIBUTE_TYPE_UUID, queueEntryUuid);
			addAttribute(order, ServiceFulfillmentConstants.DESTINATION_ATTRIBUTE_TYPE_UUID, "internal");
			addAttribute(order, ServiceFulfillmentConstants.SERVICE_LOCATION_ATTRIBUTE_TYPE_UUID,
			    "on-site:" + entry.getQueue().getLocation().getUuid());
			addAttribute(order, ServiceFulfillmentConstants.BILLING_ATTRIBUTE_TYPE_UUID, "hospital");
			Encounter encounter = new Encounter();
			encounter.setPatient(entry.getPatient());
			encounter.setVisit(entry.getVisit());
			encounter.setLocation(entry.getQueue().getLocation());
			encounter.setEncounterType(requiredOrderEncounterType());
			encounter.setEncounterDatetime(now);
			encounter.addOrder(order);
			encounterService.saveEncounter(encounter);
			return context(order, entry);
		}
		finally {
			releaseLock(queueEntryUuid);
		}
	}
	
	@Override
	public Optional<ConsultationOrderContext> ensureIfBillable(String queueEntryUuid) {
		requireUuid(queueEntryUuid, "queueEntryUuid");
		QueueEntry entry = queueEntryService.getQueueEntryByUuid(queueEntryUuid)
		        .orElseThrow(() -> new APIException("The queue entry does not exist"));
		if (entry.getQueue() == null || entry.getQueue().getService() == null
		        || !isBillableService(entry.getQueue().getService())) {
			return Optional.empty();
		}
		return Optional.of(ensureForQueueEntry(queueEntryUuid));
	}

	@Override
	@Transactional(readOnly = true)
	public ConsultationOrderContext getByOrderUuid(String orderUuid) {
		requireUuid(orderUuid, "orderUuid");
		Order order = orderService.getOrderByUuid(orderUuid);
		if (!(order instanceof ReferralOrder) || order.getVoided() || !order.isActive(new Date())) {
			throw new APIException("The Consultation ServiceRequest does not exist");
		}
		String queueEntryUuid = attributeValue(order, CONSULTATION_CONTEXT_ATTRIBUTE_TYPE_UUID)
		        .orElseThrow(() -> new APIException("The order is not a Consultation ServiceRequest"));
		QueueEntry entry = queueEntryService.getQueueEntryByUuid(queueEntryUuid)
		        .orElseThrow(() -> new APIException("The consultation queue entry does not exist"));
		validateQueueEntry(entry);
		return verifiedContext(order, entry);
	}

	@Override
	@Transactional(readOnly = true)
	public List<ConsultationOrderContext> getActiveForPatient(String patientUuid) {
		requireUuid(patientUuid, "patientUuid");
		org.openmrs.Patient patient = patientService.getPatientByUuid(patientUuid);
		if (patient == null) {
			throw new APIException("The patient does not exist");
		}
		// One consultation per open billable queue entry. An entry that has ended (or whose visit
		// has stopped) is no longer payable and is skipped instead of failing the whole listing.
		return orderService.getAllOrdersByPatient(patient).stream()
		        .filter(order -> order instanceof ReferralOrder && !order.getVoided() && order.isActive(new Date()))
		        .map(this::activeContext).filter(Optional::isPresent).map(Optional::get).collect(Collectors.toList());
	}

	private Optional<ConsultationOrderContext> activeContext(Order order) {
		Optional<String> queueEntryUuid = attributeValue(order, CONSULTATION_CONTEXT_ATTRIBUTE_TYPE_UUID);
		if (!queueEntryUuid.isPresent()) {
			return Optional.empty();
		}
		Optional<QueueEntry> entry = queueEntryService.getQueueEntryByUuid(queueEntryUuid.get());
		if (!entry.isPresent() || !isOpenBillableEntry(entry.get())) {
			return Optional.empty();
		}
		return Optional.of(verifiedContext(order, entry.get()));
	}

	private ConsultationOrderContext verifiedContext(Order order, QueueEntry entry) {
		if (!entry.getPatient().equals(order.getPatient()) || !entry.getQueue().getService().equals(order.getConcept())) {
			throw new APIException("The Consultation ServiceRequest context is inconsistent");
		}
		return context(order, entry);
	}

	/**
	 * A queue service is billable when it is the Outpatient Consultation concept or a member of the
	 * consultation services concept set.
	 */
	boolean isBillableService(Concept service) {
		if (OUTPATIENT_CONSULTATION_CONCEPT_UUID.equals(service.getUuid())) {
			return true;
		}
		Concept set = conceptService.getConceptByUuid(CONSULTATION_SERVICES_SET_CONCEPT_UUID);
		return set != null && !set.getRetired() && set.getSetMembers().contains(service);
	}
	
	private List<Order> matchingOrders(Integer patientId, String queueEntryUuid) {
		return orderService.getAllOrdersByPatient(patientService.getPatient(patientId)).stream()
		        .filter(order -> order instanceof ReferralOrder && !order.getVoided() && order.isActive(new Date()))
		        .filter(order -> attributeValue(order, CONSULTATION_CONTEXT_ATTRIBUTE_TYPE_UUID).map(queueEntryUuid::equals)
		                .orElse(false))
		        .collect(Collectors.toList());
	}
	
	private Optional<String> attributeValue(Order order, String typeUuid) {
		return order.getActiveAttributes().stream()
		        .filter(attribute -> typeUuid.equals(attribute.getAttributeType().getUuid()))
		        .map(OrderAttribute::getValueReference).findFirst();
	}
	
	private void addAttribute(Order order, String typeUuid, String value) {
		OrderAttributeType type = orderService.getOrderAttributeTypeByUuid(typeUuid);
		if (type == null || type.getRetired()) {
			throw new APIException("Required Consultation ServiceRequest metadata is unavailable");
		}
		OrderAttribute attribute = new OrderAttribute();
		attribute.setAttributeType(type);
		attribute.setValueReferenceInternal(value);
		order.addAttribute(attribute);
	}
	
	private void validateQueueEntry(QueueEntry entry) {
		if (!isOpenBillableEntry(entry)) {
			throw new APIException("An active queue entry and visit are required for a Consultation ServiceRequest");
		}
	}

	private boolean isOpenBillableEntry(QueueEntry entry) {
		return !(entry.getVoided() || entry.getEndedAt() != null || entry.getPatient() == null || entry.getVisit() == null
		        || entry.getVisit().getStopDatetime() != null || entry.getQueue() == null || entry.getQueue().getRetired()
		        || entry.getQueue().getService() == null || entry.getQueue().getService().getRetired()
		        || !isBillableService(entry.getQueue().getService()) || entry.getQueue().getLocation() == null
		        || entry.getQueue().getLocation().getRetired());
	}
	
	private Provider requiredCurrentProvider() {
		User user = authenticatedUser();
		if (user == null || user.getPerson() == null) {
			throw new APIException("An authenticated provider is required for a Consultation ServiceRequest");
		}
		Collection<Provider> providers = providerService.getProvidersByPerson(user.getPerson(), false);
		if (providers.size() != 1) {
			throw new APIException("The authenticated user must map to exactly one active provider");
		}
		return providers.iterator().next();
	}
	
	private OrderType requiredOrderType() {
		OrderType type = orderService.getOrderTypeByUuid(REFERRAL_ORDER_TYPE_UUID);
		if (type == null || type.getRetired()) {
			throw new APIException("Referral Order type is unavailable");
		}
		return type;
	}
	
	private CareSetting requiredCareSetting() {
		CareSetting setting = orderService.getCareSettingByUuid(OUTPATIENT_CARE_SETTING_UUID);
		if (setting == null || setting.getRetired()) {
			throw new APIException("Outpatient care setting is unavailable");
		}
		return setting;
	}
	
	private EncounterType requiredOrderEncounterType() {
		EncounterType type = encounterService.getEncounterTypeByUuid(ORDER_ENCOUNTER_TYPE_UUID);
		if (type == null || type.getRetired()) {
			throw new APIException("Order encounter type is unavailable");
		}
		return type;
	}
	
	private ConsultationOrderContext context(Order order, QueueEntry entry) {
		ConceptName englishName = entry.getQueue().getService().getName(Locale.ENGLISH);
		if (englishName == null || englishName.getName() == null || englishName.getName().trim().isEmpty()) {
			throw new APIException("The outpatient Consultation service has no English display name");
		}
		return new ConsultationOrderContext(order.getUuid(), entry.getUuid(), entry.getPatient().getUuid(),
		        entry.getVisit().getUuid(), entry.getQueue().getService().getUuid(), englishName.getName().trim());
	}
	
	protected User authenticatedUser() {
		return Context.getAuthenticatedUser();
	}
	
	private void acquireLock(String uuid) {
		SQLQuery query = sessionFactory.getCurrentSession().createSQLQuery("SELECT GET_LOCK(:lockName, 5)");
		Object value = query.setString("lockName", LOCK_PREFIX + uuid).uniqueResult();
		if (!"1".equals(String.valueOf(value))) {
			throw new APIException("The Consultation ServiceRequest is being created by another request");
		}
	}
	
	private void releaseLock(String uuid) {
		sessionFactory.getCurrentSession().createSQLQuery("SELECT RELEASE_LOCK(:lockName)")
		        .setString("lockName", LOCK_PREFIX + uuid).uniqueResult();
	}
	
	private void requireUuid(String value, String label) {
		try {
			if (value == null || !value.equals(UUID.fromString(value).toString())) {
				throw new APIException(label + " must be a canonical UUID");
			}
		}
		catch (IllegalArgumentException exception) {
			throw new APIException(label + " must be a canonical UUID");
		}
	}
}
