"""Helpers for the ENA submission module (#50): receipt parsing and the shell steps it replaced.
Stdlib only, Python 3.7. The parsing keeps the module's original semantics exactly.
"""

import os

TEST_DROPBOX = "https://wwwdev.ebi.ac.uk/ena/submit/drop-box/submit/"
LIVE_DROPBOX = "https://www.ebi.ac.uk/ena/submit/drop-box/submit/"


def dropbox_url(test):
    """ENA's drop box: the test server (submissions discarded within 24 h) or the real one."""
    return TEST_DROPBOX if test else LIVE_DROPBOX


def receipt_accession(path, needles):
    """The first `"`-separated item holding any of `needles` (e.g. "PRJE"; "ERS", "SRS", "DRS") in a
    drop-box receipt, reading lines until the first empty one, as the module always has. None if
    there is none (e.g. ENA refused the login and sent an HTML page)."""
    with open(path) as fh:
        while True:
            line = fh.readline().rstrip()
            if not line:
                return None
            for item in line.split("\""):
                if any(n in item for n in needles):
                    return item


def webin_accessions(path):
    """(run, experiment) accessions from webin-cli's cleaned output: the last space-separated item
    holding ERR/SRR/DRR (but not "ERROR") and ERX/SRX/DRX, reading until the first empty line.
    "" for any not found."""
    run = experiment = ""
    with open(path) as fh:
        while True:
            line = fh.readline().rstrip()
            if not line:
                break
            for item in line.split(" "):
                if ("ERR" in item or "SRR" in item or "DRR" in item) and "ERROR" not in item:
                    run = item
                if "ERX" in item or "SRX" in item or "DRX" in item:
                    experiment = item
    return run, experiment


def receipt_tail(path, secret, lines=20):
    """The last lines of a receipt for an error message, `secret` shown as <hidden>; "" if unreadable."""
    try:
        with open(path, errors="replace") as fh:
            text = "\n".join(fh.read().splitlines()[-lines:])
    except OSError:
        return ""
    return text.replace(secret, "<hidden>") if secret else text


def clean_webin_receipt(path):
    """`sed -i '/Processed/d' path; sed -i '/^$/d' path`: drop lines containing "Processed" and
    empty lines (webin-cli's progress lines and the blank lines its parser would stop at)."""
    with open(path, "rb") as fh:
        lines = fh.read().splitlines(True)
    kept = [l for l in lines if b"Processed" not in l and l.rstrip(b"\n") != b""]
    with open(path, "wb") as fh:
        fh.write(b"".join(kept))


def symlink_input(folder, name):
    """`ln -s folder/name` into the current folder (a link to a missing file is made, as ln does).
    Unlike ln, a link left by an earlier run is replaced, so a re-run can't submit the old run's
    files; a real file of that name is kept, as ln keeps it."""
    target = folder + "/" + name
    link = os.path.basename(name)
    if os.path.islink(link):
        os.remove(link)
    elif os.path.exists(link):
        print("Not linking %s: a file of that name is already here" % link)
        return
    os.symlink(target, link)
