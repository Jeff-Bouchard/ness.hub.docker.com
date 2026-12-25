# The NESS link and the NESS relay: one program (./src) on the iroh library. Same Rust, same Cargo.lock
# and same build as the native install (ness-link-setup.sh).
FROM rust:1.100.1-bookworm AS builder
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN cargo build --release --locked

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 && rm -rf /var/lib/apt/lists/*
COPY --from=builder /src/target/release/ness-link /usr/local/bin/ness-link
COPY entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh && useradd -m -u 1000 -s /usr/sbin/nologin ness \
 && install -d -o ness -g ness /var/lib/ness-link /var/lib/ness-link-record /var/lib/ness-relay \
 && ness-link 2>&1 | grep -q '^usage: ness-link run'
# Ports come from lib/ports.sh at run time (NESS_LINK_PORT, NESS_RELAY_PORT: 466xx)
ENTRYPOINT ["/entrypoint.sh"]
CMD ["run"]
