"""Load an assembly `.conf` into a checked, typed AssemblyConfig.

Issue #15. A conf is `Key value` lines (tab or spaces between them), `#` comment lines and blank
lines. It's read by key, so line order doesn't matter, and every conf in a batch is checked before
any sample runs. The rules are recorded on #15.
"""

import difflib
import os
import tempfile
from dataclasses import dataclass, field as dataclass_field
from typing import Optional

import pathcheck
import readpairs

SWITCH = "switch"
INT = "int"
INT_OR_NO = "int or no"   # `no` (stored as None) skips that trim
PATH = "path"
TEXT = "text"

# conf key -> (AssemblyConfig field, kind)
KEYS = {
    "Project_name": ("project_name", TEXT),
    "Read1_toAssemble": ("read1", PATH),
    "Read2_toAssemble": ("read2", PATH),
    "Read1_toFill": ("read1_to_fill", PATH),
    "Read2_toFill": ("read2_to_fill", PATH),
    "Reads_quality_filter": ("quality_filter", SWITCH),
    "minQualMean": ("min_qual_mean", INT),
    "trimLeft": ("trim_left", INT_OR_NO),
    "trimQualRight": ("trim_qual_right", INT_OR_NO),
    "trimQualWindow": ("trim_qual_window", INT_OR_NO),
    "trimQualStep": ("trim_qual_step", INT_OR_NO),
    "minLen": ("min_len", INT_OR_NO),
    "Denovo_assembly": ("denovo_assembly", SWITCH),
    "Scaffolding": ("scaffolding", SWITCH),
    "First_Consensus_call": ("first_consensus", SWITCH),
    "Refine_assembly": ("refine_assembly", SWITCH),
    "Second_consensus_call": ("second_consensus", SWITCH),
}

ALWAYS_REQUIRED = ("Project_name", "Read1_toAssemble", "Read2_toAssemble", "Reads_quality_filter",
                   "Denovo_assembly", "Scaffolding", "First_Consensus_call", "Refine_assembly",
                   "Second_consensus_call")
FILTER_KEYS = ("minQualMean", "trimLeft", "trimQualRight", "trimQualWindow", "trimQualStep", "minLen")
TO_FILL_KEYS = ("Read1_toFill", "Read2_toFill")   # a pair: both or neither; needed by Refine_assembly


class ConfigError(ValueError):
    """One or more confs are invalid; `problems` lists every problem found, one line each."""

    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = list(problems)


@dataclass(frozen=True)
class AssemblyConfig:
    """One sample's checked conf. Read paths are absolute; switches are bools.

    None means "not given" (the filter settings with filtering off; the _toFill pair with refinement
    off) or, for the five trim settings, `no`: skip that trim.
    """
    project_name: str
    read1: str
    read2: str
    quality_filter: bool
    denovo_assembly: bool
    scaffolding: bool
    first_consensus: bool
    refine_assembly: bool
    second_consensus: bool
    read1_to_fill: Optional[str] = None
    read2_to_fill: Optional[str] = None
    min_qual_mean: Optional[int] = None
    trim_left: Optional[int] = None
    trim_qual_right: Optional[int] = None
    trim_qual_window: Optional[int] = None
    trim_qual_step: Optional[int] = None
    min_len: Optional[int] = None
    # The conf file's absolute path, which the pipeline copies (#14). Not part of what the conf says,
    # so two confs with the same settings in different files are equal.
    source_path: Optional[str] = dataclass_field(default=None, compare=False)


def _convert(kind, value, conf_dir):
    """A conf value as its typed field value; ValueError says what's wrong (after the key's name).

    A relative path is resolved against `conf_dir`, the conf file's own folder.
    """
    if kind == SWITCH:
        if value.lower() not in ("yes", "no"):
            raise ValueError("must be yes or no, not %r" % value)
        return value.lower() == "yes"
    if kind == INT_OR_NO and value.lower() == "no":
        return None
    if kind in (INT, INT_OR_NO):
        if not all("0" <= c <= "9" for c in value):
            allowed = "a whole number >= 0" + (" or no" if kind == INT_OR_NO else "")
            raise ValueError("must be %s, not %r" % (allowed, value))
        return int(value)
    if kind == PATH:
        path = os.path.normpath(os.path.join(conf_dir, value))
        if not os.path.isfile(path):
            raise ValueError("names a file that does not exist: %s" % path)
        return path
    if kind == TEXT:
        problem = name_problem(value)
        if problem:
            raise ValueError("%s: %r" % (problem, value))
    return value


def name_problem(name):
    """What a Project_name must not contain, if `name` does, or None (#284). It names the sample's folder,
    where the tools run, so it can't have what they can't handle in a path. Refused, never changed: it
    identifies the sample's results."""
    names = (['"/"'] if "/" in name else []) + pathcheck.found(name, pathcheck.ASSEMBLY)
    return "must not contain " + pathcheck.listed(names, "or") if names else None


def load(path):
    """Read one conf file into an AssemblyConfig; raise ConfigError listing every problem."""
    name = os.path.basename(path)
    conf_dir = os.path.dirname(os.path.abspath(path))
    problems = []
    fields = {}
    seen = {}   # key -> line number
    hinted = set()   # keys suggested for a typo: not also reported missing
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.readlines()
    except UnicodeDecodeError:
        raise ConfigError(["%s: not a text configuration file" % name])
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        key = parts[0]
        if key not in KEYS:
            close = difflib.get_close_matches(key, KEYS, n=1)
            hint = " (did you mean %s?)" % close[0] if close else ""
            hinted.update(close)
            problems.append("%s line %d: unknown key %s%s" % (name, number, key, hint))
            continue
        if key in seen:
            problems.append("%s line %d: %s is given twice (also line %d)" % (name, number, key, seen[key]))
            continue
        seen[key] = number
        if len(parts) == 1:
            problems.append("%s line %d: %s has no value" % (name, number, key))
            continue
        value = parts[1]
        field, kind = KEYS[key]
        try:
            fields[field] = _convert(kind, value, conf_dir)
        except ValueError as exc:
            problems.append("%s line %d: %s %s" % (name, number, key, exc))
    required = list(ALWAYS_REQUIRED)
    if fields.get("quality_filter") is True:
        required += FILTER_KEYS
    for key in required:
        if key not in seen and key not in hinted:
            problems.append("%s: %s is missing" % (name, key))
    given = [key for key in TO_FILL_KEYS if key in seen]
    if len(given) == 1:
        other = TO_FILL_KEYS[1 - TO_FILL_KEYS.index(given[0])]
        problems.append("%s: %s is given without %s (give both or neither)" % (name, given[0], other))
    elif not given and fields.get("refine_assembly") is True:
        problems.append("%s: Refine_assembly is yes, so Read1_toFill and Read2_toFill are required "
                        "(stage 5 fills gaps with them)" % name)
    if problems:
        raise ConfigError(problems)
    return AssemblyConfig(source_path=os.path.abspath(path), **fields)


def load_all(paths):
    """Load every conf of a batch; raise one ConfigError listing every problem in every file.

    Two confs with the same Project_name are a problem too (#110). A conf is named by its file name,
    or by its path when both have the same file name (e.g. a/sample.conf and b/sample.conf).
    """
    configs = []
    problems = []
    first_with_name = {}   # Project_name -> the conf that used it first
    for path in paths:
        try:
            config = load(path)
        except ConfigError as exc:
            problems += exc.problems
            continue
        configs.append(config)
        # Each sample's folder is named after its Project_name, so a name used twice would put two
        # samples in one folder, the second overwriting the first (#110).
        name = config.project_name
        if name in first_with_name:
            first = first_with_name[name]
            if os.path.basename(path) == os.path.basename(first):   # e.g. a/sample.conf, b/sample.conf
                this, other = path, first
            else:
                this, other = os.path.basename(path), os.path.basename(first)
            problems.append("%s: Project_name %s is also used by %s (each sample needs its own name)"
                            % (this, name, other))
        else:
            first_with_name[name] = path
    if problems:
        raise ConfigError(problems)
    return configs


# --- Creating a batch's confs from read files (#191) ---------------------------------------------

# The bundled template conf: its 12 settings are copied into every conf it makes.
DEFAULT_TEMPLATE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assembly",
                                                 "assembly.conf"))
SAMPLE_KEYS = ("Project_name", "Read1_toAssemble", "Read2_toAssemble") + TO_FILL_KEYS   # replaced per sample
FILTER_CODES = ("_nh", "_tr", "_dd")   # reads filtering's output codes: host removed, trimmed, deduplicated
EXISTING_OUTPUT = "already has output; stages switched on will re-run"


@dataclass(frozen=True)
class PlannedConf:
    """One conf confs_from_reads would write: its sample's name, reads and where the fill reads came from
    ("selected", "_dd sibling", "same as assembly", or "none" with refinement off)."""
    name: str
    read1: str
    read2: str
    fill1: Optional[str]
    fill2: Optional[str]
    fill_from: str
    conf_path: str
    has_output: bool   # the sample's folder is already in the output folder


@dataclass
class ConfPlan:
    """What confs_from_reads would write, every problem that stops it (one line each, starting with the
    files it is about), and notes on fill pairs no sample uses (not problems)."""
    confs: list
    problems: list
    unused_fill: list


def _sample_name(prefix):
    """The read prefix without trailing reads filtering codes, in any combination: S12_nh_tr_dd -> S12."""
    stripped = True
    while stripped:
        stripped = False
        for code in FILTER_CODES:
            if prefix.endswith(code):
                prefix, stripped = prefix[:-len(code)], True
    return prefix


def _pairs(paths, problems):
    """Absolute read pairs, each with its prefix: [(prefix, read1, read2)], via readpairs.pair_reads.
    Gzipped files are refused: assembly reads uncompressed reads only (fastqcheck)."""
    plain, gz = [], []
    for path in paths:
        (gz if path.endswith(".gz") else plain).append(os.path.abspath(path))
    pairs, found = readpairs.pair_reads(plain)
    problems += found
    problems += ["%s: gzipped (assembly takes uncompressed reads: decompress first)" % path for path in gz]
    return [(readpairs.get_prefix(one), one, two) for one, two in pairs]


def _match_fill(prefix, fills):
    """The fill pairs matching an assembly prefix best: equal, or one is the other plus `_something`.
    The longest shared stem wins, then an exact match."""
    scored = []
    for fill in fills:
        other = fill[0]
        if other == prefix or prefix.startswith(other + "_") or other.startswith(prefix + "_"):
            scored.append(((min(len(other), len(prefix)), other == prefix), fill))
    if not scored:
        return []
    best = max(score for score, _ in scored)
    return [fill for score, fill in scored if score == best]


def _dd_sibling(read1, read2):
    """The pair without `_dd` beside a `_dd` pair (GRACy's reads filtering writes both), or None."""
    found = readpairs._read_of(read1, False)
    if found is None or not found[0].endswith("_dd"):
        return None
    prefix, style, ext, _ = found
    folder = os.path.dirname(read1)
    sibling = [os.path.join(folder, prefix[:-3] + marker + ext) for marker in style]
    return tuple(sibling) if all(os.path.isfile(p) for p in sibling) else None


def _render(template_lines, values, no_fill):
    """The template's lines with the per-sample keys' values replaced where they are (missing ones put
    first), the fill keys dropped and Refine_assembly set to no when no_fill."""
    out, done = [], set()
    for line in template_lines:
        parts = line.strip().split(None, 1)
        key = parts[0] if parts and not line.lstrip().startswith("#") else None
        if key in SAMPLE_KEYS:
            if key in values and key not in done:
                out.append("%s\t%s\n" % (key, values[key]))
                done.add(key)
            continue
        if key == "Refine_assembly" and no_fill:
            out.append("Refine_assembly\tno\n")
            continue
        out.append(line if line.endswith("\n") else line + "\n")
    missing = ["%s\t%s\n" % (key, values[key]) for key in SAMPLE_KEYS if key in values and key not in done]
    return "".join(missing + out)


def _check_template(template, template_lines, no_fill, problems):
    """The template's settings, checked by `load` with placeholder reads; its problems are named after
    it. Placeholders take the per-sample keys' places, so the line numbers are the template's own."""
    with tempfile.TemporaryDirectory() as scratch:
        values = {"Project_name": "template"}
        for key in SAMPLE_KEYS[1:]:
            if no_fill and key in TO_FILL_KEYS:
                continue
            values[key] = os.path.join(scratch, key + ".fastq")
            open(values[key], "w").close()
        present = set()
        for line in template_lines:
            parts = line.strip().split(None, 1)
            if parts and parts[0] in SAMPLE_KEYS:
                present.add(parts[0])
        # Keys the template lacks go after its lines here, so its own lines keep their numbers.
        lines = _render(template_lines, {k: v for k, v in values.items() if k in present}, no_fill)
        lines += "".join("%s\t%s\n" % (k, v) for k, v in values.items() if k not in present)
        path = os.path.join(scratch, os.path.basename(template))
        with open(path, "w") as fh:
            fh.write(lines)
        try:
            load(path)
        except ConfigError as exc:
            problems += ["template " + problem for problem in exc.problems]


def plan_confs(reads, fill=(), no_fill=False, template=DEFAULT_TEMPLATE, out=""):
    """What confs_from_reads would write for these assembly reads (#191), without writing anything.

    One sample per assembly pair (readpairs.pair_reads), named after its prefix without reads filtering
    codes (`S12_nh_tr_dd` -> `S12`). Fill reads, if selected, are matched by stem (_match_fill); if not,
    the `_dd` pair's sibling without `_dd`, else the assembly reads; with no_fill, none, and
    Refine_assembly no. The settings come from `template`. Each conf is `<out>/<name>.conf`."""
    problems, notes, confs = [], [], []
    if not reads:
        problems.append("No assembly reads selected")
    if not out or not out.strip():
        problems.append("No output folder selected")
    else:
        bad_folder = pathcheck.folder_problem(out, pathcheck.ASSEMBLY)   # the tools will run in it (#284)
        if bad_folder:
            problems.append(bad_folder)
    template_lines = None
    if not os.path.isfile(template):
        problems.append("template %s: no such file" % template)
    else:
        try:
            with open(template, encoding="utf-8") as fh:
                template_lines = fh.readlines()
        except UnicodeDecodeError:
            problems.append("template %s: not a text configuration file" % template)
    if template_lines is not None:
        _check_template(template, template_lines, no_fill, problems)

    assembly = _pairs(reads, problems)
    fills = [] if no_fill else _pairs(fill, problems)
    used = set()
    names = {}
    out = os.path.abspath(out) if out and out.strip() else ""
    for prefix, one, two in assembly:
        name = _sample_name(prefix)
        bad_name = name_problem(name)
        if not name or bad_name:
            problems.append("%s: the name %r can't be a Project_name (it %s): rename the read files"
                            % (one, name, bad_name or "is empty"))
            continue
        names.setdefault(name, []).append(one)
        if no_fill:
            fill1 = fill2 = None
            fill_from = "none"
        elif fill:
            matches = _match_fill(prefix, fills)
            if not matches:
                problems.append("%s: no fill reads match %s" % (one, prefix))
                continue
            if len(matches) > 1:
                problems.append("%s: fill reads %s match equally well"
                                % (one, ", ".join(os.path.basename(m[1]) for m in matches)))
                continue
            _, fill1, fill2 = matches[0]
            used.add(fill1)
            fill_from = "selected"
        else:
            sibling = _dd_sibling(one, two)
            if sibling:
                (fill1, fill2), fill_from = sibling, "_dd sibling"
            else:
                fill1, fill2, fill_from = one, two, "same as assembly"
        conf_path = os.path.join(out, name + ".conf") if out else name + ".conf"
        confs.append(PlannedConf(name, one, two, fill1, fill2, fill_from, conf_path,
                                 bool(out) and os.path.isdir(os.path.join(out, name))))
    for name, ones in names.items():
        if len(ones) > 1:
            count = "two" if len(ones) == 2 else str(len(ones))
            problems.append("%s: %s pairs giving the same name, %s" % (", ".join(sorted(ones)), count, name))
    if out:
        for conf in confs:
            if os.path.exists(conf.conf_path):
                problems.append("%s: already exists (never overwritten)" % conf.conf_path)
    notes = ["%s: fill reads no sample uses" % one for _, one, _ in fills if one not in used] if fill else []
    return ConfPlan(confs, problems, notes)


def conf_text(conf, template=DEFAULT_TEMPLATE, no_fill=False):
    """A planned conf's text: the template's, with the sample's name and read paths."""
    with open(template, encoding="utf-8") as fh:
        template_lines = fh.readlines()
    values = {"Project_name": conf.name, "Read1_toAssemble": conf.read1, "Read2_toAssemble": conf.read2}
    if not no_fill:
        values.update({"Read1_toFill": conf.fill1, "Read2_toFill": conf.fill2})
    return _render(template_lines, values, no_fill)


def confs_from_reads(reads, fill=(), no_fill=False, template=DEFAULT_TEMPLATE, out=""):
    """Write one conf per assembly pair into `out` (#191): plan_confs, then, only if it found no problem,
    every conf. Returns (the plan, the conf paths written, in the plan's order; [] on any problem)."""
    plan = plan_confs(reads, fill=fill, no_fill=no_fill, template=template, out=out)
    if plan.problems:
        return plan, []
    os.makedirs(os.path.abspath(out), exist_ok=True)
    written = []
    for conf in plan.confs:
        with open(conf.conf_path, "x") as fh:   # "x": never overwrite, even one made since the plan
            fh.write(conf_text(conf, template, no_fill))
        written.append(conf.conf_path)
    return plan, written


def format_preview(plan):
    """The plan as text: one line per conf (name, assembly pair, fill pair and where it came from, an
    existing-output note), then any notes and problems. For make_confs.py."""
    lines = []
    for conf in plan.confs:
        fill = ("%s %s" % (os.path.basename(conf.fill1), os.path.basename(conf.fill2))) if conf.fill1 else "-"
        line = "%s\t%s %s\tfill: %s (%s)" % (conf.name, os.path.basename(conf.read1), os.path.basename(conf.read2),
                                             fill, conf.fill_from)
        if conf.has_output:
            line += "\t" + EXISTING_OUTPUT
        lines.append(line)
    lines += plan.unused_fill
    if plan.problems:
        lines.append("Problems (nothing is written):")
        lines += ["  " + problem for problem in plan.problems]
    return "\n".join(lines)
