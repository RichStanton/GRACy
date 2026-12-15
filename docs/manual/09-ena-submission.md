# 9. ENA submission

## What it does

ENA submission sends your read pairs to the **European Nucleotide Archive (ENA)**, the public archive where
journals expect sequencing data to be deposited. ENA gives each thing it accepts an **accession**, a
permanent identifier that you quote in a paper:

| Accession | Starts with | What it identifies |
|:---|:---|:---|
| Project | `PRJEB` | Your study. All the samples of a paper usually go into one project. |
| Sample | `ERS` | One biological sample, such as one patient's isolate. |
| Experiment | `ERX` | How one sample was sequenced: the instrument and the library. |
| Run | `ERR` | The read files themselves. |

GRACy can register a new project and new samples for you, then upload each sample's reads. At the end, one
table lists every sample's accessions.

**It only submits reads.** Genomes and annotations from [assembly](06-de-novo-assembly.md) and
[annotation](07-annotation.md) aren't sent. Submit those through ENA's own tools.

**Every submission can first be made as a test.** A **test submission** goes to ENA's test server. It is
checked just as a real one is, and then thrown away within 24 hours. Nothing in it becomes public. This is
the window's starting choice, and you should always make one before a real submission.

## How it works

You describe your project, your samples and your reads in three tables. For each batch, GRACy:

1. **Checks your choices.** It runs nothing if a table, your username or password, or the output folder is
   missing. It also refuses an output folder that already holds the records of a submission (see
   [Outputs](#outputs)).
2. **Registers the project,** if you asked for a new one. If this fails, the batch stops and nothing else
   is sent.
3. For each sample in turn:
   - **Registers the sample,** if you asked for new samples, using its row of the samples table.
   - **Writes a manifest:** a short file that tells ENA which project and sample the reads belong to, how
     they were sequenced, and the names of the two read files. It comes from the sample's row of the reads
     table.
   - **Uploads the reads** with ENA's own program, *webin-cli*. ENA checks the files, and answers with the
     run and experiment accessions.
4. **Writes the accession table** as each accession arrives, so it is up to date even if the batch stops.

Each sample is matched to its rows in the tables **by its name**. The name comes from the read files, as
[chapter 3](03-launching-and-the-gui.md#how-read-files-are-paired) explains: `S12_1.fastq.gz` and
`S12_2.fastq.gz` are the sample `S12`.

Your password is never written to a file or a log: wherever a command is recorded, it shows as `<hidden>`.

For code-level detail, see [ARCHITECTURE.md](../../operations/architecture/ARCHITECTURE.md).

## Before you start

You need:

- **A Webin account.** Register at ENA's Webin portal. Your username looks like `Webin-12345`. The same
  username and password work for test and real submissions.
- **An internet connection.** This is the only module that uses one.
- **The read files, gzipped and in one folder.** Submit the raw reads, as they came from the sequencer, not
  the [filtered](04-reads-filtering.md) ones: ENA archives the original data. If your files aren't gzipped,
  compress them with `gzip`.
- **The three tables,** described next.

### The three tables

Each table is a plain text file with **one header line, then one line per item, with the columns separated
by tabs**. GRACy reads the columns by their order, not their headings, so keep them in the order below.

The spreadsheet `data/ENA submission worksheet.xlsx`, in your GRACy folder, has an example and an
explanation of each column, and lists the values that ENA accepts for the reads table's instrument and
library columns. To make a table from it, copy the header row and your rows to a new sheet, and save that as
**Text (Tab delimited)**. Then open the file in a text editor to check it.

**Keep the tables plain:**

- **No blank lines** between rows. GRACy stops reading at the first blank line, so any rows after it are
  ignored.
- **Don't use `&`, `<`, `>` or `"` in any value.** GRACy doesn't yet convert them into the form that ENA's
  files need, so ENA can't read a project or sample that has them. Write "and" instead of `&`.
- **Nothing that could identify a patient.** Everything in the project and samples tables becomes public
  when your project is released.

**The project table** is needed only to create a new project. GRACy uses its first row, and ignores any
others.

| Column | What it is | Walkthrough |
|:-----|:------------|:------|
| 1. Alias | A one-word name for the project, unique in your Webin account. | `HCMV_TEST_STUDY` |
| 2. Name | A short name. | `HCMV test genomes` |
| 3. Title | A one-line description. | `Two HCMV Merlin read datasets` |
| 4. Description | A longer description: what was sequenced, and why. | `The GRACy test dataset: reads simulated from the HCMV strain Merlin and a variant of it.` |

**The samples table** is needed only to create new samples. It has one row for each sample:

| Column | What it is | Walkthrough (`merlin`) |
|:-----|:------------|:------|
| 1. Sample alias | **The sample's name, as GRACy gets it from the read files.** ENA keeps it as the sample's alias, which must be unique in your Webin account. | `merlin` |
| 2. Centre name | Your institute or lab. | `MY-LAB` |
| 3. Title | A short description of the sample. | `HCMV Merlin reads` |
| 4. Taxon ID | `10359` for HCMV. | `10359` |
| 5. Scientific name | `Human betaherpesvirus 5` for HCMV. | `Human betaherpesvirus 5` |
| 6. Geographic location | The country the sample comes from. | `United Kingdom` |
| 7. Host common name | | `human` |
| 8. Host health state | | `not provided` |
| 9. Isolation source | Such as `blood` or `urine`. | `not provided` |
| 10. Host sex | | `not provided` |
| 11. Host scientific name | | `Homo sapiens` |
| 12. Collector name | | `not provided` |
| 13. Collecting institution | | `My Institute` |
| 14. Isolate | The isolate's name. | `Merlin` |

ENA accepts `not provided` where you don't know or can't give a value.

**The reads table** is always needed. It has one row for each sample:

| Column | What it is | Walkthrough (`merlin`) |
|:-----|:------------|:------|
| 1. Project accession | The project's accession, if it already exists. With **Create new project** set to Yes, this is ignored, so put `-`. | `-` |
| 2. Sample accession | The sample's accession, if it already exists. With **Create new sample(s)** set to Yes, this is ignored, so put `-`. | `-` |
| 3. Sample alias | **The sample's name, as GRACy gets it from the read files.** | `merlin` |
| 4. Instrument | The sequencer, such as `Illumina MiSeq` or `NextSeq 500`. | `Illumina MiSeq` |
| 5. Insert size | The average length of the DNA fragments, in bases. | `500` |
| 6. Library source | Usually `GENOMIC`. | `GENOMIC` |
| 7. Library selection | How the DNA was selected: `RANDOM` for none, `Hybrid Selection` for target enrichment, `PCR` for amplicons. | `RANDOM` |
| 8. Library strategy | Usually `WGS`, or `AMPLICON` for amplicons. | `WGS` |
| 9. Read 1 file | The name of the first read file, without its folder. | `merlin_1.fastq.gz` |
| 10. Read 2 file | The name of the second. | `merlin_2.fastq.gz` |

**The files that are uploaded are the ones named in columns 9 and 10,** taken from the folder of the files
you select. The files you select only decide which samples are submitted. So check that the names in the
table are right.

## Walkthrough

This makes a test submission of both test samples, registering a new project and two new samples. It needs
your Webin username and password.

We ran it without contacting ENA, with GRACy's test stand-ins for ENA's server and for webin-cli. **So the
accessions shown below were made up by those stand-ins.** Yours will be different, but look the same.

1. Make a folder for the reads, such as `/home/ana/hcmv/ena-reads`, and put gzipped copies of the test reads
   in it. In a terminal, from your GRACy folder:

   ```
   for f in merlin_1 merlin_2 merlinVar_1 merlinVar_2; do
       gzip -c testDataset/reads/$f.fastq > /home/ana/hcmv/ena-reads/$f.fastq.gz
   done
   ```

   Each sample has 100,000 read pairs, and each file is about 10 MB.

2. Make the three tables in `/home/ana/hcmv/ena-tables`, as `project.txt`, `samples.txt` and `reads.txt`.
   Use the values in the last column of the [tables above](#the-three-tables). The rows for `merlinVar`
   are the same as those for `merlin`, except:
   - in the samples table, the title is `HCMV Merlin variant reads` and the isolate is `MerlinVar`
   - in the reads table, the files are `merlinVar_1.fastq.gz` and `merlinVar_2.fastq.gz`.
3. In the launcher, click **Read submission**.
4. Next to **Samples to submit**, press **Open file**, go to `/home/ana/hcmv/ena-reads` and select all four
   files. The list shows `merlinVar` and `merlin`, in that order.
5. Leave **Create new project**, **Create new sample(s)** and **Test submission** at **Yes**.
6. Choose the three tables, each with its **Open file** button.
7. Enter your Webin username and password.
8. Under **Output folder**, press **Open folder** and choose a new, empty folder, such as
   `/home/ana/hcmv/ena-submission`.

![The ENA submission window, ready to run the walkthrough](img/dbsubmission-window.png)

9. Press **Submit**, and wait for the message **2 of 2 samples completed**.

The log area shows each step. Here, the lines with your settings and the blank lines are left out:

```
Creating a new Project....
A project was created on ENA with the accession number: PRJEB99001
Creating a new sample for dataset merlinVar....
Sample created for dataset merlinVar with accession number: ERS9000002
Submitting reads for sample merlinVar....
Fastq files submitted!
Run accession number: ERR9000002
Experiment accession number: ERX9000002
Creating a new sample for dataset merlin....
Sample created for dataset merlin with accession number: ERS9000001
Submitting reads for sample merlin....
Fastq files submitted!
Run accession number: ERR9000001
Experiment accession number: ERX9000001
The new project's accession number is in projectReceipt; the samples' are in accessionNumbersTable.txt.
```

Now open `accessionNumbersTable.txt` in the output folder:

| SampleAlias | SampleAccession | RunAccession | ExperimentAccession |
|:---|:---|:---|:---|
| merlinVar | ERS9000002 | ERR9000002 | ERX9000002 |
| merlin | ERS9000001 | ERR9000001 | ERX9000001 |

This test submission is thrown away within 24 hours, along with its accessions.

How long a real batch takes depends mostly on the size of your files and your connection: each sample's
reads must be uploaded, and ENA checks every read. GRACy also waits 3 seconds after registering each sample.

## Settings

| Setting | Starts as | What it does |
|:--------|:-----|:--------------------|
| **Samples to submit** | (empty) | The gzipped read pairs. Select them all from one folder. Selecting again replaces the list. |
| **Create new project** | Yes | **Yes** registers a new project from the project table. **No** adds the samples to the project whose accession is in column 1 of the reads table. |
| **Create new sample(s)** | Yes | **Yes** registers a new sample for each pair, from the samples table. **No** uses the existing samples whose accessions are in column 2 of the reads table. |
| **Test submission** | Yes | **Yes** sends everything to ENA's test server, which throws it away within 24 hours. **No** submits for real. |
| **Project info table** | (empty) | The project table. Needed only with **Create new project** set to Yes. |
| **Samples info table** | (empty) | The samples table. Needed only with **Create new sample(s)** set to Yes. |
| **Read datasets info table** | (empty) | The reads table. Always needed. |
| **ENA username**, **ENA password** | (empty) | Your Webin account. |
| **Output folder** | (empty) | Where the records of the submission go. GRACy makes it if it doesn't exist. It mustn't already hold the records of a submission. |

The two **Create** choices apply to the whole batch. If some of your samples are already registered and
others aren't, submit them in two batches.

## Outputs

All the files go into the output folder. They are the record of what was sent to ENA and of what ENA
answered, and ENA can't give them to you again, so **keep them**. For the same reason, GRACy refuses an
output folder that already has `accessionNumbersTable.txt` or a file with `Receipt` in its name.

| File | What it is |
|:---|:---|
| `accessionNumbersTable.txt` | **Every sample's accessions.** Start here. |
| `projectReceipt` | ENA's answer to the new project. **The only place the project's accession is kept.** |
| `merlin_sampleReceipt.txt` | ENA's answer to the new sample. |
| `merlin_fastqReceipt.txt` | What webin-cli said while it checked and uploaded the reads, with the run and experiment accessions. If ENA refused the reads, this says why. |
| `merlin_manifestFile.txt` | The manifest that was sent with the reads. |
| `project.xml`, `merlin_sample.xml` | The project and the sample as they were sent to ENA, made from your tables. |
| `submission.xml` | A short file sent with each of them, which asks ENA to add them. |
| `merlin_logFile.txt`, `merlin_tools.log` | The sample's log, and every command run with what it printed (your password shows as `<hidden>`). |
| `project_logFile.txt`, `project_tools.log` | The same, for the project. |
| `batch_summary.txt` | How each sample of the batch ended. |

The files for the project are there only if you created one, and the sample's XML and receipt only if you
created new samples. A failed sample also leaves `merlin_FAILED` ([chapter
3](03-launching-and-the-gui.md#finding-out-why-a-sample-failed)).

### The accession table

There is one row for each sample, in the order they were submitted. A blank means that the sample doesn't
have that accession (yet):

| Row | What it means |
|:---|:---|
| All four filled in | The sample and its reads are in ENA. |
| A sample accession, and no run or experiment | The sample is registered, but its reads aren't in ENA. It failed or was stopped while its reads were being sent. |
| Only the name | Nothing of the sample's reads is in ENA. **But if you created new samples, it may still be registered:** look for its accession in `…_sampleReceipt.txt`. |

The table is rewritten each time an accession arrives. So if you stop a batch, it lists what had been done.

### The receipts

The receipts are written by ENA. In `projectReceipt`, `success="true"` means that the project was accepted,
and its line looks like this (from the walkthrough, so the accession and the date were made up):

```
<PROJECT accession="PRJEB99001" alias="HCMV_TEST_STUDY" status="PRIVATE" holdUntilDate="2028-01-01Z"/>
```

`status="PRIVATE"` means that nobody else can see it yet. `holdUntilDate` is the date on which ENA will make
it public, with everything in it. GRACy doesn't set this date, so ENA uses its own default, two months
after the submission. You can change it on ENA's Webin portal. A test
submission says so in its receipts:

```
This submission is a TEST submission and will be discarded within 24 hours
```

## Submitting for real

1. **Make a test submission first,** of the whole batch, with **Test submission** set to Yes. Check that
   every sample completes, and look at its row in the accession table.
2. Fix anything that failed, and make another test submission, in a **new** output folder, until all of
   them complete.
3. Set **Test submission** to **No**, choose another new output folder, and press **Submit**.
4. Keep the output folder. Note the project's accession from `projectReceipt`.

**A real submission can't be taken back by GRACy.** To change or withdraw anything after it, use ENA's Webin
portal, or contact ENA.

## When something goes wrong

### A sample failed

The summary names the reason, and `…_FAILED` says which step failed. If ENA refused the reads, the reason is
in the sample's `…_fastqReceipt.txt`, on the lines that start with `ERROR`. One failed sample doesn't stop the
others. For example, a sample with no row in the reads table fails like this:

```
Sample merlinVar FAILED in stage reads submission: ValueError: Sample merlinVar has no row in the reads table /home/ana/hcmv/ena-tables/reads.txt
```

To submit it again, **don't create the same things twice.** Run it as a batch of its own, in a new output
folder:

- Select only its two read files.
- If its sample was registered, set **Create new sample(s)** to No, and put its sample accession in column
  2 of the reads table. The accession is in the accession table, or in `…_sampleReceipt.txt`.
- If the batch created a project, set **Create new project** to No, and put the project's accession, from
  `projectReceipt`, in column 1 of the reads table.

Registering a project or a sample twice under the same alias gets an error from ENA, or a second copy of
it. Neither is what you want.

### The batch stopped before any sample

If the project can't be registered, nothing else is sent, and a message says so. Look in
`project_logFile.txt`, and in `projectReceipt`, which holds ENA's answer. A wrong username or password is one
cause.

### Stopping a batch

You stop a batch with Ctrl-C in the terminal, as in [chapter 3](03-launching-and-the-gui.md#stopping-a-batch).
**Anything already sent stays in ENA.** The accession table lists what had been done, and the project's
accession is in `projectReceipt`. A sample stopped while its reads were being sent has only its sample
accession in the table. Submit it again as [above](#a-sample-failed).

### The reads don't upload

webin-cli sends the files by FTP. Some institutional networks block FTP, and then the upload fails. Ask your
IT staff.

GRACy comes with webin-cli version 4.2.0. ENA releases new versions and asks submitters to move to them, so
if ENA refuses the upload, a test submission's `…_fastqReceipt.txt` will show it.
