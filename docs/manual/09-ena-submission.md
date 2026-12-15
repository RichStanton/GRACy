# 9. ENA submission

## What it does

Journals expect sequencing reads to be in a public archive, with an accession number you can cite. This
module deposits read pairs in the **European Nucleotide Archive (ENA)**. You describe the samples in three
tables, and GRACy sends the descriptions and the reads, then collects the accession numbers.

ENA files what you submit at four levels. Each gets its own accession number:

| Level | What it is | Accession, for example |
|:---|:---|:---|
| **Project** (also called a study) | A collection, such as the samples of one paper. | `PRJEB12345` |
| **Sample** | The biological sample: one patient's isolate, and where it was taken. | `ERS1234567` |
| **Experiment** | How the sample was sequenced: the instrument and the library. | `ERX1234567` |
| **Run** | The read files themselves. | `ERR1234567` |

GRACy can register a new project and new samples, or use ones you registered earlier. It submits only
reads. To submit an assembled genome, use ENA's own tools.

**Always make a test submission first.** ENA has a test service that checks everything and gives accession
numbers, then discards it all within 24 hours. A test submission is the default.

## How it works

When you press **Submit**, GRACy checks your choices and [the tables](#what-submit-checks): each
sample's rows, its read files and, if you asked for new samples, its collection date and country. If
anything is missing or ENA would refuse it, it lists every problem and sends nothing. Then:

1. **If you asked for a new project,** it sends the first row of the project table to ENA, and gets the
   project's accession.
2. **For each sample in turn,** it:
   - registers the sample, from the sample's row in the sample table, if you asked for new samples
   - writes a description of the reads, called a *manifest*, from the sample's row in the reads table
   - runs **webin-cli**, ENA's submission program, which checks the read files, uploads them and submits
     them. ENA answers with the run and experiment accessions.
3. **As each accession arrives,** GRACy adds it to a table in the output folder.

One sample that fails doesn't stop the others. If the project can't be created, nothing is sent for any
sample.

For code-level detail, see [ARCHITECTURE.md](../../operations/architecture/ARCHITECTURE.md).

## Before you start

You need:

- **An ENA Webin account.** Register at the [Webin submission
  portal](https://www.ebi.ac.uk/ena/submit/webin/). Its name looks like `Webin-12345`.
- **An internet connection** that reaches `ebi.ac.uk`. webin-cli uploads the reads by FTP, which some
  institutions' networks block.
- **The reads, gzipped and in one folder.** See [The reads](#the-reads).
- **About 2 GB of free memory** for webin-cli.

## Walkthrough

This prepares a submission of the two samples in GRACy's `testDataset/reads` folder, and stops before
anything is sent. Their reads are simulated, so they don't belong in ENA, not even in a test.

1. Make a folder for the submission, such as `/home/ana/hcmv/ena`, with a folder called `reads` in it.
2. Put gzipped copies of the four test files in `reads`. In a terminal, in your GRACy folder:

   ```
   for f in merlin_1 merlin_2 merlinVar_1 merlinVar_2; do
       gzip -c testDataset/reads/$f.fastq > /home/ana/hcmv/ena/reads/$f.fastq.gz
   done
   ```

   This leaves the originals as they are. The samples are called `merlin` and `merlinVar`, from their
   file names.

3. Make the three tables, in a text editor or a spreadsheet program, saved as *tab-delimited text*. Put
   them in `/home/ana/hcmv/ena`. Each has a line of headings and then one row per sample.

   `project.txt`, describing the new project:

   | alias | name | title | description |
   |:---|:---|:---|:---|
   | GRACY_TEST | GRACy test | HCMV test reads from GRACy | Simulated reads of HCMV Merlin and of a variant of it, from the GRACy test dataset |

   `samples.txt`, describing the new samples. It has 15 columns, which are too many to show across the
   page, so here each line of the table is one column of the file, in order. In the file, the headings
   are its first line, and each sample is one line:

   | Heading | Sample 1 | Sample 2 |
   |:---|:---|:---|
   | alias | merlin | merlinVar |
   | center | MY-LAB | MY-LAB |
   | title | Simulated reads of HCMV Merlin | Simulated reads of a variant of HCMV Merlin |
   | taxonID | 10359 | 10359 |
   | scientificName | Human betaherpesvirus 5 | Human betaherpesvirus 5 |
   | location | United Kingdom | United Kingdom |
   | hostCommonName | human | human |
   | hostHealthState | not provided | not provided |
   | isolationSource | not provided | not provided |
   | sex | not provided | not provided |
   | hostScientificName | Homo sapiens | Homo sapiens |
   | collectorName | not provided | not provided |
   | collectingInstitution | My institute | My institute |
   | isolate | Merlin | MerlinVar |
   | collectionDate | not collected | not collected |

   `reads.txt`, describing the reads, shown the same way. As GRACy registers the project and the samples,
   their accessions aren't known yet, so the first two columns can hold anything, here `new`:

   | Heading | Sample 1 | Sample 2 |
   |:---|:---|:---|
   | projectAccession | new | new |
   | sampleAccession | new | new |
   | sampleAlias | merlin | merlinVar |
   | instrument | Illumina MiSeq | Illumina MiSeq |
   | insertSize | 300 | 300 |
   | librarySource | GENOMIC | GENOMIC |
   | librarySelection | RANDOM | RANDOM |
   | libraryStrategy | WGS | WGS |
   | fq1 | merlin_1.fastq.gz | merlinVar_1.fastq.gz |
   | fq2 | merlin_2.fastq.gz | merlinVar_2.fastq.gz |

4. In the launcher, click **ENA submission**.
5. Under **Samples to submit**, press **Open file**, go to `/home/ana/hcmv/ena/reads` and select all four
   files. The two samples appear in the list.
6. Leave **Create new project**, **Create new sample(s)** and **Test submission** at **Yes**.
7. Next to each of the three tables, press **Open file** and choose it.
8. Enter your Webin account name and password.
9. Under **Output folder**, press **Open folder**, and make and choose a new folder,
   `/home/ana/hcmv/ena/submission`.

The window now looks like this:

![The ENA submission window, ready for a test submission](img/ena-window.png)

**Stop here: don't press Submit with the test reads.** With your own reads, the next step is
**Submit**. The log window then shows each step:

```
Creating a new Project....
A project was created on ENA with the accession number: PRJEB99001
Creating a new sample for dataset merlinVar....
Sample created for dataset merlinVar with accession number: ERS9000002
Submitting reads for sample merlinVar....
Fastq files submitted!
Run accession number: ERR9000002
Experiment accession number: ERX9000002
```

and the same for `merlin`, ending with **2 of 2 samples completed**. These lines, and the files in
[Outputs](#outputs), come from a run of these files and tables with ENA replaced by a stand-in, so the
accession numbers are made up. Yours will differ.

## Inputs

### The reads

The reads must be gzipped pairs, named as in [chapter 3](03-launching-and-the-gui.md#how-read-files-are-paired)
with `.gz` at the end, such as `patient01_1.fastq.gz` and `patient01_2.fastq.gz`. **All of them must be in
one folder**: GRACy gives webin-cli the folder of the first pair you select.

**The part of the name before `_1` is the sample's name.** It must be the sample's alias in the tables, and
ENA shows it as the run's name. So name the files as you want the samples known.

**Which reads to submit:**

- **Remove human reads from clinical samples.** Human reads from a patient are personal data. Run [reads
  filtering](04-reads-filtering.md) with **Host reads removal**.
- **Otherwise, leave the reads as they came from the sequencer if you can.** ENA prefers reads that are
  not trimmed or deduplicated. With only host removal ticked, reads filtering gives `patient01_nh_1.fastq`.
- **Gzip a copy with the name you want**, which also removes the `_nh` ending:

  ```
  gzip -c patient01_nh_1.fastq > submit/patient01_1.fastq.gz
  gzip -c patient01_nh_2.fastq > submit/patient01_2.fastq.gz
  ```

### The tables

GRACy's `data` folder has a spreadsheet, `ENA submission worksheet.xlsx`, with an example and an
explanation of each column, and lists of the values ENA accepts. Its **Project**, **Sample** and **Reads**
tabs are the three tables. Its **Assembly and annotation** tab isn't used: GRACy doesn't submit genomes.

The rules for all three:

- Save each one as **tab-delimited text**. GRACy reads it as your spreadsheet program saves it: a value
  that the program put in quotes, such as one with a `"` in it, reaches ENA as you typed it.
- The first line is for headings. GRACy skips it, so the headings can say anything.
- The columns must be **in the order shown** in the walkthrough. GRACy goes by position, not by heading.
- **No blank lines.** GRACy stops reading at the first one, so the rows after it are ignored.
- Any characters are fine, including `&`, `<`, `>`, quotes and accented letters. A line break inside a
  cell becomes a space.
- Save as UTF-8 if your program offers it. Excel's own tab-delimited text, which isn't UTF-8, works too.
- Values ENA chooses from a list, such as the instrument, must be spelled exactly as in its list.
- **One row per sample** in each table. A sample with two rows is refused, as its reads would be
  submitted twice.

**The project table** is needed only with **Create new project** = Yes. GRACy uses its first row:

| Column | What to put |
|:---|:---|
| alias | One word that is your name for the project. It must be new to your Webin account. |
| name | A short name. |
| title | A short description, as ENA shows it. |
| description | A longer description. |

**The sample table** is needed only with **Create new sample(s)** = Yes. It needs a row for every sample
you submit, with all 15 columns:

| Column | What to put |
|:---|:---|
| alias | The sample's name, from its file names. It must be new to your Webin account. |
| center | Your centre's short name. |
| title | A short description of the sample. |
| taxonID | `10359`, ENA's number for HCMV. |
| scientificName | `Human betaherpesvirus 5`. |
| location | The country the sample comes from, spelled as in [ENA's list](https://www.ebi.ac.uk/ena/browser/view/ERC000011), such as `United Kingdom` (not `UK`). |
| hostCommonName | `human`. |
| hostHealthState | The patient's state, such as `congenitally infected infant`, or `not provided`. |
| isolationSource | Where in the body the sample was taken, such as `urine`. |
| sex | The patient's sex, or `not provided`. |
| hostScientificName | `Homo sapiens`. |
| collectorName | Who took the sample, or `not provided`. |
| collectingInstitution | The institution that took the sample. |
| isolate | The isolate's name. |
| collectionDate | When the sample was taken: `2019-03-15`, `2019-03` or `2019`. If it isn't known, `not collected`, `not provided` or `restricted access`. |

**ENA requires the collection date and the country** for every new sample. GRACy checks both before it
sends anything, and lists every sample whose date or country ENA would refuse, with what to change.

**Write the date as text.** A spreadsheet saves a cell it thinks is a date in your computer's own style,
such as `15/03/2019`, which ENA refuses. GRACy doesn't guess what such a date means, because `03/04/2019`
could be March or April. Format the column as text before typing, as it is in the worksheet.

If a table of yours has 14 columns, from before GRACy asked for the date, add the 15th.

**The reads table** is always needed. It needs a row for every sample you submit:

| Column | What to put |
|:---|:---|
| projectAccession | The project's accession, such as `PRJEB12345`. Ignored with **Create new project** = Yes. |
| sampleAccession | The sample's accession, such as `ERS1234567`. Ignored with **Create new sample(s)** = Yes. |
| sampleAlias | The sample's name, from its file names. |
| instrument | The sequencer, such as `Illumina MiSeq`. |
| insertSize | The average fragment length, such as `300`. |
| librarySource | Usually `GENOMIC`. |
| librarySelection | How the library was made, such as `RANDOM`, or `Hybrid Selection` for target enrichment. |
| libraryStrategy | Usually `WGS`. |
| fq1, fq2 | The names of the two read files, without their folder. |

The tables can hold samples that you don't select, so one set of tables can serve a whole project.

### What Submit checks

Before anything is sent, GRACy checks the rows it will use: the project table's first row, if you asked
for a new project, and each selected sample's rows. Rows for samples you didn't select aren't checked.

- **Each sample has a row** in the reads table, and in the sample table if you asked for new samples.
  Only one.
- **Each row has all its columns:** 4 in the project table, 15 in the sample table, 10 in the reads
  table. A column after the last is allowed only if it is empty.
- **The cells ENA needs are filled:** all four in the project table; the first six and the collection
  date in the sample table; every one in the reads table, except an accession GRACy is creating. The
  sample table's other columns may be empty.
- **Both read files** a reads-table row names are in the folder you chose the reads from.
- **The collection date and the country** are forms ENA accepts (see [the sample
  table](#the-tables)).

If anything is wrong, GRACy sends nothing and lists every problem, with the table, the row as your
spreadsheet numbers it, and the sample. Press **Show Details** to see the list:

```
The tables need fixing: nothing was sent.

Sample table, row 2 (patient01): no collection date. Put it in column 15, or "not collected" if it isn't known.
Reads table, row 3 (patient02): no instrument (column 4).
Reads table: no row for sample patient03.
```

Fix the tables, save them, and press **Submit** again.

## Settings

| Setting | Filled in as | What it does |
|:---|:---|:---|
| **Samples to submit** | (empty) | The read pairs. Press **Open file** to choose them. |
| **Create new project** | Yes | Registers a project from the project table. Choose **No** to add to a project you already have, whose accession is then in the reads table. |
| **Create new sample(s)** | Yes | Registers each sample from the sample table. Choose **No** for samples you already registered, whose accessions are then in the reads table. |
| **Test submission** | Yes | Uses ENA's test service. See [below](#test-and-real-submissions). |
| **Project info table** | (empty) | The project table. |
| **Samples info table** | (empty) | The sample table. |
| **Read datasets info table** | (empty) | The reads table. |
| **ENA username** | (empty) | Your Webin account, such as `Webin-12345`. |
| **ENA password** | (empty) | Its password. GRACy shows it as `<hidden>` in every log, and saves it nowhere. |
| **Output folder** | (empty) | Where the record of the submission goes. It must not hold an earlier submission's records. |

**With Create new project = Yes, every batch makes a new project.** Use it for the first batch only. For
later batches, choose No and put the project's accession in the reads table.

The settings apply to the whole batch. To submit some samples that are registered already and some that
aren't, make two batches.

### Test and real submissions

| | Test submission = Yes | Test submission = No |
|:---|:---|:---|
| ENA's service | The test service | The real one |
| What ENA checks | Everything | Everything |
| Accession numbers | Given, but not real | Real |
| What is kept | Nothing: discarded within 24 hours | Everything |

**Never cite an accession number from a test submission.** When the test works, submit the same samples
again with **Test submission** = No, into a new, empty output folder. The real service has never seen the
test's aliases, so you can use the same tables.

A real submission can't be undone from GRACy. ENA keeps a new project private until its release date,
which you can change in the Webin portal.

### The output folder

The output folder is the record of what you sent and what ENA answered, which can't be made again. So GRACy
refuses a folder that already holds an earlier submission's accession table or receipts:

```
This folder already holds an ENA submission's records.
```

Choose a new folder for each batch. GRACy makes it if it doesn't exist.

## Outputs

Everything goes into the output folder. The walkthrough's batch gives:

| File | What it is |
|:---|:---|
| `accessionNumbersTable.txt` | **The accession numbers** of each sample, its run and its experiment. See [below](#the-accession-table). |
| `projectReceipt` | ENA's answer to the new project, with its accession. |
| `merlin_sampleReceipt.txt` | ENA's answer to the new sample. |
| `merlin_fastqReceipt.txt` | What webin-cli printed: the check of the reads, and the run and experiment accessions. |
| `project.xml`, `merlin_sample.xml`, `submission.xml` | What GRACy sent to register the project and the sample. |
| `merlin_manifestFile.txt` | What GRACy gave webin-cli to describe the reads. |
| `merlin_logFile.txt`, `merlin_tools.log` | The log, and every command run with what it printed. |
| `project_logFile.txt`, `project_tools.log` | The same for the new project. |
| `batch_summary.txt` | How each sample ended. |

The files that start with `merlin` come once for each sample. Those of the project and the samples are
there only if GRACy registered them. A real submission also leaves a `reads` folder, with webin-cli's own
reports.

A failed sample leaves `merlin_FAILED`, which says why ([chapter
3](03-launching-and-the-gui.md#finding-out-why-a-sample-failed)).

## Reading the results

### The accession table

`accessionNumbersTable.txt` has a line for each sample, with its alias and its sample, run and experiment
accessions. From the walkthrough's files:

```
SampleAlias	SampleAccession	RunAccession	ExperimentAccession
merlinVar	ERS9000002	ERR9000002	ERX9000002
merlin	ERS9000001	ERR9000001	ERX9000001
```

The samples are in the order they were submitted, which is the order of the list in the window.

**The project's accession isn't in it.** Look for `accession="PRJEB…"` in `projectReceipt`.

GRACy updates the table as each accession arrives. If the batch stops part way, the table holds the
accessions so far:

- **A sample with all three** was submitted.
- **A sample with only its sample accession** was registered, but its reads weren't submitted. It failed,
  or the batch was stopped during its upload.
- **A sample with no accession at all** may still have been registered. This happens when the batch is
  stopped just after the sample was registered. Look in its `…_sampleReceipt.txt`: if that has `accession="ERS…"`, ENA registered the sample.

**`…_sampleReceipt.txt` always has a registered sample's accession**, even when the table doesn't.

What to cite depends on the journal: usually the project's accession, and sometimes also the samples' or
the runs'.

### When a sample fails

The batch summary gives the reason, and the stage it failed in:

| Stage | Reason | What to do |
|:---|:---|:---|
| sample registration | `ENA's receipt has no sample accession for …` | ENA refused the sample. Its receipt, `…_sampleReceipt.txt`, says why. |
| reads submission | `java exited 2` or `java exited 3` | webin-cli refused the reads or their description. The `…_FAILED` file shows its error lines, such as a read file that is empty or isn't FASTQ. |

**To submit a failed sample again,** use a new, empty output folder. First look in the failed batch's
`…_sampleReceipt.txt` for its accession, as the table can lack it. If it has one, the sample is
registered, and ENA refuses an alias that is already registered in your account.
So choose **Create new sample(s)** = No, and put the accession in the reads table. Do the same for the
project.

### When nothing is submitted

If the tables need fixing, GRACy says so before it sends anything: see [What Submit
checks](#what-submit-checks).

If the project can't be created, GRACy stops before any sample, with a message such as:

```
The project could not be created: nothing was submitted.
```

`project_logFile.txt` and `project_tools.log` say why, and `projectReceipt` holds ENA's answer. A wrong
username or password is one reason.

### Stopping a batch

[Ctrl-C in the terminal](03-launching-and-the-gui.md#stopping-a-batch) stops the batch, but anything
already sent to ENA stays there. The accession table and the receipts list what was sent.
