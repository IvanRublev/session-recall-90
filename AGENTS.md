# session-recall

Claude Code plugin that finds past sessions. Code in `plugin/src/session_recall/` (`core/` shared infrastructure, `index/` sessions into keyword and summary data, `vector/` embeddings, `recall/` search, `runtime/` daemon, its workers and the recall log, `stats/` usage report, `install/` setup; `cli.py` and `hook.py` are the entry points; `tests/` mirrors these folders, with helpers in `tests/_support/` and fixtures in `tests/_fixtures/`), hooks in `plugin/hooks/`, wrappers in `plugin/scripts/`, skills in `plugin/skills/`, design and spec in `docs/`. To install the plugin as a user, see README.md, section "Installation".

## Development

This repository is spec-as-source: the tickets in `.scratch/session-recall/issues/` (listed in `.scratch/session-recall/todo.md`) describe the behavior, and the code is built from them. Every change starts from a ticket in `.scratch`: write or update the ticket first, then change the code and tests to match it.

1. Install the pinned dependencies: `pip install -r plugin/requirements.txt` (`fastembed`, `tantivy`) and the development tools: `pip install -r requirements-dev.txt` (`ruff`, and on Python 3.11 or newer `habit-hooks` and `deptry`).
2. Set the timezone: `export TZ=Europe/Berlin` (the mirrors carry `+0200`).
3. Run all tests from the repository root, one process per test file, 8 at a time, each file's result printed as soon as that file finishes, in completion order: `python3 tests/run_tests.py` (`-j N` sets the number of processes). One file: `python3 tests/run_tests.py test_mirror_index.py`.
4. Run the cross-platform smoke test, in this order: `python3 tests/smoke_ci.py python|setup|search|hooks|fallbacks` (see `.github/workflows/smoke.yml`).
5. Check the syntax against Python 3.9 and for likely bugs: `ruff check plugin/src tests plugin/scripts`. Format the code: `ruff format plugin/src tests plugin/scripts` (`ruff.toml`; see `.github/workflows/lint.yml`).
6. Check structural smells: `habit-hooks --all` (`.habit-hooks/config.toml`; see `.github/workflows/lint.yml`).
7. Scan the skill for security issues with an LLM: `SKILLSPECTOR_PROVIDER=claude_cli skillspector scan plugin/skills/session-recall` (`--no-llm` for static analysis only; `--format markdown -o report.md` saves the report). The scan sends the skill text to the LLM. Target: risk score 0/100 (`risk_assessment.score` in the JSON report). CI runs it with `--no-llm` and fails on any score above 0 (see `.github/workflows/skill-scan.yml`).
8. Check the skill with SkillEvaluator (static checks, secrets scan, quality score and LLM checks): `SKILLEVALUATOR_SKILLSPECTOR_PATH=$(command -v skillspector) SKILLSPECTOR_PROVIDER=claude_cli skillevaluator validate plugin/skills/session-recall --harness claude-code -o "${TMPDIR:-/tmp}/skillevaluator" -r cli,json --no-tier3`. It needs `gitleaks` on the machine; `--no-llm` skips the LLM checks; `--no-tier3` skips the live agent evaluation, which would otherwise write `evals/evals.json` into the skill folder. The skill text goes to the LLM, and the reports land in the `-o` folder, outside the repository. Target: quality grade A (`quality_summary[0].grade` in the JSON report). CI runs it with `--no-llm` and `--no-tier3` too, fails on any grade below A, and fetches `gitleaks` itself.

## Running the evals

The cases in `plugin/evals/` run with `claude plugin eval`. Each run has its own temporary home, so the stored Claude login is not available there.

1. Build the venv the cases copy into their temporary home: `bash plugin/evals/prepare.sh` (once per machine; `EVAL_PYTHON` names an interpreter outside the home folder, for example `/usr/local/opt/python@3.12/bin/python3.12`).
2. Set the token variables to a Claude OAuth token (`claude setup-token`) in the environment of the eval command: `CLAUDE_CODE_OAUTH_TOKEN` logs the eval's `claude -p` runs in, and `EVAL_SESSION_RECALL_TOKEN` carries the same value to the daemon. Claude Code does not pass `CLAUDE_CODE_OAUTH_TOKEN` to hooks, so the daemon that a run's SessionStart hook starts reads `EVAL_SESSION_RECALL_TOKEN` and hands it to its Haiku calls (`claude -p`) as `CLAUDE_CODE_OAUTH_TOKEN`. Without it those calls end with "Not logged in" and a search returns only the keyword candidates.
3. If the Claude Code settings carry proxy variables (`ANTHROPIC_BASE_URL`, `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY`), export them too, because the eval does not read the settings file.
4. On Linux, set `TMPDIR` to an existing folder outside `/tmp`, `/var/tmp` and `/dev/shm` (for example `$HOME/.cache/session-recall-evals-tmp`): the eval sandbox makes those three read-only for the agent, the run's own folders included.
5. Run from the repository root with `TZ=Europe/Berlin claude plugin eval ./plugin --scaffold --trust-plugin --no-publish --allow-tools Bash`. `--case '<glob>'`, `--runs N` and `--ablation none` narrow a run; `--publish` is left out to keep the report local.

### In a Linux container

`plugin/evals/Dockerfile` builds an image with the Claude Code CLI, `bubblewrap`, `socat` and Python. The repository is mounted at `/repo`; two volumes hold the Linux venv (`/evals-cache`) and the run folders (`/evals-tmp`, set as `TMPDIR`). The eval sandbox needs `seccomp=unconfined`, `systempaths=unconfined` and `SYS_ADMIN` in the container. The token variables of step 2 pass in by name, so the token stays off the command line. The container keeps Docker's own proxies.

1. Build the image (once): `docker build -t session-recall-evals - < plugin/evals/Dockerfile`.
2. Run from the repository root (`--keep-temp` leaves the run folders in the `/evals-tmp` volume; list them with `docker run --rm -v session-recall-evals-tmp:/t session-recall-evals ls /t`):

```
docker run --rm --security-opt seccomp=unconfined --security-opt systempaths=unconfined --cap-add SYS_ADMIN \
  -v "$PWD:/repo" -v session-recall-evals-cache:/evals-cache -v session-recall-evals-tmp:/evals-tmp \
  -e TMPDIR=/evals-tmp -e TZ=Europe/Berlin -e CLAUDE_CODE_OAUTH_TOKEN -e EVAL_SESSION_RECALL_TOKEN \
  session-recall-evals bash -c '[ -f /evals-cache/venv/.ready ] || bash plugin/evals/prepare.sh; exec claude plugin eval ./plugin --scaffold --trust-plugin --no-publish --allow-tools Bash'
```

The first run builds the venv in the volume (about a minute).
