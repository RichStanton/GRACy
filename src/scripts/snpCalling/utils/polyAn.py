"""The effect of each SNP on the genes it is in, and every SNP's frequency, for each listed VCF.

Writes <vcf>_snpEffect.txt (a row for each gene a SNP is in) and <vcf>_snpFreq.txt. A gene's codons are the
reference genome's, at the annotation's positions (#330): they came from the coding sequences file, which
could differ from the positions in length, and the exons of minus-strand genes were counted backwards.
"""

import os
import sys

from Bio.Data.CodonTable import unambiguous_dna_by_id

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "utils"))
from genemodels import complement, read_genes, read_genome  # noqa: E402

vcfFileName = sys.argv[1]
referenceFile = sys.argv[2]
gffFile = sys.argv[3] #In the GUI version this comes from input

codon_table = dict(unambiguous_dna_by_id[1].forward_table)
codon_table.update({stop: "*" for stop in unambiguous_dna_by_id[1].stop_codons})

genome = read_genome(referenceFile)
# (gene, its bases), without those that lie outside the genome: they have no effects
genes = [(gene, gene.sequence(genome)) for gene in read_genes(gffFile)]
genes = [(gene, bases) for gene, bases in genes if bases is not None]


def effects(position, record, refBase, newBase):
    """Rows of the effects file, without frequency and coverage: (gene, strand, place in the gene, the two
    bases and the two codons as the gene reads, their amino acids), for each gene the SNP is in."""
    for gene, bases in genes:
        place = gene.place(position)
        if place is None or (len(genome) > 1 and gene.record != record):
            continue
        if gene.strand == "-":
            ref, new = complement(refBase), complement(newBase)
        else:
            ref, new = refBase, newBase
        first = (place-1)//3*3
        codon = bases[first:first+3]
        target = codon[:place-1-first]+new+codon[place-first:]
        if codon in codon_table and target in codon_table:
            acids = (codon_table[codon], codon_table[target])
        else:
            acids = ("N_containing_codon", "N_containing_codon")
        yield (gene.name, gene.strand, place, ref, new, codon, target)+acids


#Analyze vcf file for each experiment in the list

vcfFileList = open(vcfFileName) #To change in GUI version as user input




#*****************************************************************
#****************+ Start main algorithm  *************************
#*****************************************************************

while True:
    experiment = vcfFileList.readline().rstrip()
    if not experiment:
        break

    infile = open(experiment)
    fileName = (experiment.split("/"))[-1]
    pathFileNameParts = (experiment.split("/"))[:-1]
    pathFilename = "/".join(pathFileNameParts)

    outFileName = experiment+"_snpFreq.txt"
    outfile = open(outFileName,"w")
    outfile.write("Position\tRefBase\tTargetBase\tCoverage\tFrequencyRef\tFrequencyTarget\n")

    outSEFileName = experiment+"_snpEffect.txt"
    outfileSE = open(outSEFileName,"w")
    outfileSE.write("Gene\tPosition\tStrand\tRelativePosition\tFrequency\tCoverage\tRefBase\tTargetBase\tRefCodon\tTargetCodon\tRefAA\tTargetAA\n")



    snpReads = {}

    #Read the header
    line = ""
    while not "#CHROM" in line:
        line = infile.readline().rstrip()
    #Scann the file
    while True:
        line = infile.readline().rstrip()
        if not line:
            break
        fields = line.split("\t")
        pos = int(fields[1])

        if not pos in snpReads:
            snpReads[pos] = []

        #Calculate frequency
        freqUnits = ((fields[-1].split("="))[-1]).split(",")
        frequency = ((float(freqUnits[2]) + float(freqUnits[3]))/(float(freqUnits[0]) + float(freqUnits[1])+float(freqUnits[2]) + float(freqUnits[3])))*100
        coverage = float(freqUnits[0]) + float(freqUnits[1])+float(freqUnits[2]) + float(freqUnits[3])
        snpReads[pos].append((fields[3],fields[4],float(freqUnits[0]) + float(freqUnits[1]),float(freqUnits[2]) + float(freqUnits[3]) ))



        if len(fields[3])==1 and len(fields[4])==1: #Only SNPs are considered at this stage
            for name, strand, place, ref, new, codon, target, refAA, targetAA in effects(pos, fields[0], fields[3].upper(), fields[4].upper()):
                outfileSE.write("\t".join([name, str(pos), strand, str(place), str(frequency), str(coverage), ref, new, codon, target, refAA, targetAA])+"\n")


    #Calculate frequency of each snp
    snpFreq = {}
    for position in snpReads:
        if not position in snpFreq:
            snpFreq[position] = []
        refReads = snpReads[position][0][2]
        alternativeReads = 0
        for snp in snpReads[position]:
            alternativeReads += snp[3]
        allReads = alternativeReads + refReads
        for snp in snpReads[position]:
            snpFreq[position].append((snp[0],snp[1],snp[2]/allReads,  snp[3]/allReads,snp[2]+snp[3]))


    for position in snpFreq:
        for snp in snpFreq[position]:
            outfile.write(str(position)+"\t"+str(snp[0])+"\t"+str(snp[1])+"\t"+str(snp[4])+"\t"+str(float(snp[2])*100)[:5]+"\t"+str(float(snp[3])*100)[:5]+"\n")


    infile.close()
    outfile.close()
