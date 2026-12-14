"""The run record of the one-command pipeline: which stages of a run have finished (#236, ADR-0011).

`run_state.jsonl` in the output folder holds one JSON object a line: an "event": "run" as a run starts or
is resumed (its settings, samples and GRACy version), and an "event": "stage" as each sample finishes
each stage. Lines are only ever added, so a killed run can damage only the last one; a line that can't be
read is ignored, and what it recorded counts as unfinished. run_summary.tsv and the batch summaries are
made from it. Paths in it are relative to the output folder, which can be moved.
"""

import hashlib
import json
import os
import subprocess

NAME = "run_state.jsonl"


class RunRecord:
    """The record in `out_dir`, as it stood when read, plus what is added since."""

    def __init__(self, out_dir):
        self.out_dir = os.path.abspath(out_dir)
        self.path = os.path.join(self.out_dir, NAME)
        self.runs = []       # the "run" events, oldest first
        self._latest = {}    # (sample, stage) -> its latest "stage" event
        try:
            with open(self.path, "rb") as fh:
                lines = fh.read().split(b"\n")
        except FileNotFoundError:
            lines = []
        for line in lines:
            try:
                event = json.loads(line.decode("utf-8"))
            except ValueError:   # cut short by a kill (UnicodeDecodeError and JSONDecodeError are ValueErrors)
                continue
            self._add(event)

    def _add(self, event):
        if event["event"] == "run":
            self.runs.append(event)
        else:
            self._latest[(event["sample"], event["stage"])] = event

    def latest(self, sample, stage):
        """The sample's latest result for the stage, or None: it never finished."""
        return self._latest.get((sample, stage))

    def kept(self, stage):
        """Sample name -> its latest result for the stage, for the samples that completed it."""
        return {name: event for (name, of), event in self._latest.items() if of == stage and event["status"] == "done"}

    def add(self, event):
        """Add one event, on disk before this returns."""
        text = (json.dumps(event) + "\n").encode("utf-8")
        if not self.runs:   # the first: whole or not at all, or the folder would be no run's, and not empty
            with open(self.path + ".new", "wb") as fh:
                fh.write(text)
                _to_disk(fh)
            os.replace(self.path + ".new", self.path)
        else:
            with open(self.path, "ab+") as fh:
                fh.seek(-1, os.SEEK_END)
                fh.write((b"" if fh.read(1) == b"\n" else b"\n") + text)   # after a line cut short, a new one
                _to_disk(fh)
        self._add(event)

    def relative(self, path):
        """A path as recorded: relative to the output folder if it is inside it."""
        if path is None:
            return None
        inside = os.path.relpath(path, self.out_dir)
        return path if inside.startswith(os.pardir) else inside

    def absolute(self, path):
        return None if path is None else os.path.join(self.out_dir, path)


def _to_disk(fh):
    fh.flush()
    os.fsync(fh.fileno())


def to_disk(path):
    """Make sure a finished file would survive the computer stopping, before it is recorded."""
    with open(path, "rb") as fh:
        os.fsync(fh.fileno())


def digest(path):
    """A file's contents as a SHA-256, or None if it can't be read."""
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def gracy_version(installation_directory, envs):
    """The GRACy that is running: {"commit", "changes" (whether it has uncommitted ones), "locks" (each env
    lock's digest)}."""
    def git(*args):
        return subprocess.run(["git", "--no-optional-locks", "-C", installation_directory] + list(args),
                              capture_output=True, text=True, check=True).stdout.strip()
    try:
        commit, changes = git("rev-parse", "HEAD"), git("status", "--porcelain", "--untracked-files=no") != ""
    except (OSError, subprocess.CalledProcessError):
        commit, changes = "unknown (not a git checkout)", False
    return {"commit": commit, "changes": changes,
            "locks": {env: digest(os.path.join(installation_directory, "envs", env + ".lock")) for env in envs}}


def commit_text(version):
    return version["commit"] + (" with uncommitted changes" if version["changes"] else "")


def version_changes(old, new):
    """How two versions differ, in words, or None. Uncommitted changes aren't compared, only recorded."""
    parts = []
    if old["commit"] != new["commit"]:
        parts.append("commit %s, now %s" % (old["commit"], new["commit"]))
    locks = sorted(env for env in set(old["locks"]) | set(new["locks"])
                   if old["locks"].get(env) != new["locks"].get(env))
    if locks:
        parts.append("env locks changed: %s" % ", ".join(locks))
    return "; ".join(parts) or None
