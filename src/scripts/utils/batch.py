"""Per-sample batch reporting: the FAILED marker and the end-of-batch summary.

Issue #12; design in ADR-0004 (decisions 2-4). A batch runs its samples one after another; when a
sample fails, the module writes a FAILED marker into that sample's folder, records the result,
and carries on with the next sample. At the end, one summary is shown in a dialog and written to
batch_summary.txt in the batch folder.

A sample that completes may still have warnings (#123): things a person should check, such as a gap
left open or a missing genome end. The module adds them to the sample's context as it writes them to
the sample's log, and the summary lists the sample under "Completed with warnings:".
"""

import os
import time

from toolrunner import ToolError

MARKER_NAME = "FAILED"
SUMMARY_NAME = "batch_summary.txt"
# Why a completed sample gives the later modules nothing to work on (#289): SampleResult.no_reads.
NO_HCMV_READS = "no reads match HCMV"
NO_READS_LEFT = "no reads left after filtering"


class SampleResult:
    def __init__(self, name, ok, stage=None, reason=None, marker=None, warnings=None, log=None,
                 genome=None, no_reads=None):
        self.name = name
        self.ok = ok
        self.stage = stage
        self.reason = reason
        self.marker = marker   # path of the FAILED marker, or None if none could be written
        self.warnings = list(warnings or [])   # a completed sample's warnings, one phrase each (#123)
        self.log = log         # path of the file that explains its warnings: the sample's log, or (#302) another
        self.genome = genome   # path of the genome this run delivered, or None (stage 6 off, #14)
        self.no_reads = no_reads   # NO_HCMV_READS or NO_READS_LEFT (#289), or None


class SampleContext:
    """What a module's per-sample loop needs to know when a sample fails partway through."""

    def __init__(self, label):
        self.name = label          # replaced by the sample's Project_name once the conf is read
        self.stage = "setup"       # updated as each pipeline stage starts
        self.sample_dir = None     # the sample's output folder, once created
        self.marker_name = MARKER_NAME   # <sample>_FAILED where samples share one folder (#47)
        self.logFile = None        # the sample's open logFile.log
        self.details = None        # the file in sample_dir that explains the warnings, if not the log (#302)
        self.files = []            # files to close when the sample ends, however it ends
        self.warnings = []         # phrases for the batch summary, added as the log records them (#123)
        self.genome = None         # the genome delivered to the batch folder, once stage 6 has (#14)
        self.no_reads = None       # NO_HCMV_READS or NO_READS_LEFT, once known (#289)

    def close(self):
        for fh in self.files:
            try:
                fh.close()
            except Exception:
                pass


def record_success(ctx):
    """The result of a sample that completed: its warnings, the full path of the file that explains them
    (#123: its log, or the one the module names in `details`, #302), and the genome it delivered (#14)."""
    log = None
    if ctx.sample_dir is not None and (ctx.details or ctx.logFile is not None):
        log = os.path.join(ctx.sample_dir, ctx.details or os.path.basename(ctx.logFile.name))
    return SampleResult(ctx.name, ok=True, warnings=ctx.warnings, log=log, genome=ctx.genome,
                        no_reads=ctx.no_reads)


def record_failure(ctx, exc, traceback_text):
    """Log a failed sample (traceback to logFile.log, FAILED marker) and return its result."""
    if ctx.logFile is not None and not ctx.logFile.closed:
        ctx.logFile.write("\nERROR in stage %s:\n%s\n" % (ctx.stage, traceback_text))
        ctx.logFile.flush()
    marker = None
    if ctx.sample_dir is not None:
        marker = write_marker(ctx.sample_dir, ctx.stage, exc, ctx.marker_name)
    else:
        print("Sample %s failed before its folder was created:\n%s" % (ctx.name, traceback_text))
    return SampleResult(ctx.name, ok=False, stage=ctx.stage, reason=short_reason(exc), marker=marker)


def short_reason(exc):
    """One line for the summary: "bowtie2 exited 1", or "ValueError: bad conf line"."""
    if isinstance(exc, ToolError):
        if exc.returncode is None:
            return "%s not installed" % exc.tool
        if getattr(exc, "stderr_failure", None):   # exited 0 but printed an error (#52)
            return "%s reported an error (exit %s)" % (exc.tool, exc.returncode)
        return "%s exited %s" % (exc.tool, exc.returncode)
    return "%s: %s" % (type(exc).__name__, exc)


def failure_text(stage, exc):
    """Contents of a sample's FAILED marker."""
    lines = ["GRACy: this sample FAILED (%s)" % time.strftime("%Y-%m-%d %H:%M:%S"),
             "stage: %s" % stage]
    if isinstance(exc, ToolError):
        lines += ["tool: %s" % exc.tool,
                  "exit code: %s" % exc.returncode,
                  "command: %s" % " ".join(exc.command),
                  "stderr (last lines):",
                  exc.stderr_tail]
    else:
        lines.append("error: %s: %s" % (type(exc).__name__, exc))
    lines.append("Full detail: the sample's log file and tools.log in this folder.")
    return "\n".join(lines) + "\n"


def write_marker(sample_dir, stage, exc, name=MARKER_NAME):
    path = os.path.join(sample_dir, name)
    with open(path, "w") as fh:
        fh.write(failure_text(stage, exc))
    return path


def all_clean(results):
    """Whether every sample completed without warnings (the dialog's icon, #123)."""
    return all(r.ok and not r.warnings for r in results)


def format_summary(results):
    done = sum(1 for r in results if r.ok)
    warned = [r for r in results if r.ok and r.warnings]
    first = "%d of %d samples completed" % (done, len(results))
    lines = [first + (", %d with warnings." % len(warned) if warned else ".")]
    failed = [r for r in results if not r.ok]
    if failed:
        lines.append("Failed:")
        for r in failed:
            where = ("see %s" % r.marker) if r.marker else "no FAILED marker: see the terminal"
            lines.append("  %s: %s in stage %s (%s)" % (r.name, r.reason, r.stage, where))
    if warned:
        lines.append("Completed with warnings:")
        for r in warned:
            lines.append("  %s: %s (see %s)" % (r.name, "; ".join(r.warnings), r.log))
    return "\n".join(lines) + "\n"


def write_summary(working_dir, results):
    path = os.path.join(working_dir, SUMMARY_NAME)
    with open(path, "w") as fh:
        fh.write(format_summary(results))
    return path
