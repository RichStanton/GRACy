
"""Per-sample SNP table: one row per distinct coding SNP of each listed _snpEffect.txt, with each
sample's frequency (#73: delivered as <sample>_snpTable.txt). Rows in genome order; the header names
the 7 key columns and each sample."""

import os
import sys


file2AnalyzeFile = sys.argv[1]
position2Plot = set()
snpsPerSample = {}

filesToOpen = open(file2AnalyzeFile)

while True:
    sample = filesToOpen.readline().rstrip()
    if not sample:
        break

    infile = open(sample)
    infile.readline()
    snpsPerSample.setdefault(sample, {})   # a sample without coding SNPs still gets its column

    while True:
        line = infile.readline().rstrip()
        if not line:
            break
        fields = line.split("\t")
        position2Plot.add((fields[0],fields[1],fields[3],fields[8],fields[9],fields[10],fields[11]))
        if not sample in snpsPerSample:
            snpsPerSample[sample] = {}
        if not (fields[0],fields[1],fields[3],fields[8],fields[9],fields[10],fields[11]) in snpsPerSample[sample]:
            snpsPerSample[sample][(fields[0],fields[1],fields[3],fields[8],fields[9],fields[10],fields[11])] = fields[4]
        

def sampleName(path):
    return os.path.basename(path).replace("_SNPs.vcf_snpEffect.txt", "")


outfile = open(file2AnalyzeFile+"_snpTable.txt","w")
# Was "Sample\tGene\tPosGenome\tPosGene\tRefCodon\tAltCodon" over 7 key fields, and the sample's path.
outfile.write("Gene\tPosGenome\tPosGene\tRefCodon\tAltCodon\tRefAA\tAltAA\t")
for a in snpsPerSample:
    outfile.write(sampleName(a)+"\t")
outfile.write("\n")

# Genome order (was the set's order, which changed from run to run).
for item in sorted(position2Plot, key=lambda k: (int(k[1]), k)):
    for item2 in item:
        outfile.write(item2+"\t")
    for item3 in snpsPerSample:
        if item in snpsPerSample[item3]:
            outfile.write(snpsPerSample[item3][item]+"\t")
        else:
            outfile.write("-\t")
    outfile.write("\n")
