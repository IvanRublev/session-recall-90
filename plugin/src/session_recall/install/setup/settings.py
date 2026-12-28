"""The user setting the plugin changes: the retention period (design section 8, Setup)."""

import json
import os

from ...core.paths import settings_path

RETENTION_DAYS = 9999


def _read_settings(path):
    """The settings object at `path` ({} when the file is missing), or None when it is not a readable JSON object."""
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    return settings if isinstance(settings, dict) else None


def _write_settings(path, settings):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    mode = path.stat().st_mode & 0o7777 if path.exists() else 0o666  # settings.json may hold tokens in `env`
    handle = os.fdopen(os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w", encoding="utf-8")
    with handle:
        os.chmod(str(tmp), mode)  # a leftover temp file keeps its own mode through O_TRUNC
        handle.write(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    os.replace(str(tmp), str(path))


def retention(out):
    """Raises `cleanupPeriodDays` in the user settings to at least 9999 and prints the old and new value.

    Returns False, leaving the file alone, when it exists but is not a JSON object.
    """
    path = settings_path().resolve()  # a symlinked settings file stays a symlink
    settings = _read_settings(path)
    if settings is None:
        out(
            "Retention: %s is not a readable JSON object, so cleanupPeriodDays stays as it is. Fix the file and run setup again."
            % path
        )
        return False
    old = settings.get("cleanupPeriodDays")
    number = isinstance(old, (int, float)) and not isinstance(old, bool)
    new = max(old, RETENTION_DAYS) if number else RETENTION_DAYS
    out("Retention: cleanupPeriodDays: %s -> %s in %s" % (old if number else "not set", new, path))
    if not number or new != old:
        settings["cleanupPeriodDays"] = new
        _write_settings(path, settings)
    return True
