# Image of conditions (a) no tools and (b) default tools. README.md lists what is inside.
ARG PYTHON_IMAGE
ARG NODE_IMAGE
FROM ${NODE_IMAGE} AS node

FROM ${PYTHON_IMAGE}
ARG CLAUDE_CODE_VERSION
# procps: Claude Code finds the child processes of a shell command with ps when it stops the command.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git poppler-utils procps unzip \
 && rm -rf /var/lib/apt/lists/*
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
COPY requirements.txt /opt/round2/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check --require-hashes -r /opt/round2/requirements.txt
RUN npm install --global --no-fund --no-audit "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
 && npm cache clean --force \
 && claude --version | grep -F "${CLAUDE_CODE_VERSION}"
RUN useradd --create-home --uid 1000 --shell /bin/bash agent \
 && install -d -o agent -g agent /work \
 && { dpkg-query -W -f '${Package} ${Version}\n'; pip freeze; npm ls --global; } > /opt/round2/contents-base.txt
ENV DISABLE_AUTOUPDATER=1 \
    LANG=C.UTF-8 \
    PATH=/home/agent/.local/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin \
    PIP_DISABLE_PIP_VERSION_CHECK=1
LABEL round2.claude_code="${CLAUDE_CODE_VERSION}"
USER agent
WORKDIR /work
