/*
 * This Source Code Form is subject to the terms of the Mozilla Public License,
 * v. 2.0. If a copy of the MPL was not distributed with this file, You can
 * obtain one at http://mozilla.org/MPL/2.0/.
 */
package org.openmrs.module.referencedemodata;

import java.time.LocalDate;
import java.time.Period;
import java.util.HashSet;
import java.util.Set;

import org.junit.Test;
import org.openmrs.api.APIException;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Journey;
import org.openmrs.module.referencedemodata.patient.DemoPersonGenerator.Profile;
import org.openmrs.module.referencedemodata.patient.DemoPatientGenerator;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

public class ReferenceDemoDataActivatorTest {

    @Test
    public void cohortHasTwentyFiveDistinctCompleteNativeRegistrationProfiles() {
        assertEquals(25, DemoPersonGenerator.profileCount());
        Set<String> names = new HashSet<>();
        int outpatient = 0, inpatient = 0, dialysis = 0, longitudinal = 0;
        Set<String> wards = new HashSet<>();
        for (int i = 0; i < 25; i++) {
            Profile p = DemoPersonGenerator.profile(i);
            assertFalse(p.givenName.trim().isEmpty());
            assertFalse(p.middleName.trim().isEmpty());
            assertFalse(p.familyName.trim().isEmpty());
            assertTrue(names.add(p.givenName + " " + p.middleName + " " + p.familyName));
            assertTrue(p.birthdate.isBefore(LocalDate.now().plusDays(1)));
            assertFalse(p.street.isEmpty());
            assertFalse(p.district.isEmpty());
            assertFalse(p.governorate.isEmpty());
            if (p.parentIndex >= 0) {
                assertTrue(p.parentIndex < i);
                assertTrue(p.phone.isEmpty());
                assertTrue(DemoPersonGenerator.profile(p.parentIndex).phone.matches("01[0-9]{9}"));
                assertEquals(DemoPersonGenerator.profile(p.parentIndex).street, p.street);
            } else {
                assertTrue(p.phone.matches("01[0-9]{9}"));
            }
            switch (p.journey) {
                case OUTPATIENT: outpatient++; break;
                case INPATIENT:
                    inpatient++;
                    assertTrue(wards.add(p.wardUuid));
                    break;
                case DIALYSIS:
                    dialysis++;
                    assertFalse(p.wardUuid.isEmpty());
                    break;
                case LONGITUDINAL: longitudinal++; break;
                default: fail("Unexpected journey");
            }
        }
        assertEquals(12, outpatient);
        assertEquals(6, inpatient);
        assertEquals(2, dialysis);
        assertEquals(5, longitudinal);
        assertEquals(6, wards.size());
    }

    @Test
    public void nurseryPatientIsNewbornLinkedToAnAdultMother() {
        Profile mother = DemoPersonGenerator.profile(16);
        Profile newborn = DemoPersonGenerator.profile(17);
        assertEquals("F", mother.gender);
        assertEquals(Journey.INPATIENT, mother.journey);
        assertEquals(16, newborn.parentIndex);
        assertEquals("M", newborn.gender);
        assertEquals(0, Period.between(newborn.birthdate, LocalDate.now()).getYears());
        assertEquals("6ac0b415-8241-41e3-9c1e-bbd82f053174", newborn.wardUuid);
        assertEquals(mother.street, newborn.street);
    }

    @Test(expected = APIException.class)
    public void nativeGeneratorRefusesAnyOtherCohortSize() {
        new DemoPatientGenerator(null).createDemoPatients(24);
    }
}
