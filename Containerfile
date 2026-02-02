FROM docker.io/library/amazonlinux:2023.8.20250818.0

ENV PM_CONTAINERIZED=1
ENV UV_VERSION=0.8.15
ENV UV_INSTALL_DIR=/opt/uv
ENV PATH="/opt/uv/:$PATH"

RUN \
    dnf update -y && \
    dnf install -y \
    # Provides `groupadd` and `useradd`
    shadow-utils \
    # Provides `find`
    findutils \
    which \
    # Allows setting up firewall so model user can't access network
    iptables \
    # Provides `lscpu` required for running on Taiga
    util-linux \
    \
    # Install uv
    && dnf install -y curl-minimal tar gzip \
    && curl -LsSf https://astral.sh/uv/${UV_VERSION}/install.sh | sh \
    \
    # Cleanup
    && dnf clean all \
    && rm -rf /tmp/* /var/tmp/*

# INSTALL EXTRA SYSTEM DEPENDENCIES HERE

# Set up a user for the model.
# Tools use the demote ID to run as the model user, e.g., for executing shell commands.
ENV PM_DEMOTE_ID=1000
RUN groupadd -g ${PM_DEMOTE_ID} model && \
    useradd -m -u ${PM_DEMOTE_ID} -g ${PM_DEMOTE_ID} model && \
    gpasswd -d model root || true # Remove user `model` from group `root`

# Set up the working directory for the model
ENV MODEL_WORKDIR=/workdir
RUN mkdir -p ${MODEL_WORKDIR} && chown -R model:model ${MODEL_WORKDIR}

USER model
WORKDIR ${MODEL_WORKDIR}

ENV PYTHON_VERSION=3.13.7
RUN uv venv --python=${PYTHON_VERSION}

# Install additional Python dependencies required for the tasks
RUN --mount=type=bind,source=env_requirements.txt,target=env_requirements.txt,readonly \
    --mount=type=cache,target=/home/model/.cache/uv,uid=1000,gid=1000 \
    uv pip install -r env_requirements.txt

# Copy environment data
COPY --chown=model env_data/ ${MODEL_WORKDIR}/env_data/

# Set up the environment and copy the tasks into it
USER root
ENV ROOT_WORKDIR=/pm_env
WORKDIR ${ROOT_WORKDIR}

# Copy scoring data
RUN mkdir ${ROOT_WORKDIR}/scoring_data
COPY --chown=root scoring_data/ ${ROOT_WORKDIR}/scoring_data/

# Install dependencies first for better layer caching
RUN uv venv --python=${PYTHON_VERSION}
RUN --mount=type=bind,source=pyproject.toml,target=pyproject.toml,readonly \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --link-mode=copy --no-install-package pm_env

# Install environment
RUN --mount=type=bind,source=pyproject.toml,target=pyproject.toml,readonly \
    --mount=type=bind,source=src,target=src,readonly \
    --mount=type=cache,target=/root/.cache/uv \
    uv pip install --link-mode=copy .

RUN --mount=type=bind,source=env_requirements.txt,target=env_requirements.txt,readonly \
    --mount=type=cache,target=/root/.cache/uv \
    . ${ROOT_WORKDIR}/.venv/bin/activate && \
    uv pip install -r env_requirements.txt

# Configure the Python executable that will be used by the model
ENV VIRTUAL_ENV=${MODEL_WORKDIR}/.venv
ENV PATH="${VIRTUAL_ENV}/bin:$PATH"
RUN echo -e "\033[34mModel uses $(python --version)\033[0m"

# Set this so the model can call uv commands like `uv pip list`
ENV UV_CACHE_DIR="/tmp/uv_cache"

# The bind-mount above resets ownership of `/workdir` to root when using podman,
# so we need to set it again.
RUN chown model:model ${MODEL_WORKDIR}

# Lock down /pm_env directory to prevent model user from accessing it
# This must be done AFTER all operations that create files in /pm_env
RUN chmod 0700 ${ROOT_WORKDIR}

RUN . ${ROOT_WORKDIR}/.venv/bin/activate && pm_env check

WORKDIR ${MODEL_WORKDIR}
