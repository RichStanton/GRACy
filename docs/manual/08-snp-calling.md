# 8. SNP calling

## What it does

SNP calling compares a sample's reads with a genome, and lists every place where some or all of the reads
have a different base. Each of these differences is a **SNP** (single nucleotide polymorphism). For each one
you get:

- its position, and the two bases
- its **frequency**: the share of the reads that have the new base
- its effect on the protein, if it is in a gene.

The genome you compare with is the **reference genome**. Your choice decides what the SNPs mean:

| Reference genome | What the SNPs show |
|:---|:---|
| Merlin, or another sample's genome | How this strain differs from that one. Most SNPs have a frequency near 100%. |
| The sample's own genome, from [assembly](06-de-novo-assembly.md) | The variation *within* the sample, such as a second strain or a new mutation. Most SNPs have a low frequency. |

SNP calling only finds single-base changes. **It doesn't report inserted or deleted bases.**

## How it works

For each sample, GRACy:

1. **Checks the inputs.** The reads are checked as in [reads filtering](04-reads-filtering.md#the-reads).
   The reference genome, its annotation and its coding sequences [must belong
   together](#the-three-reference-files).
2. **Cleans the reads.** It removes adapters, exact duplicate pairs, low-quality ends and [poly-G
   tails](#poly-g-tails). It then leaves out [pairs with a read shorter than 80 bases](#short-reads).
3. **Aligns the reads** to the reference genome.
4. **Marks duplicates,** unless you turn this off. These are pairs that align to exactly the same place, so
   they are probably copies of one piece of DNA. They are ignored from here on.
5. **Calls the SNPs.** A program called LoFreq looks at each position, and asks whether the different bases
   there could all be sequencing errors. It uses the quality of every base to decide.
6. **Counts the usable reads** at each position, and [warns](#how-much-coverage-you-need) if too many
   positions have too few to find a SNP.
7. **Works out the effects.** For each SNP in a gene, GRACy changes that base in the gene's codon, and
   compares the amino acids before and after.

A SNP is reported only if it passes LoFreq's own filters. The position must have at least 10 usable reads,
and the new base mustn't be found mostly in reads from one strand, which is a typical sign of an error.

Your reference genome file is never changed. GRACy works on a copy, so the file can be in a folder that you
can't write to.

For code-level detail, see [ARCHITECTURE.md](../../operations/architecture/ARCHITECTURE.md).

## Walkthrough

This compares both test samples with the `merlin` genome. It uses the reads from [chapter 4's
walkthrough](04-reads-filtering.md#walkthrough), the genome from [chapter
6's](06-de-novo-assembly.md#walkthrough) and the annotation from [chapter
7's](07-annotation.md#walkthrough). It takes about a minute and a half.

1. Make a new folder for the results, such as `/home/ana/hcmv/snps`.
2. In the launcher, click **SNP calling**.
3. Press **Select files**, go to `/home/ana/hcmv/filtered` and select the four files from *before*
   deduplication: `merlin_tr_1.fastq`, `merlin_tr_2.fastq`, `merlinVar_tr_1.fastq` and
   `merlinVar_tr_2.fastq`.
4. Choose the three reference files, each with its **Open file** button:
   - **CDS fasta file**: `merlin_genome.fasta_cds.fasta`, in `/home/ana/hcmv/annotation`
   - **Annotation gff file**: `merlin_genome.fasta_annotation.gff`, in the same folder
   - **Genome fasta file**: `merlin_genome.fasta`, in `/home/ana/hcmv/assembly`.
5. Under **Output folder**, press **Open file** and choose the folder you made.
6. Set **Number of threads** to 4, and leave the other settings as they are.

![The SNP calling window, ready to run the walkthrough](img/snpcalling-window.png)

7. Press **Run**, and wait for the message **2 of 2 samples completed**.

Open `merlin_tr_snpTable.txt` in the output folder. It has headings and nothing else: these reads come from
this genome, so there are no SNPs.

Now open `merlinVar_tr_snpTable.txt`. A spreadsheet program shows it best. These are four of its 3,277
lines:

| Gene | PosGenome | PosGene | RefCodon | AltCodon | RefAA | AltAA | merlinVar_tr |
|:----|:--------|:------|:-------|:-------|:-----|:-----|:----------|
| RL1 | 1443 | 78 | CAC | CAT | H | H | 100.0 |
| RL1 | 1625 | 260 | TTT | TAT | F | Y | 100.0 |
| UL55 | 82115 | 2674 | AAA | TAA | K | * | 100.0 |
| UL97 | 141854 | 58 | GGC | TGC | G | C | 100.0 |

The first changes the codon but not the amino acid. The second and the fourth change the amino acid. The
third turns an amino acid into a stop codon, so it cuts *UL55* short.

GRACy found 3,918 SNPs in `merlinVar`, and 3,195 of them are in genes. To check them, we compared the two
genomes directly. Outside the genome's repeats, they differ at 3,893 positions, and GRACy found every one.
The other 25 SNPs are explained in [SNPs in the repeats](#snps-in-the-repeats).

`merlinVar` isn't a real virus: it was made by changing bases of Merlin at random. So 121 lines of its table
are new stop codons. A real strain has very few.

## Inputs

### The reads

SNP calling takes paired reads in uncompressed `.fastq` or `.fq` files, [named in
pairs](03-launching-and-the-gui.md#how-read-files-are-paired). Use the reads that reads filtering made
*before* deduplication, such as `sample_nh_tr_1.fastq` and `sample_nh_tr_2.fastq`. SNP calling removes
duplicates itself.

**SNP calling is strict about names.** Use only letters without accents, digits, `.`, `_` and `-` in the
names of the read files, the folders they are in, and the reference genome file. Otherwise the sample can
fail, often with a message that doesn't mention the name, such as `lofreq exited 1 in stage SNP calling`.

### Short reads

Reads of 100 bases or more work. After cleaning, **a pair is left out if either read is shorter than 80
bases.** So reads of 80 bases or less give few SNPs or none, and the sample completes with a [warning that
coverage is low](#how-much-coverage-you-need).
Reads that trimming has shortened to under 80 bases are left out too.

We tried it by cutting the `merlinVar` reads to 100 bases: GRACy found 3,922 SNPs, including all 3,893
known ones, as with the full-length reads. Older versions found none ([see below](#results-from-older-versions-of-gracy)).

### Poly-G tails

Some sequencers, such as Illumina's NextSeq and NovaSeq, read "no signal" as a G. So a read can end in a run
of Gs that aren't in the virus: a **poly-G tail**. Aligned, those Gs would look like SNPs. GRACy finds
each read's tail and removes it, and nothing else: the longest stretch at its end, of at least 10 bases,
that is at least 90% G. Runs of C are removed the same way.

The sample's log says how many reads had one, for example:

```
poly-G/C tails: 58 reads trimmed (29 G, 29 C), 0 pairs left under 80 bases and removed
```

In three real samples, after the other cleaning, at most 1 read in 200 had a tail. On the two from NextSeq
machines the tails were long, 36 to 105 bases on average; on the one from a MiSeq they were short, 13 to
21 bases.

### How much coverage you need

**A SNP can only be found where at least 10 usable reads cover it.** Usable reads are the ones LoFreq
counts, and below 10 it reports nothing. So **GRACy warns when more than 5% of the reference has fewer than
10 usable reads:**

```
low coverage: 8% of the reference has fewer than 10 usable reads, where no SNP can be found
```

The sample completes, and its SNPs are real, but SNPs in those parts of the reference are missing. If no read
aligns at all, the warning is instead `no reads match the reference (merlin_reference.fasta)`.

**Aim for an average coverage of at least 30,** as reads filtering reports it, and more if you are looking
for [rare variants](#rare-variants). We tried it by keeping every second, fourth, eighth and sixteenth pair
of the `merlinVar` reads:

| Average coverage | Usable reads, median | Under 10 usable reads | SNPs found, of 3,893 | Warning |
|:---|:---|:---|:---|:---|
| 127 | 114 | 0% | 3,893 | none |
| 63 | 57 | 0% | 3,893 | none |
| 32 | 28 | 0.1% | 3,893 | none |
| 16 | 14 | 10% | 3,671 | low coverage |
| 8 | 7 | 82% | 1,051 | low coverage |

Not every read counts. A pair counts only if its two reads align facing each other, and **the piece of DNA
that they come from is no longer than 1,000 bases**. Pieces shorter than a read count too, though their two
reads run past each other. At 127-fold coverage, a typical SNP has 125 reads behind it. If your library has
longer pieces, you need more coverage.

The sample's log always gives the usable reads, warning or not. It has the median for the whole reference,
how much has fewer than 10, each low-coverage stretch, and each gene with bases in one:

```
median 14 usable reads per base; 8% of the reference (18,911 bases) has fewer than 10
low-coverage stretch merlinGenome:1-169, 169 bases
low-coverage stretch merlinGenome:171-171, 1 base
...
UL55: 423 of 2,724 bases under 10 usable reads
```

A stretch of one or a few bases is usually a place where some reads have a low-quality base. The ends of the
genome usually have one, as the reads run out there.

**Against another strain, the genes that differ from it count too.** Reads from a part of the sample's genome
that is too unlike the reference don't align, so no SNP can be found there either. Against Merlin, this was
4 to 5% of the reference in three well-covered clinical samples, mostly in its most variable genes, such as
*RL13*, *UL1*, *UL9*, *UL11* and *UL146*. A strain more unlike Merlin can go over 5% and warn with plenty of
reads. The gene lines in the log show which genes it is, and the median shows whether the reads are deep
enough.

Against the sample's own genome, as when you [run the whole pipeline](11-running-the-whole-pipeline.md), the
reads align almost everywhere, so the share shows the depth alone. The same three samples had 0.2 to 2.6%.
Any `N` bases in the genome count as low coverage, as no read aligns there.

### The three reference files

The genome, the annotation and the coding sequences must belong to each other. The easiest way to be sure is
to [annotate](07-annotation.md) the genome with GRACy, and use the two files that it makes.

To compare with Merlin, first annotate GRACy's copy of it: `data/merlinReference/hcmv_genome.fasta` in your
GRACy folder. Use a reference genome with only one sequence, because some of the results don't name the
sequence that a SNP is in.

Before it aligns any reads, GRACy looks up each gene in the genome, at the position that the annotation
gives. It compares the gene with its sequence in the coding sequences file.

**If fewer than half of the genes match, the sample fails:**

```
the annotation and coding sequences don't belong to this reference genome: 0 of 169 genes match
```

Even a tiny difference between two genomes does this. The message above came from using the annotation of
the assembled `merlin` genome with GRACy's own copy of Merlin. They are the same strain, but the assembled
genome is one base shorter, so every gene is in a different place.

**If only a few genes differ, the sample completes with a warning** that names them:

```
2 genes differ from the coding sequences file: UL1, UL2
```

The effects are worked out from the genome at the annotation's positions. So if the genome and the
annotation belong together, the effects are right, even in the genes that are named. Check that you chose
the right coding sequences file. Annotations from older versions of GRACy can also cause this warning. If
so, annotate the genome again.

## Settings

The settings already filled in suit most samples.

| Setting | Filled in as | What it does |
|:--------|:-----|:--------------------|
| **Input file** | (empty) | The reads. Selecting again replaces the list. |
| **CDS fasta file** | (empty) | The coding sequences of the reference genome's genes. They are used only to check that the three files belong together. |
| **Annotation gff file** | (empty) | The positions of the reference genome's genes. |
| **Genome fasta file** | (empty) | The reference genome. |
| **Output folder** | (empty) | Where the results go. Results of the same sample that are already there are replaced. |
| **Number of threads** | 1 | How many processor cores to use. One test sample took 48 seconds with 1 thread and 25 with 8. The results are the same. |
| **Base quality cutoff** | 30 | Bases with a lower quality than this are ignored. See [below](#base-quality-cutoff). |
| **Perform deduplication** | Yes | Whether to mark and ignore pairs that align to exactly the same place. See [below](#perform-deduplication). |

SNP calling needs little memory: about 1.1 GB for each test sample.

**Run one SNP calling batch at a time.** Two windows running at once can mix up their temporary files.

### Base quality cutoff

A quality of 30 means that the sequencer expects 1 error in 1,000 such bases. Values from 0 to 40 can be
chosen, with those below 30 at the end of the list.

This setting makes little difference to SNPs with a high frequency. It matters for rare ones, and 30 was the
best of the four values we tried. This is how many SNPs were found when the `merlinVar` reads made up 5% of
a sample:

| Base quality cutoff | SNPs found, of 3,921 |
|:---|:---|
| 20 | 3,034 |
| **30** | **3,093** |
| 38 | 2,442 |
| 40 | 487 |

The cutoff decides which SNPs are found. The frequencies in the output files count every base at the
position, whatever its quality.

### Perform deduplication

Copies of one piece of DNA aren't independent evidence, and can make an error look like a real variant. So
leave this at **Yes** for ordinary sequencing.

Choose **No** if your library was made from PCR amplicons. There, many different pieces of DNA start and end
at the same places, so nearly all the reads would be taken for duplicates.

**No doesn't keep every duplicate.** Pairs with exactly the same sequence are always removed, in step 2 of
[How it works](#how-it-works). So in amplicon data, the frequencies are less reliable whichever you choose.

## Outputs

All results go straight into the output folder, each name starting with the sample's. The sample `merlin_tr`
gives:

| File | What it is |
|:---|:---|
| `merlin_tr_snpTable.txt` | **The SNP table:** the SNPs that are in genes, and their effects. Start here. |
| `merlin_tr_SNPs.vcf_snpEffect.txt` | The same SNPs, with more detail. |
| `merlin_tr_SNPs.vcf_snpFreq.txt` | **Every SNP,** in genes or not, with its frequency. |
| `merlin_tr_SNPs.vcf` | Every SNP in the standard VCF format, for use in other programs. |
| `merlin_tr_alignment_sorted.bam` | The alignment: the reads that the SNPs were called from. |
| `merlin_tr_alignment_sorted.bam.bai` | The index of the alignment. Genome viewers need it, so keep the two together. |
| `merlin_tr_logFile.txt` | The log: how many genes matched, the [usable reads](#how-much-coverage-you-need), and when each step ran. |
| `merlin_tr_tools.log` | Every command run, with what it printed. |
| `batch_summary.txt` | How each sample of the batch ended, with any warnings. |

A failed sample leaves `merlin_tr_FAILED` ([chapter
3](03-launching-and-the-gui.md#finding-out-why-a-sample-failed)). If you see that *and* a SNP table, the
table is from an earlier run. The sample may also leave a folder of temporary files, such as
`merlin_tr_4864985345_tempFolder`, in the folder you started GRACy from. You can delete it once nothing is
running.

### The SNP table

There is one line for each gene that a SNP is in, in the order of the genome:

| Column | What it tells you |
|:---|:---|
| **Gene** | The gene. |
| **PosGenome** | The position in the reference genome. |
| **PosGene** | The position in the gene's coding sequence, counting from its start and leaving out introns. |
| **RefCodon**, **AltCodon** | The codon in the reference genome, and with the SNP. |
| **RefAA**, **AltAA** | The amino acid of each codon. `*` is a stop codon. |
| *the sample's name* | The frequency, as a percentage. |

Some genes overlap, so a SNP in both has two lines.

### The effects file

`…_snpEffect.txt` has the same lines, with these extra columns:

| Column | What it tells you |
|:---|:---|
| **Strand** | The strand that the gene is on. |
| **Coverage** | The number of reads used for the frequency. |
| **RefBase**, **TargetBase** | The base in the reference genome, and the new one, **as the gene reads**. |

Some other columns have different names here: **Position** is the position in the genome,
**RelativePosition** is the position in the gene, and **Target** is used in place of *Alt*.

In a gene on the minus strand, the bases are the opposite ones of the pair to those in the frequency file
and the VCF. For example, the *UL55* SNP at 82115 is `A` to `T` here, and `T` to `A` in those files. It is
the same SNP.

### The frequency file

`…_snpFreq.txt` lists every SNP, with its position, the two bases, the coverage, and the frequencies of the
reference base and of the new one. **Use this file, or the VCF, to see SNPs that aren't in a gene.**

### The VCF file

This is the most complete record, and the one to share. The last column has the numbers behind each SNP:

```
DP=35;AF=0.742857;SB=25;DP4=0,8,17,10
```

| Value | What it tells you |
|:---|:---|
| `DP` | The coverage. |
| `AF` | A frequency from 0 to 1, as LoFreq works it out. **It reads lower than the frequencies in the other files.** LoFreq counts only the new bases at or above the [base quality cutoff](#base-quality-cutoff), but divides by every base. Here one of the 27 new bases is under the cutoff, so `AF` says 74% where the other files say 77%. In the test data, a SNP that every read has shows as about 91%. Use the other files for frequencies. |
| `SB` | The strand bias. 0 means none. |
| `DP4` | Four numbers of reads: the reference base on the forward and the reverse strand, then the new base on each. |

The `QUAL` column says how sure LoFreq is of the SNP. Higher is surer.

### The alignment

Open the `.bam` file in a genome viewer such as IGV, along with the reference genome, to look at the reads
behind a SNP. Duplicates are still in this file, but marked, and IGV hides them. The file also has the pairs
that LoFreq didn't count, so it can show more reads than the SNP's coverage.

## Reading the results

### No SNPs, or very few

An empty table is the right answer if the reads and the reference genome come from the same strain. **A
sample with too few usable reads gives an empty or a short table too,** but with a warning. We ran a sample
of random sequences, with no virus in it: it completed with no SNPs, and the warning `no reads match the
reference (merlin_reference.fasta)`.

So trust an empty or a short table only if the sample has no [low coverage
warning](#how-much-coverage-you-need). Even then, check the log for genes with bases under 10 usable reads:
a SNP in those bases can't be found.

### What the effects mean

| In the table | What it means |
|:---|:---|
| **RefAA** and **AltAA** are the same | The protein doesn't change. |
| They differ | One amino acid is replaced. |
| **AltAA** is `*` | A new stop codon, which cuts the protein short. |
| **RefAA** is `*` | The stop codon is lost, so the protein gets longer. |
| **PosGene** is 1, 2 or 3 | The change is in the start codon, so the protein may not be made, even if only one amino acid seems to change. |
| `N_containing_codon` | GRACy can't tell, usually because the codon has an `N` in the reference genome. |

**Each SNP is judged on its own.** If two SNPs are in the same codon, each line shows the effect of one of
them alone, and neither may be what the virus really has. In the walkthrough, *UL5* has the codon `GCT` (A)
with SNPs at 14529 and 14530. The table gives `GAT` (D) for one and `GCA` (A) for the other. Together they
make `GAA`, which is E. So look for lines of one gene whose positions are 1 or 2 bases apart.

**A SNP that isn't in the table may still be in a gene.** [Pseudogenes and incomplete
genes](07-annotation.md#the-annotation-file) have no effects, so their SNPs are only in the frequency file
and the VCF. In the walkthrough, *UL128* is one, because it is broken in Merlin.

### Rare variants

A low frequency means that only part of the virus in the sample has the new base. To show what can be seen,
we mixed the reads of the two test samples, at an average coverage of 127:

| `merlinVar` in the mixture | SNPs found, of 3,921 | Typical frequency |
|:---|:---|:---|
| 50% | 3,899 | 50% |
| 20% | 3,895 | 20% |
| 10% | 3,873 | 10% |
| 5% | 3,093 | 5% |
| 2% | 767 | 4% |
| 1% | 121 | 3% |

This shows three things:

- **What is reported can be trusted more than what isn't.** None of these mixtures gave a false SNP. But
  these are simple test reads, and real samples have more errors, above all in long runs of one base.
- **Below about 5%, most variants are missed.** A variant that isn't reported may still be there. To see rarer
  ones, sequence more deeply. The median usable reads in the sample's log shows how deep yours is:
  `merlinVar` alone, at an average coverage of 127, has 114.
- **The lowest frequencies are too high.** A rare variant is only reported where, by chance, more reads than
  usual have it. So a reported 3% can really be 1%. From about 5% up, the typical frequency is the real
  share.

A single frequency is rough: in the 20% mixture, they went from 9% to 32%. Use several SNPs together to
judge the size of a minor strain.

Hundreds of SNPs with similar low frequencies, all over the genome, suggest [a mixed
infection](05-genotyping.md#is-it-a-mixed-infection) or contamination. A few SNPs, in one or two genes, look
more like new mutations, such as drug resistance.

### SNPs in the repeats

Parts of the HCMV genome are there twice: the sequences at its two ends have copies near position 195,000. A
read from one copy can be aligned to the other. So **if the two copies in a sample differ, both seem to have
a mixture of two bases.**

This explains the 28 extra SNPs in the walkthrough. The random changes in `merlinVar` made its copies
different, and these SNPs have frequencies from 64% to 95%. Don't take SNPs like these as
evidence of a mixed infection.

### SNPs against the sample's own genome

When the reference is the sample's own genome, expect few SNPs. The `merlinVar` reads gave 17 against their
own assembled genome, all in the repeats.

A SNP with a frequency **above 50%** here means that most of the reads disagree with the assembled genome.
In the repeats, this is usually the effect described above. Anywhere else, suspect a mistake in the
assembly, and look at the alignment there.

### Results from older versions of GRACy

**If you have SNP tables or effects files from an older version, run SNP calling again.** Five things were
wrong:

- **The effects in some genes were wrong**: all those on the minus strand that have introns. In Merlin, these
  are *UL29, UL36, UL37, UL89, UL119, UL122, UL123* and *UL131A*.
- **SNPs at the first or the last base of a gene could be missing,** so a lost start or stop codon could go
  unnoticed.
- **The first column of the effects file had no name,** so each of the other names was one column out. It is
  now called `Gene`.
- **The last 40 bases of every read were removed.** Reads shorter than 120 bases gave no SNPs at all, with no
  warning, and longer ones lost a quarter or more of their coverage. So rarer variants, and SNPs in samples
  with little coverage, were missed. At a quarter of `merlinVar`'s coverage, 2,809 of its 3,893 known SNPs
  were found; in a mixture with 5% `merlinVar`, 1,248.
- **About half the read pairs didn't count:** those from pieces of DNA over 500 bases long, and those whose
  two reads ran past each other. Even after the 40 bases were kept, a quarter of `merlinVar`'s coverage found
  3,761 of its 3,893 known SNPs, where all are found now; the mixture with 5% `merlinVar` found 1,621, where
  3,093 are found now.

The first three changed only the effects. The last two changed the alignments, and so the SNPs and their
frequencies too.
