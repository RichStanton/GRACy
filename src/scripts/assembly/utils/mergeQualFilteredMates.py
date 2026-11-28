#takes in input two fastq files that has been filtered using NGS QC Toolkit each as single end
#and create two fastq files with the mates written in the same order and a third fastq file with the 
#sigletons


import sys
import os
import shutil
from Bio import SeqIO

filename1 = sys.argv[1]
filename2 = sys.argv[2]

outfileName1 = filename1+"_hq"
outfileName2 = filename2+"_hq"
outfileName3 = filename1+"_singletons.fastq"





loci1 = {}
loci2 = {}

loci1Set = set()
loci2Set = set()


#Load in memory sequences from first fastq file
print("Reading file ",filename1," for sorting")
for seq_record in SeqIO.parse(filename1,"fastq"):
    locus = ((str(seq_record.id)).split("/"))[0]
    if not locus in loci1:
        loci1[locus] = seq_record
        loci1Set.add(locus)
#Load in memory sequences from second fastq file
print("Reading file ",filename2," for sorting")
for seq_record in SeqIO.parse(filename2,"fastq"):
    locus = ((str(seq_record.id)).split("/"))[0]
    if not locus in loci2:
        loci2[locus] = seq_record
        loci2Set.add(locus)

#Calculate common and non common loci, in input-file order (dicts keep insertion order).
#Iterating the sets directly gave a hash-seed-dependent order, so every run wrote the reads
#in a different order and the downstream assembly differed between runs (#37).
lociCommon = [locus for locus in loci1 if locus in loci2Set]
peculiar1 = [locus for locus in loci1 if locus not in loci2Set]
peculiar2 = [locus for locus in loci2 if locus not in loci1Set]

#Write the sorted first fastq file
print("Writing file ",outfileName1)
with open(outfileName1,"w") as handle :
    for locus in lociCommon:
        SeqIO.write(loci1[locus],handle,"fastq")

#Write the sorted second fastq file
print("Writing file ",outfileName2)
with open(outfileName2,"w") as handle :
    for locus in lociCommon:
        SeqIO.write(loci2[locus],handle,"fastq")

#write singletons
print("Writing file ",outfileName3)
with open(outfileName3,"w") as handle :
    for locus in peculiar1:
        SeqIO.write(loci1[locus],handle,"fastq")
    for locus in peculiar2:
        SeqIO.write(loci2[locus],handle,"fastq")

#Rename temporary files with original file names (raises, so this script exits 1, on failure: #12)
shutil.move(outfileName1, filename1)
shutil.move(outfileName2, filename2)
    




