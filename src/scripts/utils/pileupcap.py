"""Where coverage reaches the depth cap of assembly's mpileup calls (#208).

Past the cap, mpileup passes varscan at most MPILEUP_CAP reads at a position, so the consensus counts
there come from the first reads mpileup met, not all of them. A consensus stage logs how many
positions reached it.
"""

MPILEUP_CAP = 8000   # the "-d" every assembly mpileup passes (tests/test_mpileup_depth_cap.py)


def positions_at_cap(pileup_path, cap=MPILEUP_CAP):
    """How many positions in an mpileup output file have a depth (4th column) of at least `cap`."""
    count = 0
    with open(pileup_path) as fh:
        for line in fh:
            fields = line.split("\t", 4)
            if len(fields) > 3 and int(fields[3]) >= cap:
                count += 1
    return count


def cap_line(count, cap=MPILEUP_CAP):
    """The logFile.log line for `count` positions at the cap, or "" if there are none. A log line, not
    a batch-summary Warning: `cap` reads is plenty for a confident call (#208)."""
    if count == 0:
        return ""
    return "Coverage reaches %d reads (the mpileup cap) at %d position%s; varscan counted at most %d there\n" % (
        cap, count, "" if count == 1 else "s", cap)
