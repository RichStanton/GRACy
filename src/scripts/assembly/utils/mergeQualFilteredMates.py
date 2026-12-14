"""Re-pair two FASTQ files whose reads were quality filtered one file at a time: only the reads in both are
kept, and record n of each file is the same pair.

Pairs are written in the first file's order, whatever the second file's: the order decides which reads
normalisation keeps, so it decides the genome (#37). Both files are replaced.

Only the second file's read names and positions are held in memory. The reads are copied straight from file
to file, as holding them took 9 GB for a large sample (#323).
"""

import shutil
import sys


def read_record(handle):
    """The next record's four lines without their line ends, or None at the end of the file."""
    header = handle.readline().rstrip()
    if not header:
        return None
    sequence, _, quality = (handle.readline().rstrip() for _ in range(3))
    if not header.startswith(b"@") or len(sequence) != len(quality):
        raise ValueError("%s: damaged record %s" % (handle.name, header.decode(errors="replace")))
    return header, sequence, b"+", quality


def read_name(record):
    """The name the two mates share: the header's first word, up to any `/`."""
    return record[0][1:].split()[0].split(b"/")[0]


def write_record(handle, record):
    handle.write(b"\n".join(record) + b"\n")


def positions(filename):
    """{read name: where its record starts}; a repeated name's first record counts."""
    found = {}
    with open(filename, "rb") as handle:
        start = 0
        while record := read_record(handle):
            found.setdefault(read_name(record), start)
            start = handle.tell()
    return found


def merge(filename1, filename2):
    paired1, paired2 = filename1 + "_hq", filename2 + "_hq"
    mates = positions(filename2)
    with open(filename1, "rb") as reads1, open(filename2, "rb") as reads2, \
            open(paired1, "wb") as out1, open(paired2, "wb") as out2:
        while record := read_record(reads1):
            start = mates.pop(read_name(record), None)   # gone once used, so a repeated name pairs once
            if start is not None:
                reads2.seek(start)
                write_record(out1, record)
                write_record(out2, read_record(reads2))
    # Raises, so this script exits 1, on failure (#12).
    shutil.move(paired1, filename1)
    shutil.move(paired2, filename2)


if __name__ == "__main__":
    merge(sys.argv[1], sys.argv[2])
