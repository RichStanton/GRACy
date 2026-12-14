# 3. Launching and the GUI

## Starting GRACy

Open a terminal, go to the GRACy folder and type:

```bash
./GRACy.py
```

The launcher opens, with a button for each module:

![The launcher](img/launcher.png)

Each button opens its module in a separate window. You can have several open at once, and you can close
the launcher without closing them.

**Keep the terminal open while you work.** It shows everything the modules report, and closing it can
stop them.

## If the windows are too small or too large

GRACy follows your desktop's display scaling, so at 150% its windows, text and buttons are all half as
large again. If the size is still wrong, for example on a high-resolution screen left at 100%, set it
yourself when you start GRACy:

```bash
GRACY_SCALE=1.5 ./GRACy.py
```

Any number above 0 works: `2` doubles everything and `0.8` shrinks it. It applies to the launcher and to
every module opened from it. With two monitors at different scalings, choose the value that suits the
one you use GRACy on.

## Running a batch

The module windows all work the same way:

1. Choose your input files with **Select files** (the first **Open file** in ENA submission). You can select many samples at once.
2. Choose the output folder. Assembly has none: its results go in the folder of the first `.conf` file
   you select.
3. Check the settings, which each module's chapter explains.
4. Press **Run** (**Genotype!** in genotyping, **Submit** in ENA submission).

GRACy checks your choices first. If something is missing or wrong, it tells you and runs nothing.

### How read files are paired

Reads come as two files per sample, and GRACy pairs them by name. A pair must end in one of these ways,
with the same name before it:

- `S12_1.fastq` and `S12_2.fastq`
- `S12_R1_001.fastq` and `S12_R2_001.fastq`

`.fq` works in place of `.fastq`. If any file you select can't be paired, GRACy names it and refuses the
whole selection, so that reads are never matched to the wrong partner.

The reads must be uncompressed for every module except ENA submission, which needs them gzipped
(`.fastq.gz`).

### Naming output folders and samples

Your input files can be in any folder and have any name, except in [SNP
calling](08-snp-calling.md#the-reads), which needs plain names for those too. For output folders and sample
names, use only:

- letters without accents
- digits
- `.`, `_` and `-`

This applies to every folder in the output folder's path, such as `/home/ana/hcmv_run1`. The tools that
assembly and annotation use can't work in a folder whose path has a space in it, for example. GRACy
checks the path before anything runs, and names the characters it can't accept:

```
The output folder's path contains a space and "&", which the assembly tools can't handle. Choose a
folder whose path has neither: /home/ana/Smith & Jones
```

### While it runs

![The genotyping window during a batch of three samples](img/batch-running.png)

- The arrow (`<---`) marks the sample being processed.
- The log window shows each step as it starts. The same lines go to the terminal.
- The button says **Running…**, and the settings are greyed out until the batch ends.

A batch can take from a minute to many hours, depending on the module and your data. Some steps, such as
the assembly itself, print nothing for a long time, and that is normal. The window keeps responding
throughout, so you can scroll the log or use other modules.

### Stopping a batch

There is no Cancel button, and a module window won't close while its batch is running. To stop a batch,
press **Ctrl-C in the terminal** you started GRACy from.

**Ctrl-C ends the launcher and every module you opened from it**, including any other batch that is
running. Samples that had already finished keep their results. The sample that was interrupted is left
incomplete, with no sign in its files that it was stopped, so run it again. You may also find a hidden
folder in the output folder whose name starts with `.scratch_`. It holds temporary files, and you can
delete it once nothing is running.

Stopping an ENA submission doesn't take back anything already sent
([chapter 9](09-ena-submission.md)).

## When a batch ends

A message sums up the batch. This one had three samples:

![The summary of a batch in which one sample completed, one completed with warnings and one failed](img/batch-summary.png)

The same text is saved as `batch_summary.txt` in the batch folder, so you can leave a batch running and
read it later. The next batch you run into that folder replaces it.

Each sample ends in one of three ways:

| Result | What it means | What to do |
|:---|:---|:---|
| **Completed** | Every step worked. | Use the results. |
| **Completed with warnings** | Every step worked, and the results are there, but GRACy noticed something you should look at. In the example, `sample2` looks like a mix of two strains. | Read the warning and judge whether it matters to you. The module's chapter explains its warnings. |
| **Failed** | A step didn't work, so the sample's results are missing or incomplete. In the example, the first read file of `sample3` is cut short. | Find out why (below), fix it, and run that sample again. |

One failed sample doesn't stop the others.

### Finding out why a sample failed

The summary gives the reason in a line, and names a file ending in `FAILED`. That file says which step
failed, with which tool and what the tool said. Two more files have the details:

| | Assembly | Every other module |
|:---|:---|:---|
| Where | The sample's own folder, inside the batch folder | The output folder, each name starting with the sample's |
| Why it failed | `FAILED` | `…_FAILED` |
| The log | `logFile.log` | `…_logFile.txt` |
| Every command run, and its output | `tools.log` | `…_tools.log` |

When you run the sample again, its old `FAILED` file is removed, so one that is still there always
refers to the latest run. [Chapter 10](10-troubleshooting.md) covers common failures.

If a message says that a module **stopped unexpectedly**, that is a fault in GRACy and not in your data.
Please [report it](https://github.com/RichStanton/GRACy/issues) with the text from the log window.
