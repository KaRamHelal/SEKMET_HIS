package org.sekmet.keycloak.audit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import jakarta.persistence.EntityManager;
import jakarta.ws.rs.core.HttpHeaders;
import jakarta.ws.rs.core.UriInfo;
import java.net.URI;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.keycloak.events.admin.AdminEvent;
import org.keycloak.events.admin.AuthDetails;
import org.keycloak.events.admin.OperationType;
import org.keycloak.events.jpa.AdminEventEntity;
import org.keycloak.http.HttpRequest;
import org.keycloak.models.ClientModel;
import org.keycloak.models.ClientProvider;
import org.keycloak.models.KeycloakContext;
import org.keycloak.models.KeycloakSession;
import org.keycloak.models.RealmModel;
import org.keycloak.models.RealmProvider;
import org.keycloak.models.UserModel;
import org.keycloak.models.UserProvider;

final class SekmetAuditJpaEventStoreProviderTest {
    private final KeycloakSession session = mock(KeycloakSession.class);
    private final EntityManager em = mock(EntityManager.class);
    private final RealmProvider realms = mock(RealmProvider.class);
    private final ClientProvider clients = mock(ClientProvider.class);
    private final UserProvider users = mock(UserProvider.class);
    private final KeycloakContext context = mock(KeycloakContext.class);
    private final RealmModel realm = mock(RealmModel.class);
    private final ClientModel client = mock(ClientModel.class);
    private final UserModel service = mock(UserModel.class);
    private final UserModel actor = mock(UserModel.class);
    private final HttpRequest request = mock(HttpRequest.class);
    private final HttpHeaders headers = mock(HttpHeaders.class);
    private final UriInfo uriInfo = mock(UriInfo.class);
    private SekmetAuditJpaEventStoreProvider provider;

    @BeforeEach
    void setup() {
        when(session.realms()).thenReturn(realms);
        when(session.clients()).thenReturn(clients);
        when(session.users()).thenReturn(users);
        when(realms.getRealm("realm-id")).thenReturn(realm);
        when(clients.getClientByClientId(realm, "sekmet-authority")).thenReturn(client);
        when(client.getId()).thenReturn("client-id");
        when(client.getSecret()).thenReturn(DelegationAssertionTest.SECRET);
        when(users.getServiceAccount(client)).thenReturn(service);
        when(service.getId()).thenReturn("service-id");
        when(users.getUserById(realm, "operator-42")).thenReturn(actor);
        when(actor.getId()).thenReturn("operator-42");
        when(actor.getUsername()).thenReturn("clerk-7");
        when(actor.isEnabled()).thenReturn(true);
        when(session.getContext()).thenReturn(context);
        when(context.getHttpRequest()).thenReturn(request);
        when(request.getUri()).thenReturn(uriInfo);
        when(request.getHttpHeaders()).thenReturn(headers);
        when(request.getHttpMethod()).thenReturn("PUT");
        when(uriInfo.getRequestUri()).thenReturn(URI.create("https://keycloak.example" + DelegationAssertionTest.PATH));
        when(headers.getHeaderString("X-Sekmet-Delegation")).thenReturn(DelegationAssertionTest.HEADER);
        provider = new SekmetAuditJpaEventStoreProvider(session, em, DelegationAssertionTest.CLOCK);
    }

    private AdminEvent event(String clientId, String userId) {
        AdminEvent event = new AdminEvent();
        event.setRealmId("realm-id");
        event.setOperationType(OperationType.UPDATE);
        event.setResourcePath("users/user-7");
        event.setRepresentation("sensitive payload");
        AuthDetails auth = new AuthDetails();
        auth.setClientId(clientId);
        auth.setUserId(userId);
        event.setAuthDetails(auth);
        return event;
    }

    @Test
    void sameNativeRowCarriesActorCorrelationAndNoRepresentation() {
        AdminEvent event = event("client-id", "service-id");
        provider.onEvent(event, true);
        ArgumentCaptor<AdminEventEntity> saved = ArgumentCaptor.forClass(AdminEventEntity.class);
        verify(em).persist(saved.capture());
        assertEquals(DelegationAssertionTest.NONCE, saved.getValue().getId());
        assertTrue(saved.getValue().getDetailsJson().contains("operator-42"));
        assertTrue(saved.getValue().getDetailsJson().contains(DelegationAssertionTest.CORRELATION));
        assertEquals(null, saved.getValue().getRepresentation());
        assertEquals("service-id", event.getAuthDetails().getUserId());
        assertEquals("success", event.getDetails().get("sekmet.outcome"));
    }

    @Test
    void missingClaimAndInvalidActorFailBeforePersistence() {
        when(headers.getHeaderString("X-Sekmet-Delegation")).thenReturn(null);
        assertThrows(IllegalArgumentException.class, () -> provider.onEvent(event("client-id", "service-id"), true));
        verifyNoInteractions(em);

        when(headers.getHeaderString("X-Sekmet-Delegation")).thenReturn(DelegationAssertionTest.HEADER);
        when(actor.isEnabled()).thenReturn(false);
        assertThrows(IllegalArgumentException.class, () -> provider.onEvent(event("client-id", "service-id"), true));
        verifyNoInteractions(em);

        when(actor.isEnabled()).thenReturn(true);
        when(actor.getServiceAccountClientLink()).thenReturn("another-client");
        assertThrows(IllegalArgumentException.class, () -> provider.onEvent(event("client-id", "service-id"), true));
        verifyNoInteractions(em);
    }

    @Test
    void otherCallersUseUnchangedNativeStore() {
        when(headers.getHeaderString("X-Sekmet-Delegation")).thenReturn(null);
        provider.onEvent(event("other-client", "other-user"), true);
        verify(em).persist(any(AdminEventEntity.class));
    }
}
