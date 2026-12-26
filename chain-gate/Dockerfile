# The only part above Emercoin Core that holds its login. Python's standard library, nothing else.
FROM python:3.11-slim
COPY gate.py /gate.py
RUN mkdir /run/chain-gate && chown 1000:1000 /run/chain-gate
USER 1000:1000
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD ["python", "-I", "-c", "import os,socket; socket.create_connection(('127.0.0.1', int(os.environ['CHAIN_GATE_PORT'])), 3)"]
ENTRYPOINT ["python", "-I", "/gate.py"]
