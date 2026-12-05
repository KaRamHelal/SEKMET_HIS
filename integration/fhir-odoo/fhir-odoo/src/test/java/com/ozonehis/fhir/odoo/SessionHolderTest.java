/*
 * Copyright © 2024, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.fhir.odoo;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import com.odoojava.api.Session;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class SessionHolderTest {

    private Session mockSession;

    @BeforeEach
    void setUp() {
        mockSession = mock(Session.class);
        SessionHolder.clear();
    }

    @AfterEach
    void tearDown() {
        SessionHolder.clear();
    }

    @Test
    void shouldReturnFalseWhenSessionIsNull() {
        SessionHolder.setOdooSession(null);

        assertFalse(SessionHolder.isSessionActive());
    }

    @Test
    void shouldReturnFalseWhenUserIDIsZero() {
        when(mockSession.getUserID()).thenReturn(0);

        SessionHolder.setOdooSession(mockSession);

        assertFalse(SessionHolder.isSessionActive());
    }

    @Test
    void shouldReturnTrueWhenSessionIsActive() {
        when(mockSession.getUserID()).thenReturn(1);

        SessionHolder.setOdooSession(mockSession);

        assertTrue(SessionHolder.isSessionActive());
    }

    @Test
    void shouldSetTheSessionCorrectly() {
        SessionHolder.setOdooSession(mockSession);

        assertEquals(mockSession, SessionHolder.getOdooSession());
    }

    @Test
    void shouldReturnNullWhenNoSessionIsSet() {
        SessionHolder.setOdooSession(null);

        assertNull(SessionHolder.getOdooSession());
    }

    @Test
    @DisplayName("clear() drops the session bound to this thread")
    void shouldClearTheSession() {
        SessionHolder.setOdooSession(mockSession);

        SessionHolder.clear();

        assertNull(SessionHolder.getOdooSession());
        assertFalse(SessionHolder.isSessionActive());
    }

    /**
     * The holder was a process-wide singleton, so one caller's session was visible to every other
     * request in the process. Sessions must not cross threads.
     */
    @Test
    @DisplayName("A session set on one thread is invisible to another")
    void shouldNotShareSessionsAcrossThreads() throws InterruptedException {
        SessionHolder.setOdooSession(mockSession);

        AtomicReference<Session> seenByOtherThread = new AtomicReference<>(mockSession);
        Thread other = new Thread(() -> seenByOtherThread.set(SessionHolder.getOdooSession()));
        other.start();
        other.join();

        assertNull(seenByOtherThread.get());
        assertEquals(mockSession, SessionHolder.getOdooSession());
    }
}
