# Sourced by each case's scaffold_script. Seeds the run's temp home: the 15 synthetic sessions, the plugin venv, the finish record and a keyword index (no embedding model).
set -euo pipefail
suite=$(cd "${BASH_SOURCE[0]%/*}" && pwd)
plugin=$(cd "$suite/.." && pwd)
repo=$(cd "$plugin/.." && pwd)
venv=$([ -d /evals-cache ] && echo /evals-cache/venv || echo "$suite/.cache/venv")  # the Linux container keeps its venv in a volume outside the eval folder
[ -x "$venv/bin/python" ] || { echo "run evals/prepare.sh first" >&2; exit 1; }
data=$HOME/.claude/session-recall-90
mkdir -p "$data"
cp -R "$venv" "$data/venv"  # a copy: the eval Bash sandbox did not follow a symlink into the repo (about 5 s)
echo '{"finished": "2026-12-01T00:00:00+01:00"}' >"$data/setup.json"
# the fixture dates move so that the newest session is a day old and the whole span shrinks to a tenth: recall ranks by recency, and fixed dates would age the older sessions out of the top candidates
"$venv/bin/python" -I - "$repo/tests/_fixtures/examples" "$HOME/.claude/projects" <<'PY'
import glob, os, re, sys
from datetime import datetime, timedelta, timezone

source, projects = sys.argv[1:]
stamp, form = re.compile(r'"timestamp": "([^"]+)"'), "%Y-%m-%dT%H:%M:%S.%fZ"
texts = {f: open(f, encoding="utf-8").read() for f in sorted(glob.glob(source + "/*.jsonl"))}
newest = max(datetime.strptime(m, form) for t in texts.values() for m in stamp.findall(t))
now = datetime.now(timezone.utc).replace(tzinfo=None)
end = now - timedelta(days=1)
for f, t in texts.items():
    t = stamp.sub(lambda m: '"timestamp": "%sZ"' % (end - (newest - datetime.strptime(m.group(1), form)) / 10).strftime(form[:-1])[:-3], t)
    cwd = re.search(r'"cwd": "([^"]*)"', t).group(1)
    folder = os.path.join(projects, cwd.replace("/", "-"))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, os.path.basename(f)), "w", encoding="utf-8") as out:
        out.write(t)
PY
(cd "$plugin/src" && "$data/venv/bin/python" -E -s -m session_recall.cli index)
# the scaffold's environment is bare (no login, no proxies): end the daemon the index step started, so the SessionStart hook of the run starts one with the run's environment
(cd "$plugin/src" && "$data/venv/bin/python" -E -s -c 'from session_recall.runtime import ipc; ipc.call("exit", force=True)')
