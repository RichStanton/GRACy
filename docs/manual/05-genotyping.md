# 5. Genotyping

## What it does

Most of the HCMV genome is nearly the same in every strain. A few genes are not: they come in distinct
versions, called **genotypes**, which are numbered `G1`, `G2` and so on. Genotyping finds which version
of 13 of these hypervariable genes each sample carries:

*RL5A, RL6, RL12, RL13, UL1, UL9, UL11, UL20, UL73, UL74, UL120, UL139* and *UL146*

Together, the 13 genotypes work like a fingerprint of the strain. They show whether two samples could
hold the same strain, and whether one sample holds more than one. GRACy saves them as an **ID card** for
each sample. It works directly on the reads, so you don't need to assemble a genome first.

## How it works

GRACy comes with a database of short sequences, each 17 bases long, called **k-mers**. Each is typical
of one genotype of one gene. For each sample, GRACy:

1. checks the reads, as in [reads filtering](04-reads-filtering.md#the-reads)
2. removes duplicate read pairs
3. aligns the reads to the Merlin reference, to measure the average coverage
4. counts how often each k-mer of the database occurs in the reads
5. finds the reads that hold each genotype's k-mers, and decides which genotypes are really there.

A genotype is reported, or **called**, only if it passes all of these tests:

- **Each k-mer must be in enough reads.** A k-mer counts only if it occurs more than 10 times (the
  **Minimum number of reads** setting). Sequencing errors rarely repeat that often.
- **Enough different k-mers must be found**: at least 2, and at least 1% of the k-mers the database has
  for that genotype. One stray k-mer is not enough.
- **It must have a large enough share** of the gene's matching reads: at least 1% (the **Minimum
  genotype share** setting).

Both 1% limits are low on purpose, so that a strain that makes up a small part of a sample can still be
seen.

For code-level detail, see [ARCHITECTURE.md](../../operations/architecture/ARCHITECTURE.md).

## Walkthrough

This uses the two samples in GRACy's `testDataset/reads` folder. The reads of `merlin` come from the
Merlin reference strain. Those of `merlinVar` come from a copy of Merlin with about 3,900 single-base
changes. It takes about half a minute.

1. Make a new folder for the results, such as `/home/ana/hcmv/genotypes`.
2. In the launcher, click **Genotyping**.
3. Press **Select files**, go to `testDataset/reads` in your GRACy folder and select all four files. The
   two samples appear in the list.
4. Under **Output folder**, press **Open folder** and choose the folder you made.
5. Leave the other settings as they are.

The window now looks like this:

![The genotyping window, ready to run the walkthrough](img/genotyping-window.png)

6. Press **Genotype!** and wait for the message **2 of 2 samples completed**.
7. Open `merlin_1_IDCard.txt` in the output folder. A spreadsheet program shows it best.

The file has no headings. These are its lines for four of the genes, with the headings added:

| Gene | Genotype | Share | Reads | K-mers |
|:---|:---|:---|:---|:---|
| rl5a | G1 | 1.0 | 121 | 5 |
| rl12 | G8 | 1.0 | 1122 | 685 |
| ul73 | G4D | 1.0 | 187 | 12 |
| ul146 | G2 | 1.0 | 383 | 199 |

Every gene has one genotype, with a share of 1.0, which is 100%. All 13 are the known genotypes of
Merlin.

Now open `merlinVar_1_IDCard.txt`. Twelve genes have the same genotypes as `merlin`, but `ul73` has
nothing after its name. The changes in `merlinVar` broke every k-mer of `G4D`, so GRACy makes no call
rather than guess.

To compare the two samples in a picture:

8. Press **Plot**, and select both `IDCard.txt` files.
9. Type a name, such as `strains`, and press **OK**. The plot is saved as `strains.png` in the output
   folder.

![The plot of the two ID cards](img/genotyping-plot.png)

[The plot](#the-plot) explains how to read it.

## Inputs

Genotyping takes the same paired reads as reads filtering: uncompressed `.fastq` or `.fq` files, [named
in pairs](03-launching-and-the-gui.md#how-read-files-are-paired). Use the reads that reads filtering
made *before* deduplication, such as `sample_nh_tr_1.fastq` and `sample_nh_tr_2.fastq`. Genotyping
removes duplicates itself.

**Aim for an average coverage of at least 40.** Below that, GRACy gives a [warning](#warnings), because a
second strain can be missed while every gene still has a genotype. In our tests, a strain that made up 20%
of the sample was reported at 40-fold coverage but missed at 25, and one that made up 30% was missed at 15.

With even less coverage, genes go missing from the ID card. We tried it by using fewer and fewer of the
`merlin` reads:

| Average coverage | Genes with a genotype |
|:---|:---|
| 127 | 13 of 13 |
| 25 | 13 of 13 |
| 13 | 11 of 13 |
| 6 | 2 of 13 |
| 3 | none |

The log window and the saved log both give the sample's average coverage, in the line "Average coverage
for deduplicated reads".

## Settings

The settings already filled in suit most samples.

| Setting | Filled in as | What it does |
|:---|:---|:---|
| **Output folder** | (empty) | Where the results go. Results of the same sample that are already there are replaced. |
| **kmer database** | `mainDB_seqs_filtered.txt` | The k-mers to look for. See [below](#the-k-mer-database). |
| **Minimum genotype share** | 0.01 | The smallest share of a gene's matching reads that a genotype can have and still be reported. Enter a number from 0 to 1: 0.01 is 1%. See [below](#minimum-genotype-share). |
| **Minimum number of reads** | 10 | A k-mer counts only if it occurs *more* than this many times. |
| **Number of threads** | 8 | How many processor cores to use. Don't enter more than your computer has. |

Genotyping needs little memory: about 0.4 GB for the test samples, and 1.1 GB for a clinical sample of 6
million read pairs.

### Minimum number of reads

This setting, more than any other, decides how small a part of the sample can still be seen. A higher
number gives safer calls but hides minor strains. For example, in a sample with 124-fold coverage and 30%
of a second strain, the default of 10 shows both strains in all 10 genes where they differ. At 50, the
second strain **disappears completely**, and the sample looks like a single strain.

A lower number shows smaller strains, and also more errors. If you lower it because the coverage is
poor, treat the calls as provisional.

### Minimum genotype share

A genotype with a smaller share of the gene's matching reads than this is left off the ID card, and the
shares of the others are worked out again without it. The log names it: `ul9: G4 dropped, share 0.003,
below 0.01`. The sample's coverage makes no difference.

The default of 0.01 leaves out very small shares, which may be only errors. It removed nothing real from
our [mixtures](#is-it-a-mixed-infection), where the smallest real share was 0.017. At 0.02, two real
genotypes of the 10% mixture were lost. Enter 0 to report every share.

**ID cards from older versions of GRACy can differ in their small second genotypes.** This setting used
to be called **Minimum genotype frequency**, and counted reads against the sample's coverage. So the
same share could be reported in one sample and hidden in another with higher coverage. To compare old
samples with new ones, genotype the old ones again.

### The k-mer database

Press **Change DB** to choose another database. GRACy opens the folder of its own databases, but yours
can be anywhere. Of the files in that folder, only two are databases:

- `mainDB_seqs_filtered.txt`, the normal choice, with ambiguous and some other k-mers removed
- `mainDB_seqs.txt`, the same database before they were removed.

To use your own, make a text file with a heading line and then one line for each genotype, with three
columns separated by tabs: the gene, the genotype, and its k-mers separated by commas. Each k-mer must
be 17 bases long. The genes must be among the 13, in small letters, such as `ul73`. Don't leave blank
lines, because GRACy stops reading at the first one. **Plot** can draw only the genotype names in its
legend.

## Outputs

All results go straight into the output folder, each name starting with the name of the read 1 file. A
sample with the files `merlin_1.fastq` and `merlin_2.fastq` gives:

| File | What it is |
|:---|:---|
| `merlin_1_IDCard.txt` | The ID card: the genotypes of the 13 genes. |
| `merlin_1_logFile.txt` | The log. It gives the average coverage, and how many reads matched *every* genotype in the database, including those not called. |
| `merlin_1_tools.log` | Every command run, with what it printed. |
| `batch_summary.txt` | How each sample of the batch ended, with any warnings. |
| *name*`.png` | The plot, if you made one. |

A failed sample leaves `merlin_1_FAILED` instead of an ID card ([chapter
3](03-launching-and-the-gui.md#finding-out-why-a-sample-failed)).

## Reading the results

### Warnings

A sample with a warning is complete and has an ID card, but you should check it. A sample can have more
than one. They are in the batch summary and the sample's log.

| Warning | What it means | What to do |
|:---|:---|:---|
| **low coverage (13.1-fold, below 40)** | There are few reads, so some genotypes, or a second strain, could be missed. | Treat the ID card as incomplete, and don't conclude from it that the sample has only one strain. To be sure, sequence it more deeply. |
| **no call in 4 of 13 genes (ul9, ul11, ul20, ul73)** | 3 or more genes have no genotype. | If the coverage is low too, that is the likely reason. If not, the reads may cover only parts of the genome: look at the [coverage plot](04-reads-filtering.md#the-coverage-plot) from reads filtering. |
| **likely mixed infection** | At least 2 genes have a clear second genotype. | See [below](#is-it-a-mixed-infection). |
| **no reads match HCMV (Merlin)** | There is no virus in the reads. The ID card lists the genes with no genotypes. | This is what a negative control should give. In any other sample, check that you chose the right files. |

### The ID card

Each line is one gene. After its name come four values for each genotype called:

| Value | What it tells you |
|:---|:---|
| **Genotype** | The version of the gene, such as `G4D`. |
| **Share** | The part of the gene's matching reads that match this genotype, from 0 to 1. |
| **Reads** | The matching reads of *all* the genotypes called in this gene, added together. |
| **K-mers** | How many different k-mers of this genotype were found. |

If a gene has two genotypes, the second one's four values follow on the same line. They are in no
special order, so the first isn't always the main one. Compare the shares.

**A gene with nothing after its name** has no call. If only one or two genes are empty, the strain may have
a version that the database doesn't cover well, or may lack the gene. If 3 or more are, GRACy gives a
[warning](#warnings): there is probably too little virus in the sample.

**The number of k-mers** differs greatly between genotypes, because the database has few for some and
hundreds for others. So 5 for `rl5a` `G1` is nearly all there are (6), and no reason for doubt. Be more
careful with a small number when the same genotype has many in your other samples.

### Is it a mixed infection?

A sample with one strain should have one genotype in each gene. If **at least 2 genes each have a second
genotype with a share of 0.10 or more**, GRACy gives the sample a warning, "likely mixed infection", and
names those genes. The sample still completes, and you get its ID card as usual.

To show what to expect, we mixed the reads of Merlin with those of a clinical strain, PAV11, at an
average coverage of about 125. The two differ in 10 of the 13 genes.

| PAV11 in the mixture | Genes showing both strains | Shares of PAV11 | Warning |
|:---|:---|:---|:---|
| 30% | 10 | 0.14–0.38 | Yes |
| 15% | 10 | 0.06–0.18 | Yes |
| 10% | 10 | 0.02–0.13 | Yes |
| 5% | 4 | 0.02–0.08 | **No** |

This shows three things:

- **The shares are rough.** They vary from gene to gene, and are often lower than the true proportion.
  Use several genes together to judge it.
- **No warning doesn't prove a single strain.** Look for small second genotypes on the ID card too. The
  end of the log lists every gene that has one. At lower coverage, even a larger second strain can be
  missed, so GRACy warns of any coverage below 40.
- **Second genotypes in several genes** are strong evidence. One in a single gene is weak evidence.

A warning can also mean contamination between samples. Before you conclude that a patient has a mixed
infection, check whether the second strain matches another sample from the same laboratory or sequencing
run.

Take care with the later modules too. The genome assembled from a mixed sample can combine parts of both
strains, or [hold a region twice](06-de-novo-assembly.md#mixed-infections), and SNP calling will find the differences between them.

### Comparing samples

Two samples with a **different** genotype in a gene that is clear in both hold different strains. Two
samples with the **same** 13 genotypes may hold the same strain, but this isn't proof: in the
walkthrough, `merlinVar` differs from `merlin` at about 3,900 positions, and none of its genotypes shows
it. Compare the assembled genomes to be sure.

### The plot

![The plot of a sample with one strain (outer ring) and a mixed sample (inner ring)](img/genotyping-plot-mixed.png)

Each ring is a sample. The names are listed on the right, starting with the outermost ring. Each ring
has a block for each gene, and the colour gives the genotype.

- **Compare strains** by looking along a gene from one ring to the next. Here the samples agree in
  *RL5A*, *RL6* and *UL11*.
- **A block in two colours** is a gene with two genotypes, and the length of each colour is its share.
  The inner ring, `sample2`, is the 30% mixture above.
- **A gap** is a gene with no call, like *UL73* in the inner ring of the walkthrough's plot.

A few colours look alike, such as those of `G2B` and `G4D`. No gene has both, so check the gene, or the
ID card.

You can plot ID cards from several batches together, with as many samples as you like, although many
rings are hard to read. A new plot with the same name replaces the old one.
