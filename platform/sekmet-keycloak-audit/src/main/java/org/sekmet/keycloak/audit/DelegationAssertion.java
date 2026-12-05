package org.sekmet.keycloak.audit;

import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.security.InvalidKeyException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Clock;
import java.util.Base64;
import java.util.UUID;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** Exact, bounded wire verification; no claim or secret is included in failures. */
final class DelegationAssertion {
    record Verified(String nonce, String correlation, String subject) {}

    private DelegationAssertion() {}

    static Verified verify(String header, String secret, String method, String rawPathAndQuery, Clock clock) {
        if (header == null || header.length() > 2048 || secret == null || secret.isEmpty()
                || method == null || rawPathAndQuery == null) {
            throw invalid();
        }
        String[] parts = header.split("\\.", -1);
        if (parts.length != 6 || !"v1".equals(parts[0]) || !parts[1].matches("[0-9]{10,11}")
                || !uuid4(parts[2]) || !uuid4(parts[3])) {
            throw invalid();
        }
        long issued;
        try {
            issued = Long.parseLong(parts[1]);
        } catch (NumberFormatException ex) {
            throw invalid();
        }
        if (Math.abs(clock.instant().getEpochSecond() - issued) > 60) {
            throw invalid();
        }
        String subject;
        try {
            byte[] decoded = Base64.getUrlDecoder().decode(parts[4]);
            if (decoded.length == 0 || decoded.length > 256
                    || !Base64.getUrlEncoder().withoutPadding().encodeToString(decoded).equals(parts[4])) {
                throw invalid();
            }
            subject = StandardCharsets.UTF_8.newDecoder()
                    .onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT)
                    .decode(ByteBuffer.wrap(decoded)).toString();
            if (subject.isBlank() || subject.indexOf('\0') >= 0) {
                throw invalid();
            }
        } catch (IllegalArgumentException | CharacterCodingException ex) {
            throw invalid();
        }
        String message = String.join("\n", parts[0], parts[1], parts[2], parts[3], parts[4], method, rawPathAndQuery);
        byte[] supplied;
        try {
            supplied = Base64.getUrlDecoder().decode(parts[5]);
            if (supplied.length != 32
                    || !Base64.getUrlEncoder().withoutPadding().encodeToString(supplied).equals(parts[5])) {
                throw invalid();
            }
        } catch (IllegalArgumentException ex) {
            throw invalid();
        }
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            if (!MessageDigest.isEqual(mac.doFinal(message.getBytes(StandardCharsets.UTF_8)), supplied)) {
                throw invalid();
            }
        } catch (NoSuchAlgorithmException | InvalidKeyException ex) {
            throw new IllegalStateException("Delegated audit verifier unavailable", ex);
        }
        return new Verified(parts[2], parts[3], subject);
    }

    private static boolean uuid4(String value) {
        if (value == null || !value.matches("[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")) {
            return false;
        }
        return UUID.fromString(value).toString().equals(value);
    }

    private static IllegalArgumentException invalid() {
        return new IllegalArgumentException("Invalid SEKMET delegated audit claim");
    }
}
