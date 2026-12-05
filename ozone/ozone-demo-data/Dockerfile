# syntax=docker/dockerfile:1.7
FROM eclipse-temurin:17-jre-jammy@sha256:e17d77fb030dd4b642dc078d048a5fb9efcb3676ee20305d905949105a6ccd5a

LABEL maintainer="ozone-his.com"
WORKDIR /app
COPY --from=artifacts /demo-data/ozone-demo-data.jar /app/ozone-demo-data.jar

EXPOSE 8080
CMD ["java", "-jar", "/app/ozone-demo-data.jar"]
