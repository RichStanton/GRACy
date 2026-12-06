"""Load an assembly `.conf` into a checked, typed AssemblyConfig.

Issue #15. A conf is `Key value` lines (tab or spaces between them), `#` comment lines and blank
lines. It's read by key, so line order doesn't matter, and every conf in a batch is checked before
any sample runs. The rules are recorded on #15.
"""

import difflib
import os
from dataclasses import dataclass
from typing import Optional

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
    if kind == TEXT and ("/" in value or any(c.isspace() for c in value)):
        raise ValueError("must not contain '/' or spaces, not %r" % value)
    return value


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
    return AssemblyConfig(**fields)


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


def filter_lines(config):
    """The six quality-filter settings as `key<TAB>value` lines, in the order runQualityFiltering.py
    reads them (it reads qualityFiltering.conf by position). A skipped trim (None) is written `no`."""
    lines = []
    for key in FILTER_KEYS:
        value = getattr(config, KEYS[key][0])
        lines.append("%s\t%s\n" % (key, "no" if value is None else value))
    return lines
