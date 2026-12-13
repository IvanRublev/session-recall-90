#!/usr/bin/env bash
# Builds the venv the eval cases link into their temp home (once per machine and OS; about 40 s). Run before `claude plugin eval`.
# The explicit cases run the skill script in the eval's Bash sandbox, which cannot read interpreters under the home folder (asdf, pyenv, uv): EVAL_PYTHON names one outside it, for example /usr/local/opt/python@3.12/bin/python3.12. The venv holds copies of the interpreter, because the eval sandbox denies reading the symlink targets the venv would otherwise point to.
set -euo pipefail
here=$(cd "${BASH_SOURCE[0]%/*}" && pwd)
venv=$([ -d /evals-cache ] && echo /evals-cache/venv || echo "$here/.cache/venv")  # the Linux container keeps its venv in a volume outside the eval folder
"${EVAL_PYTHON:-python3}" -m venv --copies --clear "$venv"
"$venv/bin/python" -m pip install -q --only-binary=:all: -r "$here/../requirements.txt"
touch "$venv/.ready"  # the Linux container run builds the venv only while this marker is missing
echo "evals venv ready: $venv"
