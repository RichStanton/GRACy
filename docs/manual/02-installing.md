# 2. Installing

One command installs GRACy and every tool it uses into GRACy's own folder. You don't need administrator
rights, and nothing else on the computer is changed.

## What you need

- **Linux on a 64-bit Intel or AMD processor (x86_64).** There is no macOS or native Windows version. On
  Windows, GRACy runs under WSL2.
- **A graphical desktop**, or a remote connection that shows windows, for the module windows.
  [Running the whole pipeline](11-running-the-whole-pipeline.md) needs neither.
- **About 10 GB of disk space.** A fresh install takes 9.1 GB, before any of your data.
- **About 10 GB of memory for assembly**, counting RAM and swap together. Its last step reserves nearly
  all of that at once, however small the sample, and is killed if it isn't there. Under WSL2, raise
  `memory=` and `swap=` in `.wslconfig` if needed.
  ([Why it needs this much](../../operations/decisions/ADR-0003-keep-jellyfish-1g-require-ram.md).)
- **`git` and `wget`**, which most Linux systems already have.
- **An internet connection** for the install, which downloads about 2 GB. Afterwards only ENA submission
  needs one.

## Choose the folder first

GRACy has to stay where you install it. Moving or renaming the folder afterwards breaks it, and you
would have to install again.

The folder's full path must not contain whitespace or any of `"` `'` `\` `$` `` ` ``. For example,
`/home/ana/GRACy` is fine and `/home/ana/My Tools/GRACy` isn't. The installer checks this before
anything else. If the path won't do, it says what is wrong and stops without changing anything.

## Install

```bash
git clone https://github.com/RichStanton/GRACy.git
cd GRACy
bash install.sh
```

This takes a few minutes on a fast connection, and longer on a slow one. It prints a line as each part
finishes:

```
Miniforge successfully installed
condaApp env successfully installed
condaCurrent env successfully installed
condaTools env successfully installed
condaSpades env successfully installed
condaLegacy env successfully installed
condaLofreq env successfully installed
lofreq call-parallel patched for Python 2 division (ADR-0005)
GRACy is installed: every environment is up to date.
```

**Check the last line.** If it says that GRACy is installed, everything worked.

If something couldn't be installed, usually because a download broke off, the installer tries that part
once more and then carries on with the rest. It ends with a list of what is missing:

```
GRACy's installation is INCOMPLETE:
  condaCurrent: not installed
Run `bash install.sh` again: it keeps what is already installed and retries the rest.
If the same part fails again, the reason is in src/installation.log.
```

**Don't use GRACy until the installation is complete**, even if its window opens. Run `bash install.sh`
again. If the same part fails again, look at the end of `src/installation.log` for the reason, such as a
full disk or a blocked connection.

In a script, check the exit code: it is 0 only if everything is installed.

## What was installed

Everything goes in `src/` inside the GRACy folder. Miniforge is the package manager. The six `conda…`
folders are separate environments, because some of the tools need versions of other software that
conflict:

| Folder | What's in it |
|:---|:---|
| `src/miniforge` | Miniforge, which installs the rest |
| `src/condaApp` | GRACy's own Python, which runs the windows |
| `src/condaCurrent` | Most of the bioinformatics tools |
| `src/condaTools` | bedtools |
| `src/condaSpades` | SPAdes, the assembler |
| `src/condaLofreq` | LoFreq, the variant caller |
| `src/condaLegacy` | Ragout and MUMmer, used to order contigs |

Every package is installed at a fixed version, so two GRACy installs from the same release run the same
tools. The exact lists are in `envs/`, and
[ARCHITECTURE.md](../../operations/architecture/ARCHITECTURE.md) explains how they are maintained.

The installer also writes `GRACy.py`, the file you start GRACy with.

## Check the tools run

```bash
bash tests/harness/verify_toolchain.sh
```

This starts each tool once, without any data, and takes under a minute. A working install ends with:

```
SUMMARY: ok=37  SEGFAULT=0  MISSING-LIB=0  MISSING-BIN=0  BROKEN-WRAPPER=0
```

If a tool is listed as anything but `ok`, run `bash install.sh` again.

## Updating

```bash
git pull
bash install.sh
```

Running the installer again is always safe. It leaves every environment that is up to date alone,
rebuilds the ones whose tool versions have changed, and adds any that are missing. With nothing to do it
takes a few seconds. Check the last line, as for a first install. If a rebuild fails, the old environment
is kept and the last lines say so:

```
GRACy's installation is INCOMPLETE:
  condaTools: not rebuilt; the old version is kept
```

If you installed GRACy before December 2026, you may still have `src/conda` or `src/conda2`. They are no
longer used. The installer mentions them if they are there, and you can delete them.

## A note about your conda settings

You may see this near the end of the install:

```
Note: your conda configuration /home/ana/.condarc lists Anaconda's `defaults` channel:
```

It concerns other conda software on your computer, not GRACy, which ignores that file. GRACy's
installer used to add that setting, and Anaconda asks organisations of 200 or more people to pay for
the channel. The note says how to remove it. GRACy never changes the file itself.

## Uninstalling

Delete the GRACy folder. Copy out any results you saved inside it first.
