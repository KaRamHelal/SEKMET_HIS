package org.sekmet.keycloak.audit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;

final class DelegationAssertionTest {
    static final String SECRET = "test-secret-123";
    static final String NONCE = "11111111-1111-4111-8111-111111111111";
    static final String CORRELATION = "22222222-2222-4222-8222-222222222222";
    static final String PATH = "/admin/realms/sekmet/users/user-7?exact=true";
    static final String HEADER = "v1.1760000000." + NONCE + "." + CORRELATION
            + ".b3BlcmF0b3ItNDI.8K-BKIfHd_i4JXtrULXX57d5Uw3KYVdM4DfohpkmtfU";
    static final Clock CLOCK = Clock.fixed(Instant.ofEpochSecond(1760000000), ZoneOffset.UTC);

    @Test
    void fixedVectorBindsHumanAndRequest() {
        DelegationAssertion.Verified verified = DelegationAssertion.verify(HEADER, SECRET, "PUT", PATH, CLOCK);
        assertEquals(NONCE, verified.nonce());
        assertEquals(CORRELATION, verified.correlation());
        assertEquals("operator-42", verified.subject());
    }

    @Test
    void rejectsMissingTamperedExpiredOrWrongTarget() {
        for (String header : new String[]{null, "", HEADER.replace("v1.", "v2."),
                HEADER.replace(NONCE, "11111111-1111-1111-8111-111111111111"),
                HEADER.replace("b3BlcmF0b3ItNDI", "b3BlcmF0b3ItNDM"),
                HEADER.substring(0, HEADER.length() - 1) + "A"}) {
            assertThrows(IllegalArgumentException.class,
                    () -> DelegationAssertion.verify(header, SECRET, "PUT", PATH, CLOCK));
        }
        assertThrows(IllegalArgumentException.class,
                () -> DelegationAssertion.verify(HEADER, SECRET, "POST", PATH, CLOCK));
        assertThrows(IllegalArgumentException.class,
                () -> DelegationAssertion.verify(HEADER, SECRET, "PUT", PATH + "&other=1", CLOCK));
        assertThrows(IllegalArgumentException.class,
                () -> DelegationAssertion.verify(HEADER, "wrong-secret", "PUT", PATH, CLOCK));
        assertThrows(IllegalArgumentException.class,
                () -> DelegationAssertion.verify(HEADER, SECRET, "PUT", PATH,
                        Clock.fixed(Instant.ofEpochSecond(1760000061), ZoneOffset.UTC)));
    }
}
