import os
import sys
from Bio import SeqIO
from Bio.Seq import Seq
import argparse

parser = argparse.ArgumentParser(description="Annotated the lncRNA in gff files")
parser.add_argument("-f","--fasta",required=True,help="The fasta file with the lncRNA sequences")
parser.add_argument("-i","--inputFile",required=True,help="The fasta file of the genome sequence to annotated")
parser.add_argument("-o","--outputFile",required=True,help="The output file name")
parser.add_argument("-d","--installationDirectory",required=True,help="GRACy's installation directory (ending in /)")

args = vars(parser.parse_args())

lncRNAfile = args['fasta']
inputGenome = args['inputFile']
outputFile = args['outputFile']
installationDirectory = args['installationDirectory']
# Tools run through the command runner (#49, ADR-0004): a failure raises, the uncaught ToolError
# exits this helper with 1, and the module's runner.run("python3", ...) of it raises in turn.
sys.path.insert(0, installationDirectory + "src/scripts/utils")
from toolrunner import ToolRunner, remove_files  # noqa: E402
from textsort import sort_file_numeric_desc  # noqa: E402
runner = ToolRunner(installationDirectory)

for seq_record in SeqIO.parse(inputGenome,"fasta"):
    genomeSeq = str(seq_record.seq)
    genomeID = str(seq_record.id)


outfile1 = open(outputFile+"_lncrna_seqs.fasta","w")
outfile2 = open(outputFile+"_lncrna_gff3.gff","w")
leftOut = open(outputFile+"_lncrna_left_out.txt","w")   # <RNA>\t<why>, for annotationpipeline._lncrna (#304)

for seq_record in SeqIO.parse(lncRNAfile,"fasta"):
    sequence = str(seq_record.seq)
    seqID = str(seq_record.id)
    seqDescription = str(seq_record.description)
    tempFile = open("tempFasta.fasta","w")
    tempFile.write(">"+seqID+"\n"+sequence)
    tempFile.close()


    runner.run("makeblastdb", "-dbtype", "nucl", "-in", inputGenome)
    runner.run("blastn", "-query", "tempFasta.fasta", "-db", inputGenome, "-outfmt", "6", "-task", "blastn",
               "-dust", "no", "-soft_masking", "false", stdout="preOutputBlast.txt")
    # Was `head -20 preOutputBlast.txt | ... sort -k 4rn,4rn -k12rn,12rn > outputBlast.txt` (#49).
    with open("preOutputBlast.txt") as fh:
        first20 = fh.read().splitlines()[:20]
    with open("preOutputBlast2.txt", "w") as fh:
        fh.write("".join(l + "\n" for l in first20))
    sort_file_numeric_desc("preOutputBlast2.txt", "outputBlast.txt", [4, 12])
    remove_files("preOutputBlast.txt", "preOutputBlast2.txt")
    blastFile = open("outputBlast.txt")
    line = blastFile.readline().rstrip()
    if not line:
        leftOut.write(seqID+"\tno match was found\n")
    else:
        fields = line.split()
        coverage = (float(abs(int(fields[9])-int(fields[8])))/float(len(sequence)))*100
        if int(fields[8]) > int(fields[9]):
            strand = "-"
        else:
            strand = "+"
        print(coverage,str(int(fields[9])-int(fields[8])))
        if coverage > 80:
            if strand == "+":
                outfile1.write(">"+seqID+" "+strand+"\n"+genomeSeq[int(fields[8])-1:int(fields[9])]+"\n")
                outfile2.write(genomeID+"\tGRACy\tgene\t"+fields[8]+"\t"+fields[9]+"\t.\t+\t.\tID="+seqID+"_gene;Name="+seqID+";Product="+seqID+"\n")
                outfile2.write(genomeID+"\tGRACy\tlncRNA\t"+fields[8]+"\t"+fields[9]+"\t.\t+\t.\tID="+seqID+"_mRNA;Parent="+seqID+"_gene;Name="+seqID+".1;Product="+seqID+"\n")
            else:
                print(fields[9],fields[8])
                # as the RNA reads, not as the genome does (#304)
                outfile1.write(">"+seqID+" "+strand+"\n"+str(Seq(genomeSeq[int(fields[9])-1:int(fields[8])]).reverse_complement())+"\n")
                outfile2.write(genomeID+"\tGRACy\tgene\t"+fields[9]+"\t"+fields[8]+"\t.\t-\t.\tID="+seqID+"_gene;Name="+seqID+";Product="+seqID+"\n")
                outfile2.write(genomeID+"\tGRACy\tlncRNA\t"+fields[9]+"\t"+fields[8]+"\t.\t-\t.\tID="+seqID+"_mRNA;Parent="+seqID+"_gene;Name="+seqID+".1;Product="+seqID+"\n")
        else:
            found = abs(int(fields[9])-int(fields[8]))+1
            leftOut.write(seqID+"\tthe longest stretch found is %d%% of it (80%% needed)\n" % (100*found//len(sequence)))

    blastFile.close()


outfile1.close()
outfile2.close()
leftOut.close()


