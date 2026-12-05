/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.referencedemodata.obs;

import java.time.LocalDate;
import java.time.Period;
import java.util.Date;

import org.openmrs.Concept;
import org.openmrs.Encounter;
import org.openmrs.Location;
import org.openmrs.Obs;
import org.openmrs.Patient;
import org.openmrs.api.APIException;
import org.openmrs.api.ObsService;
import org.openmrs.api.context.Context;
import org.openmrs.module.referencedemodata.DemoDataConceptCache;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Profile;

public class DemoObsGenerator {

    private final DemoDataConceptCache conceptCache;
    private ObsService obsService;

    public DemoObsGenerator(DemoDataConceptCache conceptCache) {
        this.conceptCache = conceptCache;
    }

    public void createProfileVitals(Patient patient, Encounter encounter, Location location, Profile profile) {
        int age = Period.between(profile.birthdate, LocalDate.now()).getYears();
        boolean newborn = age == 0;
        boolean child = age > 0 && age < 13;
        boolean teen = age >= 13 && age < 18;
        boolean criticalRespiratory = profile.reason.contains("رعاية مركزة");
        double weight = newborn ? 3.4 : child ? 28 : teen ? 57 : "F".equals(profile.gender) ? 67 : 78;
        double height = newborn ? 50 : child ? 130 : teen ? 164 : "F".equals(profile.gender) ? 165 : 175;
        double pulse = criticalRespiratory ? 108 : newborn ? 140 : child ? 92 : teen ? 84 : 78;
        double respiration = criticalRespiratory ? 28 : newborn ? 42 : child ? 20 : 18;
        double oxygen = criticalRespiratory ? 91 : 98;
        createNumeric("5089AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", weight, patient, encounter, location);
        createNumeric("5090AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", height, patient, encounter, location);
        createNumeric("5088AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", 36.8, patient, encounter, location);
        createNumeric("5087AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", pulse, patient, encounter, location);
        createNumeric("5242AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", respiration, patient, encounter, location);
        createNumeric("5092AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", oxygen, patient, encounter, location);
        if (!newborn) {
            boolean elevated = profile.reason.contains("ضغط");
            createNumeric("5085AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
                    elevated ? 145 : child ? 105 : teen ? 115 : 122, patient, encounter, location);
            createNumeric("5086AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
                    elevated ? 90 : child ? 65 : teen ? 75 : 78, patient, encounter, location);
        }
    }

    private void createNumeric(String conceptUuid, double value, Patient patient,
            Encounter encounter, Location location) {
        Obs obs = createBasicObs(conceptUuid, patient, encounter.getEncounterDatetime(), location);
        obs.setValueNumeric(value);
        encounter.addObs(obs);
        getObsService().saveObs(obs, "Egyptian V2 native synthetic vital");
    }

    public Obs createTextObs(String conceptDescriptor, String text, Patient patient, Encounter encounter,
            Date encounterTime, Location location) {
        Obs obs = createBasicObs(conceptDescriptor, patient, encounterTime, location);
        obs.setValueText(text);
        encounter.addObs(obs);
        return getObsService().saveObs(obs, null);
    }

    private Obs createBasicObs(String descriptor, Patient patient, Date when, Location location) {
        Concept concept = conceptCache.findConcept(descriptor);
        if (concept == null) {
            throw new APIException("Native observation concept is unavailable: " + descriptor);
        }
        return new Obs(patient, concept, when, location);
    }

    private ObsService getObsService() {
        if (obsService == null) {
            obsService = Context.getObsService();
        }
        return obsService;
    }
}
