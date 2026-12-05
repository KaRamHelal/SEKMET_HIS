/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo;

import com.odoojava.api.Session;

/**
 * Holds the Odoo session for the request being served on the current thread.
 *
 * <p>This was a process-wide singleton: one static session, set by the first caller to
 * authenticate and never cleared. That had two consequences. Every later request was served
 * without any credential check, because the authentication interceptor treated "a session
 * exists" as "this caller is authenticated". And every request executed as whichever user
 * authenticated last, since they all shared the one session.
 *
 * <p>The session is per-thread and cleared at the start of each request, so a request can
 * neither inherit another caller's session from a pooled thread nor skip authentication.
 */
public class SessionHolder {

    private static final ThreadLocal<Session> ODOO_SESSION = new ThreadLocal<>();

    private SessionHolder() {}

    public static boolean isSessionActive() {
        Session session = getOdooSession();
        return session != null && session.getUserID() != 0;
    }

    public static void setOdooSession(Session session) {
        if (session == null) {
            ODOO_SESSION.remove();
        } else {
            ODOO_SESSION.set(session);
        }
    }

    public static Session getOdooSession() {
        return ODOO_SESSION.get();
    }

    /** Drops any session bound to the current thread. */
    public static void clear() {
        ODOO_SESSION.remove();
    }
}
