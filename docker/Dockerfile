# The Rattle toolchain for Maracas, built from source. Build context: this folder only (see .dockerignore).
# Built only by .github/workflows/toolchain-image.yml on a GitHub-hosted runner, never on a personal machine or cloud host.
# Pins: Ubuntu 24.04 by digest, Bazelisk by sha256, Rattle by commit. The workflow checks rattle's sha256 after the build.

# ---- builder: clone Rattle at the pin and bootstrap it from source (README: 4-6 h on 12 cores) ----
FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd AS builder
ARG RATTLE_COMMIT=3237c1496bb7566637d2bacf51c67d8c984d4e56
ARG BAZELISK_VERSION=v1.31.0
ARG BAZELISK_SHA256=37c6c243a5a0d2cb6a16a74012c108c47ae9eb5c0455251881e66e7f393a4ce1
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -q && apt-get install -y -q --no-install-recommends \
      build-essential git curl ca-certificates python3 unzip zip pkg-config time \
 && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL -o /usr/local/bin/bazel \
      "https://github.com/bazelbuild/bazelisk/releases/download/${BAZELISK_VERSION}/bazelisk-linux-amd64" \
 && echo "${BAZELISK_SHA256}  /usr/local/bin/bazel" | sha256sum -c - && chmod 0755 /usr/local/bin/bazel
RUN useradd -m builder   # no fixed uid: ubuntu:24.04 already has uid 1000 (ubuntu)
USER builder
ENV PATH=/home/builder/.cargo/bin:$PATH
RUN curl --proto '=https' --tlsv1.2 -fsSL https://sh.rustup.rs -o /tmp/rustup-init.sh \
 && sh /tmp/rustup-init.sh -y --profile minimal --default-toolchain none && rm /tmp/rustup-init.sh
WORKDIR /home/builder
RUN git clone https://github.com/anthropics/rattle src && git -C src checkout --detach "${RATTLE_COMMIT}" \
 && test "$(git -C src rev-parse HEAD)" = "${RATTLE_COMMIT}"
RUN cd src/antt && rustup target add x86_64-unknown-linux-musl
RUN cd src/rattle && /usr/bin/time -v ./bootstrap.sh > /home/builder/bootstrap.log 2>&1 || (tail -50 /home/builder/bootstrap.log; exit 1)
# The toolchain is the checkout (no .git) plus the final compiler; bootstrap stages and caches stay behind.
RUN mkdir -p /home/builder/out/rattle/build && cd src \
 && git archive HEAD | tar -x -C /home/builder/out \
 && cp rattle/build/rattle /home/builder/out/rattle/build/rattle \
 && sha256sum /home/builder/out/rattle/build/rattle | tee /home/builder/out/RATTLE_SHA256 \
 && echo "${RATTLE_COMMIT}" > /home/builder/out/RATTLE_COMMIT
# Warm the Bazel repository cache with one proof, so gate runs don't need the network for Rattle's own deps.
RUN cd /home/builder/out/rattle && echo hello | bazel run //tests/programs/cat \
 && bazel shutdown && bazel clean --expunge \
 && rm -rf /home/builder/.cache/bazel/_bazel_builder/install /home/builder/.cache/bazel/_bazel_builder/*/ 2>/dev/null; \
    ls /home/builder/.cache/bazel/_bazel_builder/

# ---- final: only the toolchain ----
FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -q && apt-get install -y -q --no-install-recommends \
      build-essential git ca-certificates python3 \
 && rm -rf /var/lib/apt/lists/* /var/cache/apt/* /var/log/*
COPY --from=builder /usr/local/bin/bazel /usr/local/bin/bazel
RUN useradd -m -u 1001 maracas
COPY --from=builder --chown=root:root /home/builder/out /opt/toolchain
COPY --from=builder --chown=maracas:maracas /home/builder/.cache/bazelisk /home/maracas/.cache/bazelisk
COPY --from=builder --chown=maracas:maracas /home/builder/.cache/bazel/_bazel_builder/cache /home/maracas/.cache/bazel/_bazel_maracas/cache
COPY LICENSE-NOTICE /opt/toolchain/IMAGE-NOTICE
# Any uid may run the gate (docker run --user): the Bazel caches are the only writable state, and the container is thrown away.
RUN chmod -R a+rwX /home/maracas
USER maracas
WORKDIR /home/maracas
# A repo using this image links third_party -> /opt/toolchain, so MODULE.bazel's path is third_party/rattle/rattle.
LABEL org.opencontainers.image.title="rattle-toolchain" \
      org.opencontainers.image.description="Rattle, built from source at a pinned commit, for the Maracas gate" \
      org.opencontainers.image.licenses="Apache-2.0"
