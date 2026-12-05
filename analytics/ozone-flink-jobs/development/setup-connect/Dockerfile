FROM alpine:3.21@sha256:48b0309ca019d89d40f670aa1bc06e426dc0931948452e8491e3d65087abc07d
# Set non-built-time labels
LABEL org.opencontainers.image.authors="Mekom Solutions"
LABEL org.opencontainers.image.description="A custom image used to configure kafka connect for flink"

# Install curl and jq
RUN apk add --no-cache curl jq bash
COPY setup-connect.sh /opt/
COPY wait-for-it.sh /opt/
RUN chmod +x /opt/wait-for-it.sh
ENTRYPOINT ["/bin/bash","/opt/setup-connect.sh"]
