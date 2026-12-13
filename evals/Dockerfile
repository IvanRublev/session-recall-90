# The Linux image `--docker-linux` runs the evals in: the native Claude Code CLI, bubblewrap and socat (the eval's Bash sandbox), git, and Python for the venv.
FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates bubblewrap socat git \
 && apt-get clean
RUN useradd -m -u 1000 evals
USER evals
RUN curl -fsSL https://claude.ai/install.sh | bash
ENV PATH=/home/evals/.local/bin:$PATH
# /evals-cache is the mount point of the volume that holds the Linux venv, owned by the user so the volume starts writable;
# it lies outside the repo because the eval refuses symbolic links (the venv's lib64) under the eval folder
USER root
# /evals-tmp holds the run folders of the eval: its sandbox makes everything under /tmp read-only, the run's own folders included
RUN mkdir -p /repo /evals-cache /evals-tmp && chown evals:evals /repo /evals-cache /evals-tmp
USER evals
WORKDIR /repo
