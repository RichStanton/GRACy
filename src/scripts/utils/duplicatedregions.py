"""Check an assembled genome for a duplicated region: one it holds twice, one copy after the other (#282).

A mixed infection's genome can hold both strains' versions of a region in a row. Where the strains
differ a lot, stage 3 can place a piece of each. No virus has that order, and annotation would take
some of the region's genes from one copy and some from the other. Stage 6 calls `check_duplicates` on
the delivered genome and writes `warning_lines` to logFile.log; the genome itself isn't changed.

Two checks, because neither finds everything:

- **Against Merlin:** MIN_REGION bp or more of Merlin, outside its own repeats, covered by two
  separate stretches of the genome. This misses a region where the strain is too unlike Merlin to align,
  as RL12 often is.
- **By genotype:** one of the 13 hypervariable genes in two places, each holding at least half of a
  genotype's k-mers. This misses a region without one of those genes.

Only copies in the same direction count: laboratory strains such as AD169 really have a region twice, in
opposite directions. The limits flag 1 of the 320 genomes in hcmv_genomes.fasta (#282).
"""

import collections

import genomeends
from toolrunner import ToolError

# Merlin's own repeats: TRL, the internal repeats (IRL and IRS, 194,344-197,626) and TRS.
REPEATS = [(1, genomeends.TRL_END), (194000, 198000), (genomeends.TRS_START, 235646)]
MIN_HIT = 500          # an alignment to Merlin counts from this length...
MIN_IDENTITY = 80.0    # ...and this % identity
MIN_OVERLAP = 500      # bp of Merlin two alignments must share to be two copies
MIN_REGION = 1000      # bp of Merlin found twice, in all, that is reported

KMER_DATABASE = "src/scripts/genotyping/kmerDB/mainDB_seqs_filtered.txt"
MIN_COVERAGE = 0.5     # a gene is in a place that has this share of a genotype's k-mers...
MIN_KMERS = 2          # ...and at least this many
MAX_SPACING = 1000     # k-mers further apart than this are in different places
MIN_APART = 500        # bp between the middles of a gene's two places

COMPLEMENT = str.maketrans("ACGT", "TGCA")

# Positions are (start, end), 1-based inclusive. `reference` is in Merlin, `first` and `second` in the genome.
Region = collections.namedtuple("Region", "reference first second")
# first, second: each a Place.
Gene = collections.namedtuple("Gene", "name first second")
Place = collections.namedtuple("Place", "start end genotype coverage")
# bases: bp of Merlin found twice; failures: why a check couldn't run, one text each.
Duplicates = collections.namedtuple("Duplicates", "regions bases genes failures")


def check_duplicates(genome_path, runner):
    """Look for duplicated regions in the genome in `genome_path`; returns Duplicates.

    Best effort: the genome is already delivered, so a check that can't run (a tool fails, a file can't
    be read) is listed in `failures` instead of raising, and the other one still counts.
    """
    failures = []

    def attempt(how, check, nothing):
        try:
            return check(genome_path, runner)
        except ToolError as exc:
            reason = ("%s exited %s" % (exc.tool, exc.returncode) if exc.returncode is not None
                      else "%s not installed" % exc.tool)
        except (OSError, ValueError) as exc:
            reason = "%s: %s" % (type(exc).__name__, exc)
        failures.append("%s (%s)" % (how, reason))
        return nothing

    regions, bases = attempt("against Merlin", _regions_twice, ([], 0))
    genes = attempt("by genotype", _genes_twice, [])
    return Duplicates(regions, bases, genes, failures)


# --- Against Merlin --------------------------------------------------------------------------

_Hit = collections.namedtuple("_Hit", "start end ref_start ref_end forward genome_row ref_row")


def _hits(genome_path, runner):
    out = runner.run("blastn", "-task", "blastn", "-query", genome_path,
                     "-subject", runner.installation_directory + genomeends.REFERENCE,
                     "-outfmt", "6 qstart qend sstart send pident length qseq sseq")
    hits = []
    for line in out.splitlines():
        qs, qe, ss, se, pident, length, qseq, sseq = line.split("\t")
        qs, qe, ss, se = int(qs), int(qe), int(ss), int(se)
        if int(length) >= MIN_HIT and float(pident) >= MIN_IDENTITY:
            hits.append(_Hit(qs, qe, min(ss, se), max(ss, se), ss < se, qseq, sseq))
    return sorted(hits)


def _shared(a, b):
    """bp the (start, end) ranges a and b have in common."""
    return max(0, min(a[1], b[1]) - max(a[0], b[0]) + 1)


def _genome_range(hit, reference):
    """The genome positions of a hit's part that aligns to the Merlin range `reference`."""
    inside = []
    g = hit.start - 1
    r, step = (hit.ref_start - 1, 1) if hit.forward else (hit.ref_end + 1, -1)
    for genome_base, ref_base in zip(hit.genome_row, hit.ref_row):
        g += genome_base != "-"
        r += step * (ref_base != "-")
        if reference[0] <= r <= reference[1]:
            inside.append(g)
    return inside[0], inside[-1]


def _union(ranges):
    """The bp covered by the (start, end) ranges, outside Merlin's repeats."""
    total, reached = 0, 0
    for start, end in sorted(ranges):
        start = max(start, reached + 1)
        if start <= end:
            total += end - start + 1 - sum(_shared((start, end), r) for r in REPEATS)
            reached = end
    return total


def _regions_twice(genome_path, runner):
    """([Region, ...], bp of Merlin in them); ([], 0) if that is under MIN_REGION."""
    hits = _hits(genome_path, runner)
    regions = []
    for i, a in enumerate(hits):
        for b in hits[i + 1:]:
            reference = max(a.ref_start, b.ref_start), min(a.ref_end, b.ref_end)
            if a.forward != b.forward or reference[1] < reference[0]:
                continue
            # Genome bases in both alignments are one copy, aligned two ways (a short tandem repeat).
            if _union([reference]) - _shared((a.start, a.end), (b.start, b.end)) >= MIN_OVERLAP:
                regions.append(Region(reference, _genome_range(a, reference), _genome_range(b, reference)))
    bases = _union(r.reference for r in regions)
    return (sorted(regions), bases) if bases >= MIN_REGION else ([], 0)


# --- By genotype -----------------------------------------------------------------------------

def _kmer_database(path):
    """{(gene, genotype): number of k-mers}, {k-mer: [(gene, genotype, k-mer, forward), ...]}, k-mer length."""
    sizes, index, length = {}, {}, 0
    with open(path) as fh:
        next(fh, None)   # the column names
        for line in fh:
            gene, genotype, kmers = line.rstrip("\n").split("\t")[:3]
            kmers = {k for k in kmers.split(",") if k}
            sizes[gene, genotype] = len(kmers)
            for kmer in kmers:
                length = len(kmer)
                index.setdefault(kmer, []).append((gene, genotype, kmer, True))
                index.setdefault(kmer.translate(COMPLEMENT)[::-1], []).append((gene, genotype, kmer, False))
    if not index:
        raise ValueError("no k-mers in " + path)
    return sizes, index, length


def _split_places(found):
    """Split one genotype's [(position, k-mer), ...], in order, into places: at a long stretch without any,
    or where a k-mer comes back (a second copy close by)."""
    places, first_seen = [], {}
    for position, kmer in found:
        if (not places or position - places[-1][-1][0] > MAX_SPACING
                or position - first_seen.get(kmer, position) >= MIN_APART):
            places.append([])
            first_seen = {}
        places[-1].append((position, kmer))
        first_seen.setdefault(kmer, position)
    return places


def _genes_twice(genome_path, runner):
    """[Gene, ...], one for each gene in two places, in genome order."""
    sizes, index, length = _kmer_database(runner.installation_directory + KMER_DATABASE)
    sequence = genomeends.read_fasta(genome_path).upper()
    found = {}   # (gene, genotype, forward): [(position, k-mer), ...]
    for i in range(len(sequence) - length + 1):
        for gene, genotype, kmer, forward in index.get(sequence[i:i + length], ()):
            found.setdefault((gene, genotype, forward), []).append((i + 1, kmer))

    by_gene = {}   # (gene, forward): [(middle, Place), ...]
    for (gene, genotype, forward), kmers in found.items():
        for place in _split_places(kmers):
            distinct = len({kmer for _, kmer in place})
            coverage = distinct / sizes[gene, genotype]
            if distinct >= MIN_KMERS and coverage >= MIN_COVERAGE:
                start, end = place[0][0], place[-1][0] + length - 1
                by_gene.setdefault((gene, forward), []).append(
                    ((start + end) / 2, Place(start, end, genotype, coverage)))

    genes = []
    for (gene, _), places in by_gene.items():
        places.sort()
        pairs = [(a, b) for i, (middle_a, a) in enumerate(places) for middle_b, b in places[i + 1:]
                 if middle_b - middle_a >= MIN_APART and not _shared(a[:2], b[:2])]
        if pairs:   # the best supported pair, if there are more than two places
            first, second = max(pairs, key=lambda pair: min(pair[0].coverage, pair[1].coverage))
            genes.append(Gene(gene.upper(), first, second))
    return sorted(genes, key=lambda gene: gene.first)


# --- What the user sees ----------------------------------------------------------------------

NOT_CHECKED = "duplicated regions not checked"
HEADER = "WARNING! Regions in the genome twice, in the same direction (possible mixed infection):\n"


def _names(genes):
    names = [gene.name for gene in genes]
    return " and ".join([", ".join(names[:-1])] + names[-1:] if len(names) > 1 else names)


def summary_warnings(found):
    """The batch summary's phrases (#123): what is in the genome twice, or that a check couldn't run.
    [] when both ran and found nothing."""
    if found.regions:
        what = "%.1f kb in the genome twice" % (found.bases / 1000)
        if found.genes:
            what += ", including " + _names(found.genes)
    elif found.genes:
        what = _names(found.genes) + " in the genome twice"
    else:
        return [NOT_CHECKED] if found.failures else []
    return [what + ": possible mixed infection"]


def _range(positions):
    return "{:,}-{:,}".format(*positions)


def warning_lines(found):
    """logFile.log's block: a header, then a line for each region (Merlin's positions and both of the
    genome's), each gene and each check that couldn't run. [] when both ran and found nothing."""
    lines = ["Merlin %s: at %s and at %s in the genome\n" % tuple(map(_range, region)) for region in found.regions]
    lines += ["%s: at %s (%s) and at %s (%s) in the genome\n"
              % (name, _range(a[:2]), a.genotype, _range(b[:2]), b.genotype) for name, a, b in found.genes]
    header = HEADER if lines else "WARNING! The genome was not fully checked for duplicated regions:\n"
    lines += ["could not check %s\n" % failure for failure in found.failures]
    return [header] + lines if lines else []
