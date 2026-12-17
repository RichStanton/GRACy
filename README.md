# GRACy-NG — Genome Reconstruction and Annotation of Cytomegalovirus

GRACy-NG ("new generation") takes Illumina reads from human cytomegalovirus (HCMV) samples through to annotated genomes:
reads filtering, genotyping, de novo assembly, annotation, SNP calling and submission to ENA. Each step
is a window, so you don't need the command line to use it.

GRACy-NG is a fork of [Salvo Camiolo's GRACy](https://github.com/salvocamiolo/GRACy), with fixes and updates.
Its version is in [`pyproject.toml`](pyproject.toml).

**[Read the user manual](docs/manual/README.md)** for how to use each module and read its results.

## Quick start

You need a 64-bit Linux computer with a graphical desktop, `git`, `wget`, about 10 GB of disk
space, and at least 5 GB of memory. Choose a folder that can stay where it is, because GRACy can't be moved once
installed, then:

```bash
git clone https://github.com/RichStanton/GRACy-NG.git GRACy
cd GRACy
bash install.sh
./GRACy.py
```

The installer downloads about 2 GB. Its last line should be `GRACy is installed: every environment is up
to date.` If it says that the installation is INCOMPLETE instead, run `bash install.sh` again.
`./GRACy.py` opens the launcher, with a button for each module.

[Installing](docs/manual/02-installing.md) covers the requirements and updating in full, and
[Launching and the GUI](docs/manual/03-launching-and-the-gui.md) covers running your first batch. To try
GRACy without your own data, use the simulated reads in `testDataset/reads/`.

## Citing GRACy

If you use GRACy in a publication, please cite both the original GRACy paper and this repository:
[Citing GRACy](docs/manual/01-what-gracy-is.md#citing-gracy) gives both. GitHub's **Cite this repository**
button, from [`CITATION.cff`](CITATION.cff), gives them in APA and BibTeX.

## Help

Report a problem or ask a question in [Issues](https://github.com/RichStanton/GRACy-NG/issues). Developers:
start with [`operations/README.md`](operations/README.md).

## Licence

GPL-3.0: see [`license.txt`](license.txt).
