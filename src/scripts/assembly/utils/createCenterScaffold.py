from Bio import SeqIO
import sys
import os
import shutil

projectName = sys.argv[1]
installationDirectory = sys.argv[2]
insertSize = sys.argv[3]
numThreads = sys.argv[4]
memoryGb = sys.argv[5]

# This script is copied into 3_scaffoldsOrientation/ and run from there, so find the command
# runner through the installation directory rather than this file's location (#42, ADR-0004).
sys.path.insert(0, installationDirectory + "src/scripts/utils")
import assemblylimits  # noqa: E402
from toolrunner import ToolRunner, ToolError  # noqa: E402
from bamfastq import bam_to_fastq  # noqa: E402
import nblocks  # noqa: E402
runner = ToolRunner(installationDirectory)

shutil.copy(installationDirectory+"data/merlinReference/hcmv_genome.fasta", ".")
shutil.copy(installationDirectory+"src/scripts/assembly/utils/genome_recepie.rcp", ".")
shutil.copy(installationDirectory+"src/scripts/assembly/utils/center_recepie.rcp", ".")


#new bit
runner.run("bowtie2-build", "merlinGenome_190000_200000_f.txt", "reference")
runner.run("bowtie2", "-x", "reference", "-1", "../1_cleanReads/"+projectName+"_hq_1.fastq", "-2", "../1_cleanReads/"+projectName+"_hq_2.fastq", "-S", "alignment.sam", "-p", numThreads)
runner.run("samtools", "view", "-h", "-Sb", "alignment.sam", stdout="alignment.bam")
runner.run("samtools", "view", "-F", "12", "-b", "alignment.bam", stdout="botMapped.bam")
runner.run("samtools", "view", "-f", "4", "-F", "8", "-b", "alignment.bam", stdout="oneMapped.bam")
runner.run("samtools", "view", "-f", "8", "-F", "4", "-b", "alignment.bam", stdout="twoMapped.bam")
runner.run("samtools", "merge", "all.bam", "botMapped.bam", "oneMapped.bam", "twoMapped.bam")
bam_to_fastq(runner, "all.bam", "reads")   # reads_1.fastq, reads_2.fastq (#200)
# SPAdes runs from its own env (src/condaSpades, SPAdes 4.x); see ADR-0002.
try:
    runner.run("spades.py", "-1", "reads_1.fastq", "-2", "reads_2.fastq", "--cov-cutoff", "auto", "--careful", "-k", "51,61,71",
               *assemblylimits.spades_args(numThreads, memoryGb), "-o", "centerScaffold")
except ToolError as exc:
    if assemblylimits.ran_out_of_memory("centerScaffold"):
        sys.exit(str(exc)+"\n"+assemblylimits.out_of_memory_advice(memoryGb))   # the last line, so FAILED has it (#298)
    raise
#Following command replaced by the following
runner.run("python3", installationDirectory+"src/scripts/assembly/utils/scaffold_builder.py", installationDirectory, "-q", "./centerScaffold/scaffolds.fasta", "-r", "merlinGenome_190000_200000_f.txt", "-p", "sb2")
#os.system(installationDirectory+"resources/Ragout/bin/ragout --overwrite center_recepie.rcp")




#os.system("scaffold_builder_v2.py -q ../2_spadesAssembly/scaffolds.fasta -r merlinGenome_190000_200000_f.txt -p sb2 >/dev/null 2>&1")
#Check the sb2_scaffold file for anomalous bases
outfile = open("temp.fasta","w")
for seq_record in SeqIO.parse("sb2_Scaffold.fasta","fasta"):
    newSeq = ""
    sequence = str(seq_record.seq)
    for a in range(len(sequence)):
        if not sequence[a] =="A" and not sequence[a] =="T" and not sequence[a] =="G" and not sequence[a] =="C" and  not sequence[a] =="a" and not sequence[a] =="t" and not sequence[a] =="g" and not sequence[a] =="c":
            newSeq += "N"
        else:
            newSeq += sequence[a]
    outfile.write(">"+str(seq_record.id)+"\n"+newSeq+"\n")
outfile.close()
shutil.move("temp.fasta", "sb2_Scaffold.fasta")


runner.run("lastz", "merlinGenome_190000_200000_f.txt", "sb2_Scaffold.fasta", "--format=general:name1,start1,end1,name2,start2,end2,identity,score", "--ydrop=50000", stdout="lastzOutput.txt")

bestAlignment = ["scaffold",1,1,1,1,0]

infile = open("lastzOutput.txt")
infile.readline()
while True:
    line = infile.readline().rstrip()
    if not line:
        break
    fields = line.split("\t")
    if int(fields[8])>bestAlignment[5]:
        bestAlignment = [fields[3] , int(fields[1]),int(fields[2]), int(fields[4]),int(fields[5]),int(fields[8])]


print(bestAlignment)
print("The center scaffold has length",str(bestAlignment[2]-bestAlignment[1]))
#print "The best alignment is ",bestAlignment
#Add the center repetitive region to the contigs files
runner.run("python3", installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "sb2_Scaffold.fasta", bestAlignment[0], str(bestAlignment[3]), str(bestAlignment[4]), "f")
#os.system("cat ../2_spadesAssembly/scaffolds.fasta "+bestAlignment[0]+"_"+str(bestAlignment[3])+"_"+str(bestAlignment[4])+"_f.txt >scaffolds.fasta ")

#Next command is changed with the following
#os.system(installationDirectory+"resources/scaffold_builder_v2.py -q ../2_spadesAssembly/scaffolds.fasta -r /home3/scc20x/hcmvReference/hcmv_genome.fasta -p sb >/dev/null 2>&1")
runner.run("ragout", "--overwrite", "genome_recepie.rcp")


for seq_record in SeqIO.parse("./ragout-out/scaffolds_scaffolds.fasta","fasta"):
    mainScaffold = str(seq_record.seq)
    break

print("The main scaffold has length",len(mainScaffold))


centerScaffold = ""
#Get the central repetitive region into the variable centralScaffold
for seq_record in SeqIO.parse(bestAlignment[0]+"_"+str(bestAlignment[3])+"_"+str(bestAlignment[4])+"_f.txt","fasta"):
    centerScaffold = str(seq_record.seq)

#for seq_record in SeqIO.parse("sb2_Scaffold.fasta","fasta"):
#    print str(seq_record.id)
#    if str(seq_record.id) == "Scaffold_1":
#        centerScaffold = (str(seq_record.seq))[:10000]

print(len(centerScaffold))

#Check for the presence of N stretches and, if present, run gapfiller:
if "N" in centerScaffold:
    print("Ns present in the center sequence. Now running gapfiller....")
    gfFile = open("gapfillerlib.txt","w")
    gfFile.write("lib1 bwa ../1_cleanReads/qualityFiltered_1.fq ../1_cleanReads/qualityFiltered_2.fq "+ insertSize+" 0.25 FR")
    gfFile.close()
    centerScaffoldFile = bestAlignment[0]+"_"+str(bestAlignment[3])+"_"+str(bestAlignment[4])+"_f.txt"
    for merge in nblocks.merge_file(centerScaffoldFile, SeqIO):   # close N blocks merged first (#383)
        print(nblocks.log_line(merge, "the scaffold across the central repeats"), end="")
    runner.run("perl", installationDirectory+"src/scripts/assembly/utils/GapFiller", "-B", runner.argv("bwa")[0], "-l", "gapfillerlib.txt", "-s", centerScaffoldFile, "-T", numThreads)
    shutil.copy("./standard_output/standard_output.gapfilled.final.fa", centerScaffoldFile)




#Get the 5' and 3' recombination coordinates for the central repetitive region centralScaffold
recombinationStart = 0
recombinationEnd = 0
foundPoint = False
for a in range(500):
    if not mainScaffold[10000:].find(centerScaffold[a:a+100]) == -1:
        recombinationStart = mainScaffold[10000:].find(centerScaffold[a:a+100])
        start2 = a
        foundPoint = True

for a in range(500):
    if not mainScaffold[10000:].find(centerScaffold[-100-a:-a]) == -1:
        recombinationEnd = mainScaffold[10000:].find(centerScaffold[-100-a:-a])
        end2=a
        foundPoint = True

print("Recombination start and end for central repetitive region are ",recombinationStart+10000,recombinationEnd+10000)
if not recombinationStart==0 and not recombinationEnd==0:
    newScaffold = mainScaffold[:recombinationStart+10000]+centerScaffold[start2:len(centerScaffold)-100-end2]+mainScaffold[recombinationEnd+10000:]
else:
    newScaffold = mainScaffold


outfile = open("newFinalScaffold.fasta","w")
outfile.write(">finalScaffold\n"+newScaffold+"\n")
outfile.close()
