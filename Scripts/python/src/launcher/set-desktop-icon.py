#!/usr/bin/env python3
"""Set the icon of a desktop entry.

Usage: set-desktop-icon.py <desktop-id or path to .desktop file> <icon path or name>

Entries in the user's own applications folder, or in ~/Desktop, are edited in
place, as is any file given by its path. Anything else (system packages, Flatpak) is left alone: a copy with the
new icon goes into the user's applications folder, which takes priority.
"""

import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
USER_APPS = DATA_HOME / "applications"


def app_dirs():
    dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [USER_APPS] + [Path(d) / "applications" for d in dirs.split(":") if d]


def find_entry(app_id):
    """Return (applications dir, file) for a desktop id. Subfolders join with '-'."""
    wanted = app_id.removesuffix(".desktop")
    for base in app_dirs():
        direct = base / f"{wanted}.desktop"
        if direct.is_file():
            return base, direct
        for folder, _, files in os.walk(base):
            for name in files:
                path = Path(folder, name)
                if path.suffix == ".desktop" and "-".join(path.relative_to(base).with_suffix("").parts) == wanted:
                    return base, path
    return None


def desktop_dir():
    try:
        out = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True).stdout.strip()
    except OSError:
        out = ""
    return Path(out or Path.home() / "Desktop").resolve()


def with_icon(text, icon):
    """Replace Icon= (and localized variants) in the [Desktop Entry] group only."""
    value = icon.replace("\\", "\\\\").replace("\n", "\\n")
    out, in_group, done = [], False, False
    for line in text.splitlines():
        if line.startswith("["):
            in_group = line.strip() == "[Desktop Entry]"
            out.append(line)
            if in_group and not done:
                out.append("Icon=" + value)
                done = True
        elif not (in_group and re.match(r"Icon(\[[^\]]*\])?\s*=", line)):
            out.append(line)
    if not done:
        raise ValueError("no [Desktop Entry] group")
    return "\n".join(out) + "\n"


def write_atomic(path, text, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".icon-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    app_id, icon = sys.argv[1:]
    if app_id.startswith("/"):
        source = Path(app_id)
        text = with_icon(source.read_text(encoding="utf-8"), icon)
        write_atomic(source, text, stat.S_IMODE(source.stat().st_mode))
        print(source)
        return
    found = find_entry(app_id)
    if not found:
        sys.exit(f"desktop entry not found: {app_id}")
    base, source = found
    text = with_icon(source.read_text(encoding="utf-8"), icon)
    if base == USER_APPS or base.resolve() == desktop_dir():
        target, mode = source, stat.S_IMODE(source.stat().st_mode)
    else:
        target, mode = USER_APPS / f"{app_id.removesuffix('.desktop')}.desktop", 0o644
    write_atomic(target, text, mode)
    print(target)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as err:
        sys.exit(str(err))
