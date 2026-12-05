/**
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/. OpenMRS is also distributed under
 * the terms of the Healthcare Disclaimer located at http://openmrs.org/license.
 *
 * Copyright (C) OpenMRS Inc. OpenMRS is a registered trademark and the OpenMRS
 * graphic logo is a trademark of OpenMRS Inc.
 */
package org.openmrs.module.patientdocuments.renderer;

import org.openmrs.Encounter;

import java.util.Date;
import java.util.List;
import java.util.Locale;

public class EncounterPrintingContext {
	private List<Encounter> encounters;

	private Locale locale;

	private String requesterName;

	private Date requestDate;

	public EncounterPrintingContext(List<Encounter> encounters, Locale locale, String requesterName, Date requestDate) {
		this.encounters = encounters;
		this.locale = locale;
		this.requesterName = requesterName;
		this.requestDate = requestDate;
	}

	public List<Encounter> getEncounters() {
		return encounters;
	}

	public Locale getLocale() {
		return locale;
	}

	public String getRequesterName() {
		return requesterName;
	}

	public Date getRequestDate() {
		return requestDate;
	}
}
