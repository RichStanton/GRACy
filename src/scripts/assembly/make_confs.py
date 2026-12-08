#!/usr/bin/env python
"""Create an assembly batch's .conf files from read files (#191): the command-line version of the
assembly window's "Create samples from reads…", for HPC and scripted use.

One conf per assembly read pair, named after its prefix without reads filtering codes (`S12_nh_tr_dd`
-> `S12.conf`), with the template conf's settings. It prints what it would write, and writes nothing
if there is any problem (exit 1). An existing conf is never overwritten.

  make_confs.py --reads reads/*_nh_tr_dd_[12].fastq --out batch/
  make_confs.py --reads clean/*.fastq --fill raw/*.fastq --template lab.conf --out batch/
  make_confs.py --reads clean/*.fastq --no-fill --out batch/      # Refine_assembly no
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "utils"))
import assemblyconf  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--reads", nargs="+", required=True, help="the assembly reads (both mates)")
    fill = parser.add_mutually_exclusive_group()
    fill.add_argument("--fill", nargs="+", default=[],
                      help="the fill reads, matched to the assembly reads by name (default: the _dd "
                           "pair's sibling without _dd, else the assembly reads)")
    fill.add_argument("--no-fill", action="store_true", help="no fill reads: Refine_assembly no")
    parser.add_argument("--template", default=assemblyconf.DEFAULT_TEMPLATE,
                        help="the conf whose settings are copied (default: the bundled assembly.conf)")
    parser.add_argument("--out", required=True, help="the folder for the confs: the batch folder")
    args = parser.parse_args(argv)

    plan, written = assemblyconf.confs_from_reads(args.reads, fill=args.fill, no_fill=args.no_fill,
                                                  template=args.template, out=args.out)
    print(assemblyconf.format_preview(plan))
    if plan.problems:
        return 1
    print("Written:")
    for path in written:
        print("  " + path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
