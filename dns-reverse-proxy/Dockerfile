FROM golang:1.21-alpine AS builder
ARG TARGETOS
ARG TARGETARCH
ARG DNS_PROXY_REF=ba44d271a7393790d27439f82fc9a27ea51de531
RUN apk add --no-cache git
WORKDIR /app
RUN git clone -q https://github.com/ness-network/dns-reverse-proxy.git . \
    && git checkout -q --detach "$DNS_PROXY_REF"
# [hub] no log of who asked for what; ordinary names only over TLS (tls://host:853)
COPY sealed-and-silent.patch /tmp/
RUN git apply /tmp/sealed-and-silent.patch \
    && CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -trimpath -ldflags="-s -w" -o dns-reverse-proxy .

FROM alpine:latest
RUN apk add --no-cache ca-certificates curl bind-tools jq
COPY --from=builder /app/dns-reverse-proxy /usr/local/bin/
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 755 /usr/local/bin/entrypoint.sh
USER 1000:1000
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
