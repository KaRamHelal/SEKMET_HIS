/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.util;

import ca.uhn.fhir.rest.api.RequestTypeEnum;
import ca.uhn.fhir.rest.server.exceptions.InvalidRequestException;
import ca.uhn.fhir.rest.server.exceptions.MethodNotAllowedException;
import ca.uhn.fhir.rest.server.exceptions.ResourceNotFoundException;
import ca.uhn.fhir.rest.server.exceptions.ResourceVersionConflictException;
import ca.uhn.fhir.rest.server.exceptions.UnclassifiedServerFailureException;
import com.ozonehis.fhir.odoo.OdooConstants;
import com.ozonehis.fhir.odoo.api.OdooReadFacadeException;
import org.hl7.fhir.r4.model.CodeableConcept;
import org.hl7.fhir.r4.model.Coding;
import org.hl7.fhir.r4.model.OperationOutcome;

/** Builds stable, non-PHI FHIR errors for the internal read facade. */
public final class FhirReadErrors {

    private FhirReadErrors() {}

    public static InvalidRequestException invalid(String code) {
        return new InvalidRequestException(code, outcome(code, OperationOutcome.IssueType.INVALID));
    }

    public static MethodNotAllowedException postRequired(String code) {
        return new MethodNotAllowedException(
                code, outcome(code, OperationOutcome.IssueType.NOTSUPPORTED), RequestTypeEnum.POST);
    }

    public static ResourceNotFoundException notFound(String code) {
        return new ResourceNotFoundException(code, outcome(code, OperationOutcome.IssueType.NOTFOUND));
    }

    public static RuntimeException publicError(OdooReadFacadeException error, String unavailableCode) {
        return switch (error.getKind()) {
            case NOT_FOUND -> notFound(error.getMessage());
            case INTEGRITY -> new ResourceVersionConflictException(
                    error.getMessage(), outcome(error.getMessage(), OperationOutcome.IssueType.CONFLICT));
            case UNAVAILABLE -> new UnclassifiedServerFailureException(
                    502, unavailableCode, outcome(unavailableCode, OperationOutcome.IssueType.TRANSIENT));
        };
    }

    private static OperationOutcome outcome(String code, OperationOutcome.IssueType type) {
        OperationOutcome outcome = new OperationOutcome();
        outcome.addIssue()
                .setSeverity(OperationOutcome.IssueSeverity.ERROR)
                .setCode(type)
                .setDetails(new CodeableConcept().addCoding(new Coding()
                        .setSystem(OdooConstants.FHIR_SRX_OPERATION_OUTCOME)
                        .setCode(code)))
                .setDiagnostics(code);
        return outcome;
    }
}
