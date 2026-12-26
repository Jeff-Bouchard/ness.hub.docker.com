FROM golang:1.22-bullseye AS builder

ARG TARGETOS
ARG TARGETARCH

WORKDIR /build
RUN git clone -q https://github.com/yggdrasil-network/yggdrasil-go.git . \
    && git checkout -q --detach 213f72b8403ff55a5e38a0fa7d1cd0a093ac4666

RUN CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -ldflags="-w -s" -o /build/yggdrasil ./cmd/yggdrasil
RUN CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -ldflags="-w -s" -o /build/yggdrasilctl ./cmd/yggdrasilctl

FROM alpine:latest

RUN apk add --no-cache \
    ca-certificates \
    iptables \
    jq

COPY --from=builder /build/yggdrasil /usr/local/bin/yggdrasil
COPY --from=builder /build/yggdrasilctl /usr/local/bin/yggdrasilctl

EXPOSE 9001

COPY entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
