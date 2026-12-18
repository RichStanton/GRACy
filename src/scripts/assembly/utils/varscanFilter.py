import os,sys
from Bio import SeqIO
from Bio import Seq
import argparse
parser = argparse.ArgumentParser(description="Filter varscan output in vcf format by only keeping variants with the highest number of reads")
parser.add_argument("-o","--output",required=True,help="The varscan output file")
parser.add_argument("-i","--input",required=True,help="The varscan input file")
parser.add_argument("-g","--validateIndel",required=False,help="Validate indels by searching the flanking motif in the reads")
parser.add_argument("-1","--read1",required=False,help="First fastq file in reads, needed for indel validation")
parser.add_argument("-2","--read2",required=False,help="Second fastq file in reads, needed for indel validation")
parser.add_argument("-r","--reference",required=False,help="Reference fasta file, needed for indel validation")
parser.add_argument("-p","--installationDirectory",required=False,help="Full path to the GRACy directory")
parser.add_argument("-t","--threads",required=False,default="1",help="Threads for indel validation")


# Without -g: the evidence an insertion or deletion needs, as varscan's defaults set it (--min-coverage 8 reads
# of base quality 15 or more, its DP; a p-value of 0.01, whatever its help says). The varscan step that feeds
# this script asks for less, so that a single-base change needs only 2 reads (#321, ADR-0012).
INDEL_MIN_READS = 8
INDEL_MAX_P = 0.01

args = vars(parser.parse_args())
inputFile = args['input']
outputFile = args['output']
reference = args['reference']
if not args['validateIndel']:
	validate = 0
else:
	validate = 1

read1 = args['read1']
read2 = args['read2']
installationDirectory = args['installationDirectory']
kmersInReads = []
if validate == 1:
	# Indel validation runs jellyfish through the command runner (#43, ADR-0004), so a failed
	# count or query stops this script with exit 1. -s is only the starting size: jellyfish doubles it
	# as it fills, and the counts are the same (ADR-0010, #298; it was 1G, which reserved nearly 9 GB).
	sys.path.insert(0, installationDirectory + "src/scripts/utils")
	from toolrunner import ToolRunner
	runner = ToolRunner(installationDirectory)
	runner.run("jellyfish", "count", "-m", "50", "-s", "10M", "-t", args['threads'], "-C", "-o", "kmerCount.jf", read1, read2)

	for seq_record in SeqIO.parse(reference,"fasta"):
		refSeq = str(seq_record.seq)
	




infile = open(inputFile)
outfile = open(outputFile,"w")

line = infile.readline().rstrip()
outfile.write(line+"\n")

while not "#CHROM" in line:
	line = infile.readline().rstrip()
	outfile.write(line+"\n")

while True:
	line = infile.readline().rstrip()
	if not line:
		break
	fields = line.split("\t")
	info = fields[9].split(":")
	if validate == 1:
		if len(fields[4])>1: #a deletion
			print("Validating deletion at position %s" %fields[1])
			print(refSeq[int(fields[1])-25:int(fields[1])-1]+"-"+fields[3]+"-"+refSeq[int(fields[1]):int(fields[1])+25])
			print(refSeq[int(fields[1])-25:int(fields[1])-1]+"-"+fields[4]+"-"+refSeq[int(fields[1]):int(fields[1])+25-len(fields[4])+1])
			refAllele = refSeq[int(fields[1])-25:int(fields[1])-1]+fields[3]+refSeq[int(fields[1]):int(fields[1])+25]
			altAllele = refSeq[int(fields[1])-25:int(fields[1])-1]+fields[4]+refSeq[int(fields[1]):int(fields[1])+25-len(fields[4])+1]
			refReads = kmersInReads.count(refAllele) + kmersInReads.count(Seq.reverse_complement(refAllele))
			altReads = kmersInReads.count(altAllele) + kmersInReads.count(Seq.reverse_complement(altAllele))

			print(refAllele)
			runner.run("jellyfish", "query", "kmerCount.jf", refAllele, stdout="count.txt")
			countFile = open("count.txt")
			countLine = countFile.readline().rstrip()
			if not countLine:
				refReads = 0
			else:
				countList = countLine.split(" ")
				refReads = int(countList[1])
			countFile.close()
			print(refReads)

			print(altAllele)
			runner.run("jellyfish", "query", "kmerCount.jf", altAllele, stdout="count.txt")
			countFile = open("count.txt")
			countLine = countFile.readline().rstrip()
			if not countLine:
				altReads=0
			else:
				countList = countLine.split(" ")
				altReads = int(countList[1])
			countFile.close()
			print(altReads)
		

			if altReads>refReads:
				outfile.write(line+"\n")

		if len(fields[3])>1:
			print("Validating deletion at position %s" %fields[1])
			#print(refSeq[int(fields[1])-25:int(fields[1])-1]+"-"+fields[3]+"-"+refSeq[int(fields[1])+len(fields[3])-1:int(fields[1])+25])
			#print(refSeq[int(fields[1])-25:int(fields[1])-1]+"-"+fields[4]+"-"+refSeq[int(fields[1])+len(fields[3])-1:int(fields[1])+25+len(fields[3])-1])
			refAllele = refSeq[int(fields[1])-25:int(fields[1])-1]+fields[3]+refSeq[int(fields[1])+len(fields[3])-1:int(fields[1])+25]
			altAllele = refSeq[int(fields[1])-25:int(fields[1])-1]+fields[4]+refSeq[int(fields[1])+len(fields[3])-1:int(fields[1])+25+len(fields[3])-1]
			refReads = kmersInReads.count(refAllele) + kmersInReads.count(Seq.reverse_complement(refAllele))
			altReads = kmersInReads.count(altAllele) + kmersInReads.count(Seq.reverse_complement(altAllele))

			print(refAllele)
			runner.run("jellyfish", "query", "kmerCount.jf", refAllele, stdout="count.txt")
			countFile = open("count.txt")
			countLine = countFile.readline().rstrip()
			if not countLine:
				refReads = 0
			else:
				countList = countLine.split(" ")
				refReads = int(countList[1])
			countFile.close()
			print(refReads)

			print(altAllele)
			runner.run("jellyfish", "query", "kmerCount.jf", altAllele, stdout="count.txt")
			countFile = open("count.txt")
			countLine = countFile.readline().rstrip()
			if not countLine:
				altReads=0
			else:
				countList = countLine.split(" ")
				altReads = int(countList[1])
			countFile.close()
			print(altReads)
		

			if altReads>refReads:
				outfile.write(line+"\n")


		
	else:
		# info: GT:GQ:SDP:DP:RD:AD:FREQ:PVAL:... RD reads show the current base, AD the new one.
		indel = len(fields[3]) > 1 or len(fields[4]) > 1
		if indel and (int(info[3]) < INDEL_MIN_READS or float(info[7]) > INDEL_MAX_P):
			continue   # varscan runs with --min-coverage 2 --p-value 1 (#321); an indel keeps its old evidence
		if int(info[5]) > int(info[4]): #the alternate allele has a highe number of reads than the reference allele
			outfile.write(line+"\n")


infile.close()
outfile.close()


	



