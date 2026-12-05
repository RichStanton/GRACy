"""Python stand-ins for the awk / wc stages of the shell pipes GRACy used to run (#46, #47).

Each returns exactly what the old pipe's output, read back by the module, used to give, because the
values feed results (genotyping's detection threshold; the reads-filtering summary table).
Python 3.7.
"""


def average_depth(depth_path):
    """`samtools depth ... | awk '{sum+=$3} END { print sum/NR}'`, read back with float(): awk
    prints an integral mean as an integer and any other with "%.6g". No positions: ValueError (awk
    divided by zero and left an empty file, which crashed the float() reading it)."""
    total, count = 0.0, 0
    with open(depth_path) as fh:
        for line in fh:
            total += float(line.split()[2])
            count += 1
    if count == 0:
        raise ValueError("samtools depth reported no covered positions (%s)" % depth_path)
    mean = total / count
    return float(str(int(mean)) if mean == int(mean) else "%.6g" % mean)


def count_lines(path):
    """`wc -l path`: the number of newline characters (a last line without one isn't counted)."""
    count = 0
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            count += block.count(b"\n")
    return count
