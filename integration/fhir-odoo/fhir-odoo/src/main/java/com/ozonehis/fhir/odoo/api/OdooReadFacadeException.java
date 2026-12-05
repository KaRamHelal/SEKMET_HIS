/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo.api;

/** A non-PHI boundary error whose public message is a stable code. */
public class OdooReadFacadeException extends RuntimeException {

    public enum Kind {
        NOT_FOUND,
        INTEGRITY,
        UNAVAILABLE
    }

    private final Kind kind;

    public OdooReadFacadeException(String code, Throwable cause) {
        super(code, cause);
        this.kind = inferKind(code);
    }

    public OdooReadFacadeException(String code) {
        super(code);
        this.kind = inferKind(code);
    }

    public Kind getKind() {
        return kind;
    }

    private static Kind inferKind(String code) {
        if (code.endsWith("_NOT_FOUND")) {
            return Kind.NOT_FOUND;
        }
        if (code.endsWith("_INTEGRITY")) {
            return Kind.INTEGRITY;
        }
        return Kind.UNAVAILABLE;
    }
}
