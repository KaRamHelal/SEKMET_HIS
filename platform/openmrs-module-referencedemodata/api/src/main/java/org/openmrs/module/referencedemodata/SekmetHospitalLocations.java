/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.referencedemodata;

import java.util.ArrayList;
import java.util.List;

import org.openmrs.Location;
import org.openmrs.LocationTag;
import org.openmrs.api.APIException;
import org.openmrs.api.LocationService;
import org.openmrs.api.context.Context;

/**
 * Where demo activity happens.
 *
 * <p>The generator used to pick a patient's location with
 * {@code randomListEntry(getRootLocations(false))} and to admit everyone to a
 * location literally named "Inpatient Ward". Both were wrong here. This
 * hospital's wards are nested under Inpatient Services, so they were never root
 * locations and could never be chosen; the fifty {@code Site N} rows carried in
 * from the Ozone reference deployment were, so the demo dataset ended up with
 * 407 encounters at {@code Site 42} and 204 at the generic inpatient ward,
 * while Medicine Ward - which has twenty-eight beds - had nineteen.
 *
 * <p>Resolution is by location tag, never by name. A tag states what a location
 * is for, which is the question being asked; a name is a label that changes.
 * That is also what makes this survive a fresh database: the tags are declared
 * by the same seed that declares the locations, so whatever the hospital is
 * called, its admission locations are still its admission locations.
 *
 * <p>When the hospital's locations are absent this throws rather than falling
 * back. A fallback would place demo patients somewhere arbitrary and the result
 * would look plausible, which is precisely how the previous placement survived
 * unnoticed for weeks.
 */
public class SekmetHospitalLocations {

	public static final String LOGIN_LOCATION_TAG = "Login Location";

	public static final String ADMISSION_LOCATION_TAG = "Admission Location";

	public static final String QUEUE_LOCATION_TAG = "Queue Location";

	private SekmetHospitalLocations() {
	}

	/**
	 * Where a patient is registered.
	 *
	 * <p>People enter a hospital through its front doors - the outpatient clinic
	 * and community outreach - not through a ward. A patient registered against
	 * the intensive care unit is not wrong in the data model, but it is not how
	 * a hospital works, and the demo exists to look like one. Admission
	 * locations are therefore excluded here and used only for admissions.
	 *
	 * <p>If every login location is also an admission location - a small
	 * hospital where the ward is the front door - the distinction collapses and
	 * all of them are returned, because the alternative is registering nobody.
	 */
	public static List<Location> registrationLocations() {
		List<Location> entrances = new ArrayList<>();
		List<Location> wards = byTag(ADMISSION_LOCATION_TAG);
		for (Location candidate : required(LOGIN_LOCATION_TAG)) {
			if (!wards.contains(candidate)) {
				entrances.add(candidate);
			}
		}
		return entrances.isEmpty() ? required(LOGIN_LOCATION_TAG) : entrances;
	}

	/**
	 * Wards an inpatient can be admitted to. Every one of these has beds.
	 */
	public static List<Location> admissionLocations() {
		return required(ADMISSION_LOCATION_TAG);
	}

	/**
	 * Where outpatients are seen. A hospital has one queue location in practice;
	 * if it ever has more, any of them is a correct answer, so the first by the
	 * service's own ordering is taken rather than a random one, to keep a reseed
	 * reproducible.
	 */
	public static Location outpatientLocation() {
		List<Location> queues = byTag(QUEUE_LOCATION_TAG);
		if (!queues.isEmpty()) {
			return queues.get(0);
		}

		// A hospital that has not declared a queue location still registers
		// patients somewhere; use that rather than failing, because outpatient
		// care is not conditional on the queue module being configured.
		return registrationLocations().get(0);
	}

	private static List<Location> required(String tagName) {
		List<Location> tagged = byTag(tagName);
		if (tagged.isEmpty()) {
			throw new APIException("demo data cannot be generated: no location carries the '" + tagName
					+ "' tag, so there is nowhere in this hospital to place a patient. Locations are"
					+ " owned by the hospital location seed, not by the demo generator.");
		}
		return tagged;
	}

	private static List<Location> byTag(String tagName) {
		LocationService locationService = Context.getLocationService();
		LocationTag tag = locationService.getLocationTagByName(tagName);
		if (tag == null) {
			return new ArrayList<>();
		}

		List<Location> tagged = new ArrayList<>();
		for (Location location : locationService.getLocationsByTag(tag)) {
			if (!location.getRetired()) {
				tagged.add(location);
			}
		}
		return tagged;
	}
}
