package org.openmrs.module.emrapi.procedure;

import lombok.extern.slf4j.Slf4j;
import org.apache.commons.lang.StringUtils;
import org.openmrs.annotation.Handler;
import org.springframework.validation.Errors;
import org.springframework.validation.Validator;

import java.util.Date;

/**
 * Validator for {@link Procedure} objects.
 *
 * @since 3.4.0
 */
@Handler(supports = { Procedure.class }, order = 50)
@Slf4j
public class ProcedureValidator implements Validator {
	
	static final String IMAGING_ORDER_TYPE_UUID = "80a9242f-bf45-4f7d-9654-8b7fd7412532";

	static final String IMAGING_PROCEDURE_TYPE_UUID = "b8bd2919-21c2-4f44-b5ea-8b40a124e33f";

	static final String COMPLETED_CONCEPT_UUID = "1267AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";

	@Override
	public boolean supports(Class<?> clazz) {
		return Procedure.class.isAssignableFrom(clazz);
	}
	
	@Override
	public void validate(Object target, Errors errors) {
		log.debug("Validating procedure: {}", target);
		if (!(target instanceof Procedure)) {
			errors.reject("ProcedureValidator.onlySupportsProcedure");
		} else {
			Procedure procedure = (Procedure) target;
			if (procedure.getPatient() == null) {
				errors.reject("Procedure.error.patientRequired");
			}
			if (procedure.getProcedureCoded() == null && StringUtils.isBlank(procedure.getProcedureNonCoded())) {
				errors.reject("Procedure.error.procedureRequired");
			}
			if (procedure.getProcedureCoded() != null && StringUtils.isNotBlank(procedure.getProcedureNonCoded())) {
				errors.reject("Procedure.error.procedureCodedAndNonCodedMutuallyExclusive");
			}
			if (procedure.getEndDateTime() != null) {
				Date startDateTime = procedure.getStartDateTime();
				// Calculate startDateTime from estimatedStartDate if provided
				if (procedure.getEstimatedStartDate() != null) {
					startDateTime = ProcedureUtil.getDateTimeFromEstimatedDate(procedure.getEstimatedStartDate());
				}
				
				if (startDateTime != null && procedure.getEndDateTime().before(startDateTime)) {
					errors.reject("Procedure.error.endDateTimeBeforeStartDateTime");
				}
			}
			if (procedure.getBodySite() == null) {
				errors.reject("Procedure.error.bodySiteRequired");
			}
			if (procedure.getEstimatedStartDate() == null && procedure.getStartDateTime() == null) {
				errors.reject("Procedure.error.startDateTimeRequired");
			}
			if (procedure.getDuration() != null && procedure.getDurationUnit() == null) {
				errors.reject("Procedure.error.durationUnitRequired");
			}
			if (procedure.getStatus() == null) {
				errors.reject("Procedure.error.statusRequired");
			}
			if (procedure.getVoided() && StringUtils.isBlank(procedure.getVoidReason())) {
				errors.reject("Procedure.error.voidReasonRequiredWhenVoided");
			}
			if (procedure.getProcedureType() == null) {
				errors.reject("Procedure.error.procedureTypeRequired");
			}
			if (procedure.getRequestedOrder() != null) {
				if (procedure.getPatient() != null
				        && !procedure.getPatient().equals(procedure.getRequestedOrder().getPatient())) {
					errors.reject("Procedure.error.requestedOrderPatientMismatch");
				}
				if (procedure.getEncounter() == null ? procedure.getRequestedOrder().getEncounter() != null
				        : !procedure.getEncounter().equals(procedure.getRequestedOrder().getEncounter())) {
					errors.reject("Procedure.error.requestedOrderEncounterMismatch");
				}
				if (isImagingOrder(procedure.getRequestedOrder())) {
					validateImagingProcedure(procedure, errors);
				}
			}
			
			// Rules which applied only for new procedures
			if (procedure.getProcedureId() == null) {
				if (procedure.getProcedureType() != null && procedure.getProcedureType().getRetired()) {
					errors.reject("Procedure.error.procedureTypeRetired");
				}
				if (procedure.getEstimatedStartDate() != null && procedure.getStartDateTime() != null) {
					errors.reject("Procedure.error.startDateTimeAndEstimatedDateMutuallyExclusiveForNewProcedures");
				}
			}
			
			if (errors.hasErrors()) {
				log.warn("Validation failed for procedure {}: {}", procedure.getUuid(), errors.getAllErrors());
			}
		}
	}

	private void validateImagingProcedure(Procedure procedure, Errors errors) {
		if (!sameUuid(procedure.getUuid(), procedure.getRequestedOrder().getUuid())) {
			errors.reject("Procedure.error.imagingUuidMismatch");
		}
		if (procedure.getProcedureType() == null
		        || !IMAGING_PROCEDURE_TYPE_UUID.equals(procedure.getProcedureType().getUuid())) {
			errors.reject("Procedure.error.imagingProcedureTypeMismatch");
		}
		if (procedure.getProcedureCoded() == null || procedure.getRequestedOrder().getConcept() == null
		        || !sameUuid(procedure.getProcedureCoded().getUuid(), procedure.getRequestedOrder().getConcept().getUuid())) {
			errors.reject("Procedure.error.imagingProcedureConceptMismatch");
		}
		if (procedure.getStatus() == null || !COMPLETED_CONCEPT_UUID.equals(procedure.getStatus().getUuid())) {
			errors.reject("Procedure.error.imagingStatusMismatch");
		}
		if (procedure.getPerformer() == null) {
			errors.reject("Procedure.error.imagingPerformerRequired");
		}
		if (procedure.getStartDateTime() == null) {
			errors.reject("Procedure.error.imagingStartDateTimeRequired");
		}
		if (procedure.getEndDateTime() == null) {
			errors.reject("Procedure.error.imagingEndDateTimeRequired");
		}
		if (procedure.getEstimatedStartDate() != null) {
			errors.reject("Procedure.error.imagingEstimatedDateForbidden");
		}
	}

	private boolean isImagingOrder(org.openmrs.Order order) {
		return order.getOrderType() != null && IMAGING_ORDER_TYPE_UUID.equals(order.getOrderType().getUuid());
	}

	private boolean sameUuid(String left, String right) {
		return left != null && left.equals(right);
	}
}
