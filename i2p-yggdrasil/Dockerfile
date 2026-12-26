# I2P (i2pd, Debian's signed package) with Yggdrasil as its only way out: the yggdrasil container's
# interface is in the same network. No second Yggdrasil in here, no rights, no root.
FROM debian:12-slim
RUN apt-get update && apt-get install -y --no-install-recommends i2pd ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/lib/i2p && chown i2pd:i2pd /var/lib/i2p
COPY entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh
USER i2pd
VOLUME /var/lib/i2p
EXPOSE 7657 4444
ENTRYPOINT ["/entrypoint.sh"]
