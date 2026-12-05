package org.sekmet.keycloak.audit;

import jakarta.persistence.EntityManager;
import java.net.URI;
import java.time.Clock;
import java.util.HashMap;
import java.util.Map;
import org.keycloak.events.admin.AdminEvent;
import org.keycloak.events.admin.AuthDetails;
import org.keycloak.events.jpa.JpaEventStoreProvider;
import org.keycloak.http.HttpRequest;
import org.keycloak.models.ClientModel;
import org.keycloak.models.KeycloakSession;
import org.keycloak.models.RealmModel;
import org.keycloak.models.UserModel;

/** Adds verified human context to Keycloak's single native Admin Event row. */
public final class SekmetAuditJpaEventStoreProvider extends JpaEventStoreProvider {
    private static final String CLIENT_ID = "sekmet-authority";
    private static final String HEADER = "X-Sekmet-Delegation";
    private final KeycloakSession session;
    private final Clock clock;

    public SekmetAuditJpaEventStoreProvider(KeycloakSession session, EntityManager em) {
        this(session, em, Clock.systemUTC());
    }

    SekmetAuditJpaEventStoreProvider(KeycloakSession session, EntityManager em, Clock clock) {
        super(session, em);
        this.session = session;
        this.clock = clock;
    }

    @Override
    public void onEvent(AdminEvent event, boolean includeRepresentation) {
        AuthDetails auth = event.getAuthDetails();
        RealmModel realm = session.realms().getRealm(event.getRealmId());
        ClientModel client = realm == null ? null : session.clients().getClientByClientId(realm, CLIENT_ID);
        UserModel service = client == null ? null : session.users().getServiceAccount(client);
        if (auth == null || client == null || service == null
                || !client.getId().equals(auth.getClientId()) || !service.getId().equals(auth.getUserId())) {
            super.onEvent(event, includeRepresentation);
            return;
        }

        HttpRequest request = session.getContext().getHttpRequest();
        if (request == null || request.getUri() == null || request.getHttpHeaders() == null) {
            throw invalid();
        }
        URI uri = request.getUri().getRequestUri();
        if (uri == null || uri.getRawPath() == null) {
            throw invalid();
        }
        String pathAndQuery = uri.getRawPath() + (uri.getRawQuery() == null ? "" : "?" + uri.getRawQuery());
        DelegationAssertion.Verified claim = DelegationAssertion.verify(
                request.getHttpHeaders().getHeaderString(HEADER), client.getSecret(),
                request.getHttpMethod(), pathAndQuery, clock);
        UserModel actor = session.users().getUserById(realm, claim.subject());
        if (actor == null || !actor.isEnabled() || actor.getServiceAccountClientLink() != null) {
            throw invalid();
        }
        Map<String, String> details = event.getDetails() == null ? new HashMap<>() : new HashMap<>(event.getDetails());
        details.put("sekmet.delegatedActorId", actor.getId());
        details.put("sekmet.delegatedActorUsername", actor.getUsername());
        details.put("sekmet.correlationId", claim.correlation());
        details.put("sekmet.outcome", "success");
        event.setDetails(details);
        event.setId(claim.nonce());
        super.onEvent(event, false);
    }

    private static IllegalArgumentException invalid() {
        return new IllegalArgumentException("Invalid SEKMET delegated audit claim");
    }
}
