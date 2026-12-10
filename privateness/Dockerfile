FROM golang:1.21-bullseye AS builder

ARG TARGETPLATFORM
ARG BUILDPLATFORM
ARG TARGETOS
ARG TARGETARCH

WORKDIR /build

# Install dependencies
RUN apt-get update && apt-get install -y \
    git \
    apt-utils \
    build-essential \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Clone Ness blockchain repository, at the commit the native install pins (privateness/ness-node-setup.sh)
ARG NESS_COMMIT=9dd55e9ee8fec7de9e195cce7d8c98fb922ae648
RUN git clone https://github.com/ness-network/ness && git -C ness -c advice.detachedHead=false checkout "$NESS_COMMIT"

# Build Privateness blockchain
WORKDIR /build/ness
RUN CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -trimpath -ldflags="-s -w" -o /usr/local/bin/privateness ./cmd/privateness
RUN CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -trimpath -ldflags="-s -w" -o /usr/local/bin/privateness-cli ./cmd/privateness-cli

# Final stage
FROM debian:bullseye-slim

# Install runtime dependencies
RUN apt-get update && apt-get install -y \
    ca-certificates \
    apt-utils \
    && rm -rf /var/lib/apt/lists/*

# Copy binaries from builder
COPY --from=builder /usr/local/bin/privateness /usr/local/bin/privateness
COPY --from=builder /usr/local/bin/privateness-cli /usr/local/bin/privateness-cli

# Copy GUI static assets for the web interface
COPY --from=builder /build/ness/src/gui/static /opt/privateness/gui/static

# Create ness user
RUN useradd -m -u 1000 -s /bin/bash ness

# Create data directory
RUN mkdir -p /data /opt/privateness/gui/static && chown -R ness:ness /data /opt/privateness

# Copy entrypoint
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Switch to ness user
USER ness

# Ports come from lib/ports.sh at run time (PRIVATENESS_PORT_P2P, PRIVATENESS_PORT_RPC: 466xx), see entrypoint.sh

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD RPC_ADDR="http://127.0.0.1:${PRIVATENESS_PORT_RPC}" privateness-cli status || exit 1

VOLUME /data

ENTRYPOINT ["/entrypoint.sh"]
CMD []
