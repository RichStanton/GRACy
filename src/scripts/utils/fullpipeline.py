"""The whole GRACy suite in one command (#234): a folder of FASTQ pairs through reads filtering,
assembly, genotyping, annotation and SNP calling, sample by sample.

Every input is checked before anything runs (check_inputs). Each sample then goes through the five
stages in turn, each through its pipeline's `<x>_one` (ADR-0007; the windows' batches use the same), and
each stage's outputs go to its own folder, which reads as that stage's window would have written it:

    <out>/run_settings.txt      every value used, the GRACy commit, the env locks, the command line
    <out>/run_summary.tsv       a row as each sample finishes each stage
    <out>/1_readsFiltering/  2_assembly/  3_genotyping/  4_annotation/  5_snpCalling/<sample>/

A stage that fails skips the stages that need it, for that sample only (NEEDS); the other samples, and
its stages that don't need it, carry on. Nothing here imports Qt.
"""

import dataclasses
import os
import subprocess
import sys
import traceback
from dataclasses import dataclass

import annotationpipeline
import assemblyconf
import assemblypipeline
import batch
import genotypingpipeline
import pathcheck
import readpairs
import readsfilteringpipeline
import scratchfolder
import snpcallingpipeline
from toolpath import ensure_tool_path

FASTQ = (".fastq", ".fq")


@dataclass(frozen=True)
class RunSettings:
    """What one run takes: where the reads are, where everything goes, and the few choices a run makes
    (the rest are the windows' defaults for a full run, decided on #234)."""
    reads_dir: str
    out_dir: str
    host_index: object             # a bowtie2 index prefix, or None: host reads not removed
    installation_directory: str    # ends with "/": the pipelines build paths by concatenation
    threads: int = 8               # every stage
    memory_gb: int = 16            # assembly (SPAdes, read normalisation)
    adapter1: str = ""             # reads filtering: "" lets trim_galore detect the adapters
    adapter2: str = ""
    assembly_template: str = assemblyconf.DEFAULT_TEMPLATE   # the assembly settings every conf copies
    genotyping_db: object = None   # the k-mer database; None: the bundled one

    def genotyping_db_path(self):
        if self.genotyping_db is not None:
            return self.genotyping_db
        return os.path.join(self.installation_directory, "src", "scripts", "genotyping", "kmerDB",
                            "mainDB_seqs_filtered.txt")

    def filtered_suffix(self):
        """What reads filtering appends to a sample's name: host reads removed (_nh), trimmed (_tr)."""
        return ("_nh" if self.host_index is not None else "") + "_tr"


# The stages, in the order a sample runs through them, and their folders in the output folder.
FILTERING, ASSEMBLY, GENOTYPING, ANNOTATION, SNP_CALLING = STAGES = (
    "reads filtering", "assembly", "genotyping", "annotation", "SNP calling")
FOLDERS = {FILTERING: "1_readsFiltering", ASSEMBLY: "2_assembly", GENOTYPING: "3_genotyping",
           ANNOTATION: "4_annotation", SNP_CALLING: "5_snpCalling"}


# What each stage needs to have completed for the same sample first (a failure skips what needs it).
NEEDS = {FILTERING: (), ASSEMBLY: (FILTERING,), GENOTYPING: (FILTERING,), ANNOTATION: (FILTERING, ASSEMBLY),
         SNP_CALLING: (FILTERING, ASSEMBLY, ANNOTATION)}
SCRATCH = {FILTERING: "readsfiltering", ASSEMBLY: "assembly", GENOTYPING: "genotyping",
           ANNOTATION: "annotation", SNP_CALLING: "snpcalling"}
SUMMARY_NAME = "run_summary.tsv"
SETTINGS_NAME = "run_settings.txt"
ENVS = ("app", "current", "tools", "spades", "lofreq", "legacy")


def stage_dir(settings, stage, sample=None):
    """A stage's batch folder in the output folder. SNP calling has one per sample (each sample is its
    own reference, so its own batch)."""
    folder = os.path.join(os.path.abspath(settings.out_dir), FOLDERS[stage])
    if stage == SNP_CALLING and sample is not None:
        folder = os.path.join(folder, sample)
    return folder


class Skip(Exception):
    """A stage had nothing to work on for this sample (e.g. assembly delivered no genome): it is
    skipped, with this reason, and so are the stages that need it."""


@dataclass
class Sample:
    """One sample on its way through the stages: its reads, then what each stage gives the next."""
    name: str
    read1: str
    read2: str
    filtered: object = None        # (read 1, read 2) after host removal and trimming
    deduplicated: object = None    # the same, deduplicated
    statistics: object = None      # its column of reads filtering's summaryTable.txt
    genome: object = None          # the genome assembly delivered
    gff: object = None             # its annotation
    cds: object = None
    no_reads: object = None        # why the stages after reads filtering have nothing to work on (#289)


@dataclass
class RunResult:
    problems: list                 # the inputs' problems: with any, nothing ran
    rows: list                     # (sample, stage, result text), in the order they finished
    exit_code: int                 # 0: every sample completed every stage it had reads for (warnings allowed)


def filtering_settings(settings, scratch_dir):
    """Reads filtering's settings for a full run (#234): trimming, deduplication and the Merlin
    alignment on, recoding off, host removal with the given index (the pipeline takes its
    .rev.1.bt2 path, as the window's picker gives it, and strips the suffix; bowtie2 finds a .bt2l)."""
    host = settings.host_index
    return readsfilteringpipeline.RunSettings(
        threads=settings.threads, batch_dir=stage_dir(settings, FILTERING), host_removal=host is not None,
        name_recoding=False, trimming=True, deduplication=True, merlin_alignment=True,
        installation_directory=settings.installation_directory, scratch_dir=scratch_dir,
        adapter1=settings.adapter1, adapter2=settings.adapter2,
        bowtie_index=(host + ".rev.1.bt2") if host is not None else "")


def _fastq_files(reads_dir):
    """The reads folder's FASTQ files (by name; not its subfolders): (uncompressed, gzipped), sorted."""
    plain, gz = [], []
    for name in sorted(os.listdir(reads_dir)):
        path = os.path.join(reads_dir, name)
        if not os.path.isfile(path):
            continue
        if name.endswith(FASTQ):
            plain.append(path)
        elif name.endswith(tuple(ext + ".gz" for ext in FASTQ)):
            gz.append(path)
    return plain, gz


def read_pairs(reads_dir):
    """The run's samples: [(name, read 1, read 2)], in read-1 order, paired by readpairs.pair_reads.
    The name is the pair's prefix, as reads filtering names its outputs."""
    plain, _ = _fastq_files(reads_dir)
    pairs, _ = readpairs.pair_reads(plain)
    return [(readpairs.get_prefix(one), one, two) for one, two in pairs]


def check_inputs(settings):
    """Every problem with a run's inputs, one line each (none: good to run). Writes nothing."""
    problems = []
    reads = settings.reads_dir
    if not os.path.isdir(reads):
        problems.append("%s: no such folder" % reads)
    else:
        plain, gz = _fastq_files(reads)
        pairs, found = readpairs.pair_reads(plain)
        problems += found
        problems += ["%s: gzipped (GRACy takes uncompressed reads: decompress first)" % path for path in gz]
        if not pairs and not found and not gz:
            problems.append("%s: no FASTQ pairs" % reads)
    if settings.host_index is not None:
        prefix = settings.host_index
        if not any(all(os.path.isfile(prefix + end + ext) for end in (".1", ".rev.1")) for ext in (".bt2", ".bt2l")):
            problems.append("%s: no bowtie2 index (needs %s.1.bt2 and %s.rev.1.bt2, or the .bt2l pair)"
                            % (prefix, prefix, prefix))
    if not os.path.isfile(settings.genotyping_db_path()):
        problems.append("%s: no such genotyping database" % settings.genotyping_db_path())
    samples = read_pairs(reads) if os.path.isdir(reads) else []
    # Reads filtering's own checks (the adapters), on the settings the run will use.
    problems += [p.text for p in readsfilteringpipeline.check_inputs(
        [(one, two) for _, one, two in samples], filtering_settings(settings, scratch_dir=""))
        if samples]
    # The assembly confs, planned for the deduplicated reads filtering will write: the template's
    # settings, and every sample's name as a Project_name.
    if samples:
        filtered = [os.path.join(stage_dir(settings, FILTERING), name + settings.filtered_suffix() + "_dd" + mate)
                    for name, _, _ in samples for mate in ("_1.fastq", "_2.fastq")]
        planned = assemblyconf.plan_confs(filtered, template=settings.assembly_template,
                                          out=stage_dir(settings, ASSEMBLY)).problems
        planned = [p for p in planned if p != pathcheck.folder_problem(stage_dir(settings, ASSEMBLY),
                                                                       pathcheck.ASSEMBLY)]   # reported below
        for problem in planned:   # about a file reads filtering hasn't written: name the user's own (#284)
            for path, own in zip(filtered, [read for _, one, two in samples for read in (one, two)]):
                problem = problem.replace(path, own)
            problems.append(problem)
    out = settings.out_dir
    # Assembly's list is the longest, and has everything annotation's does (#284).
    bad_folder = pathcheck.folder_problem(out, pathcheck.ASSEMBLY)
    if bad_folder:
        problems.append(bad_folder)
    if os.path.exists(out) and (not os.path.isdir(out) or os.listdir(out)):
        problems.append("%s: not empty (a run never overwrites; choose a new folder)" % out)
    return problems


def result_text(result):
    """A stage's outcome for run_summary.tsv."""
    if not result.ok:
        where = " in %s" % result.stage if result.stage else ""
        return "FAILED (%s%s)" % (result.reason, where)
    if result.warnings:
        return "warnings (%s)" % "; ".join(result.warnings)
    return "ok"


def _commit(installation_directory):
    try:
        out = subprocess.run(["git", "-C", installation_directory, "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown (not a git checkout)"


def write_run_settings(settings, command_line):
    """run_settings.txt: the command line, every value used, the GRACy commit and each env's lock."""
    lines = ["command line: %s" % command_line, "GRACy commit: %s" % _commit(settings.installation_directory)]
    lines += ["%s: %s" % (key, value) for key, value in dataclasses.asdict(settings).items()]
    lines += ["genotyping database: %s" % settings.genotyping_db_path(),
              "reads filtering: host removal %s, trimming, deduplication and Merlin alignment on, recoding off"
              % ("on" if settings.host_index is not None else "off"),
              "genotyping: minimum reads %d, detection threshold %s" % (GENOTYPING_MIN_READS, GENOTYPING_THRESHOLD),
              "SNP calling: base quality %d, deduplication on; each sample's own genome and annotation"
              % SNP_BASE_QUALITY, ""]
    for env in ENVS:
        lock = os.path.join(settings.installation_directory, "envs", env + ".lock")
        try:
            with open(lock) as fh:
                text = fh.read()
        except OSError:
            text = "(not found)\n"
        lines.append("--- envs/%s.lock ---\n%s" % (env, text))
    with open(os.path.join(settings.out_dir, SETTINGS_NAME), "w") as fh:
        fh.write("\n".join(lines))


def _append_row(settings, row):
    with open(os.path.join(settings.out_dir, SUMMARY_NAME), "a") as fh:
        fh.write("\t".join(row) + "\n")
        fh.flush()


def _run_stage(stage, run, sample, settings, log):
    """One stage for one sample, in a fresh scratch folder inside its batch folder: its result, or
    None with the skip reason."""
    folder = stage_dir(settings, stage, sample.name)
    here = os.getcwd()
    try:
        with scratchfolder.fresh(folder, SCRATCH[stage]) as scratch:
            return run(sample, settings, folder, scratch, log), None
    except Skip as skip:
        return None, str(skip)
    except Exception as exc:   # a fault in the runner's own glue: that sample's stage fails, the run goes on
        log("\n%s: %s raised:\n%s" % (sample.name, stage, traceback.format_exc()))
        return batch.SampleResult(sample.name, ok=False, reason=batch.short_reason(exc)), None
    finally:
        os.chdir(here)


def run_all(settings, log=print, stages=None, command_line=None):
    """Run every sample in settings.reads_dir through the five stages, sample by sample (#234).

    The inputs are checked first: with any problem, nothing runs or is written (RunResult.problems).
    `stages` maps each stage to `run(sample, settings, folder, scratch, log) -> batch.SampleResult`
    (default: the real ones, STAGE_FUNCTIONS); a stage passes what it made to the next through the
    Sample. Gives the caller's working directory back."""
    problems = check_inputs(settings)
    if problems:
        return RunResult(problems, [], 1)
    if stages is None:
        stages = STAGE_FUNCTIONS
        ensure_tool_path(settings.installation_directory)   # as each *_batch does before its samples
    if command_line is None:
        command_line = " ".join(sys.argv)
    settings = dataclasses.replace(settings, out_dir=os.path.abspath(settings.out_dir))
    os.makedirs(settings.out_dir, exist_ok=True)
    write_run_settings(settings, command_line)
    with open(os.path.join(settings.out_dir, SUMMARY_NAME), "w") as fh:
        if settings.host_index is not None:
            fh.write("# host reads removed: yes (bowtie2 index %s)\n" % settings.host_index)
        else:
            fh.write("# host reads removed: no (--no-host-removal)\n")
        fh.write("sample\tstage\tresult\n")

    samples = [Sample(name, one, two) for name, one, two in read_pairs(settings.reads_dir)]
    results = {stage: {} for stage in STAGES}   # stage -> sample name -> SampleResult
    rows = []
    ok = True
    for sample in samples:
        outcome = {}   # stage -> "done", "FAILED" or "skipped"
        for stage in STAGES:
            if sample.no_reads is not None:   # a result, not a fault: the exit code is unaffected (#289)
                row = (sample.name, stage, "skipped (%s)" % sample.no_reads)
                rows.append(row)
                _append_row(settings, row)
                continue
            blocked = [need for need in NEEDS[stage] if outcome[need] != "done"]
            if blocked:
                text = "skipped (%s %s)" % (blocked[0], outcome[blocked[0]])
                outcome[stage] = "skipped"
            else:
                log("\n=== %s: %s ===\n" % (sample.name, stage))
                result, skipped = _run_stage(stage, stages[stage], sample, settings, log)
                if result is None:
                    text, outcome[stage] = "skipped (%s)" % skipped, "skipped"
                else:
                    results[stage][sample.name] = result
                    text, outcome[stage] = result_text(result), ("done" if result.ok else "FAILED")
            ok = ok and outcome[stage] == "done"
            row = (sample.name, stage, text)
            rows.append(row)
            _append_row(settings, row)

    for stage in STAGES:
        ran = results[stage]
        if stage == SNP_CALLING:
            for name, result in ran.items():
                batch.write_summary(stage_dir(settings, stage, name), [result])
        elif ran:
            os.makedirs(stage_dir(settings, stage), exist_ok=True)
            batch.write_summary(stage_dir(settings, stage), list(ran.values()))
    statistics = {(s.read1, s.read2): s.statistics for s in samples if s.statistics is not None}
    if statistics:
        fsettings = filtering_settings(settings, scratch_dir="")
        codes = readsfilteringpipeline.read_codes([(s.read1, s.read2) for s in samples], fsettings)
        readsfilteringpipeline.write_summary_table(stage_dir(settings, FILTERING), statistics, codes, fsettings)
    log("\nRun summary (%s):\n" % os.path.join(settings.out_dir, SUMMARY_NAME)
        + "".join("  %s\t%s\t%s\n" % row for row in rows))
    return RunResult([], rows, 0 if ok else 1)


# --- The real stages ------------------------------------------------------------------------------

GENOTYPING_MIN_READS = 10        # the window's defaults
GENOTYPING_THRESHOLD = 0.02
SNP_BASE_QUALITY = 30

# Each takes (sample, settings, folder: the stage's batch folder, scratch: a fresh scratch folder in it,
# log), calls its pipeline's `_one` with a full run's settings, and on success puts what it made on the
# sample for the next stage.

def _filtering(sample, settings, folder, scratch, log):
    fsettings = dataclasses.replace(filtering_settings(settings, scratch), batch_dir=folder)
    pair = (sample.read1, sample.read2)
    statistics = {}
    result = readsfilteringpipeline.filter_one(
        pair, readsfilteringpipeline.read_codes([pair], fsettings), fsettings, log, statistics)
    if result.ok:
        base = os.path.join(folder, sample.name + settings.filtered_suffix())
        sample.filtered = (base + "_1.fastq", base + "_2.fastq")
        sample.deduplicated = (base + "_dd_1.fastq", base + "_dd_2.fastq")
        sample.statistics = statistics.get(pair)
        sample.no_reads = result.no_reads
    return result


def _assembly(sample, settings, folder, scratch, log):
    """The deduplicated pair assembles; the pair before deduplication, beside it, fills (as
    make_confs.py would write the conf)."""
    plan, written = assemblyconf.confs_from_reads(list(sample.deduplicated), template=settings.assembly_template,
                                                  out=folder)
    if plan.problems:
        return batch.SampleResult(sample.name, ok=False, stage="making its conf", reason="; ".join(plan.problems))
    asettings = assemblypipeline.RunSettings(
        threads=settings.threads, memory_gb=settings.memory_gb, keep_intermediate=False,
        installation_directory=settings.installation_directory, batch_dir=folder)
    result = assemblypipeline.assemble_one(assemblyconf.load(written[0]), asettings, log)
    if result.ok:
        sample.genome = result.genome
    return result


def _genotyping(sample, settings, folder, scratch, log):
    gsettings = genotypingpipeline.RunSettings(
        batch_dir=folder, db_file=settings.genotyping_db_path(), min_reads=GENOTYPING_MIN_READS,
        detection_threshold=GENOTYPING_THRESHOLD, threads=settings.threads,
        installation_directory=settings.installation_directory, scratch_dir=scratch)
    return genotypingpipeline.genotype_one(sample.filtered, gsettings, log)


def _annotation(sample, settings, folder, scratch, log):
    if sample.genome is None:   # the template switched the final consensus off
        raise Skip("assembly delivered no genome")
    asettings = annotationpipeline.RunSettings(
        batch_dir=folder, installation_directory=settings.installation_directory, scratch_dir=scratch)
    result = annotationpipeline.annotate_one(sample.genome, asettings, log)
    if result.ok:
        base = os.path.join(folder, os.path.basename(sample.genome))
        sample.gff, sample.cds = base + "_annotation.gff", base + "_cds.fasta"
    return result


def _snp_calling(sample, settings, folder, scratch, log):
    ssettings = snpcallingpipeline.RunSettings(
        threads=settings.threads, base_quality=SNP_BASE_QUALITY, deduplication=True,
        reference_fasta=sample.genome, annotation_gff=sample.gff, cds_fasta=sample.cds, batch_dir=folder,
        installation_directory=settings.installation_directory, scratch_dir=scratch)
    return snpcallingpipeline.call_snps_one(sample.filtered, ssettings, log)


STAGE_FUNCTIONS = {FILTERING: _filtering, ASSEMBLY: _assembly, GENOTYPING: _genotyping,
                   ANNOTATION: _annotation, SNP_CALLING: _snp_calling}
