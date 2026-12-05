# syntax=docker/dockerfile:1.7
FROM eclipse-temurin:17-jre-jammy@sha256:e17d77fb030dd4b642dc078d048a5fb9efcb3676ee20305d905949105a6ccd5a

WORKDIR /app
COPY --from=artifacts /fhir-odoo/fhir-odoo.jar /app/fhir-odoo.jar

EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/fhir-odoo.jar"]
