FROM maven:3.9.16-eclipse-temurin-17@sha256:a8746f15d5bb26b5b8bacb056cc76211553850f4c71d16aff845cfa004cbc197 AS audit-provider
WORKDIR /src
COPY platform/sekmet-keycloak-audit/pom.xml ./pom.xml
COPY platform/sekmet-keycloak-audit/src/ ./src/
RUN --mount=type=cache,id=srx-his-maven-repository,target=/root/.m2,sharing=locked \
    mvn -B -ntp verify

FROM quay.io/keycloak/keycloak:26.4.5@sha256:653852bfdea2be6e958b9e90a976eff1c6de34edd55f2f679bdc48ef16bc528e AS builder

COPY ozone/ozone/distro/configs/keycloak/themes/ /opt/keycloak/themes/
COPY --from=audit-provider /src/target/sekmet-keycloak-audit-1.0.0.jar /opt/keycloak/providers/
RUN /opt/keycloak/bin/kc.sh build --db=postgres --health-enabled=true --metrics-enabled=true --spi-events-store--provider=sekmet-audit-jpa

FROM quay.io/keycloak/keycloak:26.4.5@sha256:653852bfdea2be6e958b9e90a976eff1c6de34edd55f2f679bdc48ef16bc528e

ARG SRX_SOURCE_REVISION=unknown
LABEL org.opencontainers.image.revision=$SRX_SOURCE_REVISION

COPY --from=builder /opt/keycloak/ /opt/keycloak/
