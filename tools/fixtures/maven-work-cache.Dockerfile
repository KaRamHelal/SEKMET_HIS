# syntax=docker/dockerfile:1.7
FROM alpine:3.21@sha256:48b0309ca019d89d40f670aa1bc06e426dc0931948452e8491e3d65087abc07d

WORKDIR /input
COPY input.txt .

ARG CACHE_ID
ARG INPUT_REVISION
RUN --mount=type=cache,id=${CACHE_ID},target=/work,sharing=locked \
    if [ -f /work/completed ]; then echo SRX_WORK_CACHE_REUSED; \
    else echo SRX_WORK_CACHE_COLD; touch /work/completed; fi \
    && ! grep -q FAIL input.txt \
    && cp input.txt /compiled.txt

ARG RELEASE_REVISION
RUN printf '%s\n' "$RELEASE_REVISION" > /release-revision
