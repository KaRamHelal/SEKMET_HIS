package org.sekmet.keycloak.audit;

import org.keycloak.connections.jpa.JpaConnectionProvider;
import org.keycloak.events.EventStoreProvider;
import org.keycloak.events.jpa.JpaEventStoreProviderFactory;
import org.keycloak.models.KeycloakSession;

/** Retains Keycloak's native JPA retention and invalidation behavior. */
public final class SekmetAuditJpaEventStoreProviderFactory extends JpaEventStoreProviderFactory {
    public static final String ID = "sekmet-audit-jpa";

    @Override
    public EventStoreProvider create(KeycloakSession session) {
        JpaConnectionProvider connection = session.getProvider(JpaConnectionProvider.class);
        return new SekmetAuditJpaEventStoreProvider(session, connection.getEntityManager());
    }

    @Override
    public String getId() {
        return ID;
    }
}
