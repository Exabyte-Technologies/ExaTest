# Build the sandbox for the Linux VM's native architecture. Language runtimes
# stay in Judge0's official amd64 image; Docker Desktop may emulate those locally.
FROM --platform=$BUILDPLATFORM debian:bookworm-slim AS sandbox
RUN apt-get update && apt-get install -y --no-install-recommends build-essential libcap-dev libseccomp-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /build/isolate
COPY vendor/isolate/ ./
RUN make isolate LDFLAGS='-static -Wl,-z,noexecstack -Wl,-z,relro -Wl,-z,now' && ./isolate --version

FROM judge0/judge0:1.13.1@sha256:6b5d6a66aa19a8e878a52ea3c6a560afc1086734d96e2885b561fd5c6018f082
USER root
ARG BUILDARCH
LABEL org.opencontainers.image.title="ExaTest isolated Judge0 runner" io.exatest.isolate.version="2.7" io.exatest.isolate.arch="$BUILDARCH"
COPY --from=sandbox /build/isolate/isolate /usr/local/bin/isolate
COPY vendor/isolate/ /usr/local/share/exatest-runner/isolate-source/
COPY isolate.conf /usr/local/etc/isolate
COPY entrypoint.sh /exatest-runner-entrypoint.sh
COPY healthcheck.sh /exatest-runner-healthcheck.sh
RUN chmod 4755 /usr/local/bin/isolate && chmod 755 /exatest-runner-entrypoint.sh /exatest-runner-healthcheck.sh && \
    mkdir -p /var/local/lib/isolate /run/isolate/locks && \
    sed -i 's/--no-cg-timing//g; s/--cg-timing//g' /api/app/jobs/isolate_job.rb && \
    sed -i 's@export | sudo tee /api/environment@export | sudo tee /api/environment >/dev/null@g' /api/scripts/server /api/scripts/workers
ENTRYPOINT ["/exatest-runner-entrypoint.sh"]
CMD ["/api/scripts/server"]
