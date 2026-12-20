# Image of condition (c) servers only: the base image, the pinned server and WHO's files in the server's cache.
ARG BASE
FROM ${BASE}
ARG WHO_EUROPE_MCP_VERSION
USER root
COPY requirements.txt /opt/round2/requirements-servers.txt
RUN python -m venv /opt/who-europe-mcp \
 && /opt/who-europe-mcp/bin/pip install --no-cache-dir --require-hashes -r /opt/round2/requirements-servers.txt \
 && /opt/who-europe-mcp/bin/pip freeze > /opt/round2/contents-servers.txt \
 && grep -Fx "who-europe-mcp==${WHO_EUROPE_MCP_VERSION}" /opt/round2/contents-servers.txt
COPY servers.json fill_cache.py who_files.sha256 /opt/round2/
USER agent
# The server's own code downloads the files from WHO, so the cache is the one that any user of the server gets.
RUN /opt/who-europe-mcp/bin/python /opt/round2/fill_cache.py
RUN cd /home/agent/.cache/who-europe-mcp && sha256sum --check --strict /opt/round2/who_files.sha256
LABEL round2.who_europe_mcp="${WHO_EUROPE_MCP_VERSION}"
