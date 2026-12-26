# The keybed: checks a grant and runs the key. No wallet, no signing key, no way out of the hub.
# trixie brings OpenSSL 3.5, which the hash-based signature needs. Built from the hub's root folder.
FROM python:3.13-slim-trixie
RUN pip install --no-cache-dir pynacl==1.6.1 && openssl list -signature-algorithms | grep -q SLH-DSA-SHA2-128s \
 && mkdir -p /home/keybed /run/keybed /run/keybed-ask && chown 1000:1000 /home/keybed /run/keybed /run/keybed-ask
COPY capabilities/ness_proof.py capabilities/benji.py capabilities/keybed.py /app/
COPY pyuheprng-privatenesstools/nessentropy /app/nessentropy
ENV PYTHONDONTWRITEBYTECODE=1
USER 1000:1000
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD ["python", "-I", "-c", "import socket; socket.socket(socket.AF_UNIX).connect('/run/keybed-ask/ask.sock')"]
ENTRYPOINT ["python", "/app/keybed.py"]
CMD ["serve"]
