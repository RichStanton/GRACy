# 1. What GRACy is

GRACy-NG is a new generation of GRACy (Genome Reconstruction and Annotation of Cytomegalovirus), and this
manual calls it GRACy for short. It takes Illumina paired-end reads from
human cytomegalovirus (HCMV) samples through to annotated genomes. It cleans the reads, identifies the
strain, assembles the genome, annotates its genes, finds variants, and submits the reads to the
European Nucleotide Archive (ENA).

It is for virologists and other wet-lab scientists who have sequenced HCMV and don't want to run two
dozen command-line tools by hand. Each task is a window: you choose files, set a few options and press
a button. GRACy runs the bioinformatics tools, checks that each one worked, and tells you which samples
need attention.

GRACy is built for HCMV only. Its reference sequences, gene models and genotype database all describe
HCMV, so it won't give meaningful results for another virus. It runs on Linux
([chapter 2](02-installing.md)).

## The six modules

| Module | You give it | You get |
|:---|:---|:---|
| [Reads filtering](04-reads-filtering.md) | Raw read pairs (FASTQ) | Cleaned read pairs, coverage plots, a summary table |
| [Genotyping](05-genotyping.md) | Read pairs (FASTQ) | An ID card per sample: the genotype of 13 hypervariable genes |
| [De novo assembly](06-de-novo-assembly.md) | Cleaned read pairs and a `.conf` file per sample | A genome per sample (FASTA) |
| [Annotation](07-annotation.md) | Genomes (FASTA) | Genes (GFF), coding sequences and proteins (FASTA), and notes on unusual genes |
| [SNP calling](08-snp-calling.md) | Read pairs, and a reference genome with its annotation and coding sequences | Variants (VCF), their effects on proteins, the alignment (BAM) |
| [ENA submission](09-ena-submission.md) | Gzipped read pairs, and tables describing the project, samples and reads | The reads in ENA, and a table of accession numbers |

## How they fit together

The modules pass files to each other, not data in memory, so you can stop after any of them, or start
in the middle with files from elsewhere. A full analysis usually runs like this:

1. **Reads filtering** removes human reads, adapters and duplicates.
2. **Genotyping** shows which strain a sample carries, and whether it looks like a mixed infection. That
   is worth knowing before assembly, which gives one genome per sample however many strains are in it.
3. **Assembly** builds the genome from the cleaned reads.
4. **Annotation** finds the genes in that genome.
5. **SNP calling** compares reads with a genome. Use the Merlin reference to see how a sample differs from
   it, or the sample's own genome and annotation to see the variation within the sample.
6. **ENA submission** deposits the reads.

Steps 1 to 5 can also run as [one command](11-running-the-whole-pipeline.md), with no windows.
Submission always stays a separate step, because it publishes your data.

## A few words used throughout

- A **sample** is one set of reads, usually one read pair: `S12_1.fastq` and `S12_2.fastq` are the sample
  `S12`.
- A **batch** is all the samples you select for one run of a module. They are processed one after
  another.
- The **batch folder** is where a batch's results go.
- **Merlin** is the HCMV reference strain (NC_006273.2). GRACy comes with its genome, in
  `data/merlinReference/`, and uses it wherever it needs a reference.

## The test dataset

`testDataset/reads/` holds two small samples to try GRACy with. Their reads are simulated, so the right
answers are known: `merlin` comes from the Merlin genome, and `merlinVar` from a copy of it with 4,000
SNPs added. The walkthroughs in this manual use them.

## Origins

GRACy was created by Salvo Camiolo, and the original is at
[github.com/salvocamiolo/GRACy](https://github.com/salvocamiolo/GRACy). GRACy-NG is
[a fork](https://github.com/RichStanton/GRACy-NG) of it, maintained separately, with its own version numbers,
starting again at 1. The version you have is in `pyproject.toml` in the GRACy folder.
[Chapter 12](12-differences-from-upstream.md) is for readers who know the original. GRACy is free
software under the GPL-3.0 licence (`license.txt`).

## Citing GRACy

If you use GRACy-NG in a publication, please cite both the paper that describes GRACy and GRACy-NG, the
version you used:

- Camiolo S, Suárez NM, Chalka A, Venturini C, Breuer J, Davison AJ. GRACy: A tool for analysing human
  cytomegalovirus sequence data. *Virus Evolution* 7(1): veaa099 (2021).
  [https://doi.org/10.1093/ve/veaa099](https://doi.org/10.1093/ve/veaa099)
- Camiolo S, Stanton R, Keddie I. GRACy-NG — Genome Reconstruction and Annotation of Cytomegalovirus, a
  fork of GRACy, at [https://github.com/RichStanton/GRACy-NG](https://github.com/RichStanton/GRACy-NG). Give the
  version you used, from `pyproject.toml`; if you used it between versions, give the output of `git log -1 --format='%h %cs'` in the GRACy folder, which names the exact
  commit.

The paper describes the original GRACy. Where your results depend on something this fork changed
([chapter 12](12-differences-from-upstream.md)), cite the fork for it.
