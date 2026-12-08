import sys
import os
import shutil
from Bio import SeqIO
import biomodule as bm


def fuseSequences2(s1, s2):
	start = open("s1.fasta", "w")
	start.write(">s1\n"+s1+"\n")
	start.close()
	toFuse = open("s2.fasta", "w")
	toFuse.write(">s2\n"+s2+"\n")
	toFuse.close()
	runner.run("makeblastdb", "-dbtype", "nucl", "-in", "s1.fasta")
	runner.run("blastn", "-query", "s2.fasta", "-db", "s1.fasta", "-outfmt", "6", "-dust", "no", "-soft_masking", "false", "-task", "blastn", "-out", "outputBlast.txt")
	blastFile = open("outputBlast.txt")

	downstreamAlignment = []
	lastNucl = 0

	while True:
		line = blastFile.readline().rstrip()
		if not line:
			break
		fields = line.split("\t")
		if int(fields[9]) > lastNucl and float(fields[2]) > 90.0 and (int(fields[9])-int(fields[8])) > 30 and float(fields[10]) < 0.0001:
			downstreamAlignment = fields
			lastNucl = int(fields[9])

	if len(downstreamAlignment) > 0:
		newSequence = s1[:int(downstreamAlignment[9])] + \
			s2[int(downstreamAlignment[7]):]
		blastFile.close()
		return newSequence
	else:
		blastFile.close()
		return ""

genomeToComplete = sys.argv[2]
installationDirectory =  sys.argv[1]
# The reads and threads stage 6 passes (#122; were `../1_cleanReads/qualityFiltered_*.fq` and "8"):
# the assembly reads for the first attempt, the fill reads ("none" for none) for the retry.
assemblyReads = (sys.argv[4], sys.argv[5])
fillReads = None if sys.argv[6] == "none" else (sys.argv[6], sys.argv[7])
numThreads = sys.argv[8]

# Copied into 6_createConsensus/ and run from there: find the command runner through the
# installation directory (#45, ADR-0004). A failing tool now stops this script with exit 1.
sys.path.insert(0, installationDirectory + "src/scripts/utils")
from toolrunner import ToolRunner  # noqa: E402
import endrebuild  # noqa: E402
runner = ToolRunner(installationDirectory)
if os.path.exists(endrebuild.FROM_FILL):
	os.remove(endrebuild.FROM_FILL)


def bestAlignment():
	"""The best lastz alignment's target start and end, from outputLastz."""
	infile = open("outputLastz")
	bestScore = 0
	bestPos1 = 0
	bestPos2 = 0
	infile.readline()
	while True:
		line = infile.readline().rstrip()
		if not line:
			break
		fields = line.split("\t")
		if int(fields[0]) > bestScore:
			bestScore = int(fields[0])
			bestPos1 = fields[4]
			bestPos2 = fields[5]
	infile.close()
	return str(bestPos1), str(bestPos2)


def joiner(sequenceToElong, elongOrientation, sequenceToReach, reachOrientation, reverse):
	"""join(reads) for endrebuild.rebuild_end: the joined piece (reverse-complemented for the 5' end),
	or None if the joiner wrote none."""
	joined = "joined_"+sequenceToElong+"_"+sequenceToReach

	def join(reads):
		if os.path.exists(joined):   # a retry's check must not see the attempt before's piece
			os.remove(joined)
		# End reconstruction is best-effort: a crash is logged (stderr -> tools.log) and the
		# 'not reconstructed' branch runs, as before (#45).
		runner.run_best_effort(sys.stderr, "end reconstruction (joinScaffolds_careful.py)", "python3", "joinScaffolds_careful.py", "join", reads[0], reads[1], sequenceToElong, elongOrientation, sequenceToReach, reachOrientation, installationDirectory, numThreads)
		if not os.path.isfile(joined):
			return None
		for seq_record in SeqIO.parse(joined, "fasta"):
			piece = str(seq_record.seq)
		return bm.reverseComplement(piece) if reverse else piece
	return join


def recordFromFill(end, which):
	if which == "fill":
		with open(endrebuild.FROM_FILL, "a") as fh:
			fh.write(end+"\n")


#attempt reconstruction 5' end
runner.run("lastz", genomeToComplete, installationDirectory+"/data/merlinReference/sequence_trl.fasta", "--format=general", stdout="outputLastz")

#get coordinates of best lastz alignment
bestPos1, bestPos2 = bestAlignment()

#cutting the best alignment sequence from the genome to complete
runner.run("python3", installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", genomeToComplete, "finalScaffold", bestPos1, bestPos2, "r")
shutil.copy(installationDirectory+"src/scripts/assembly/utils/joinScaffolds_careful.py", ".")
runner.run("python3", installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", genomeToComplete, "finalScaffold", "1", "2000", "f")

for seq_record in SeqIO.parse(genomeToComplete, "fasta"):
	genomeToCompleteSeq = str(seq_record.seq)
genomeToCompleteSeq, which = endrebuild.rebuild_end(
	"5'", genomeToCompleteSeq,
	joiner("finalScaffold_1_2000_f.txt", "r", "finalScaffold_"+bestPos1+"_"+bestPos2+"_r.txt", "r", True),
	lambda piece: fuseSequences2(piece, genomeToCompleteSeq), assemblyReads, fillReads)
recordFromFill("5'", which)
outfile = open("newGenome1.fasta","w")
outfile.write(">finalScaffold\n"+genomeToCompleteSeq+"\n")
outfile.close()


#attempt reconstruction of 3'end
runner.run("lastz", "newGenome1.fasta", installationDirectory+"data/merlinReference/sequence_irs.fasta", "--format=general", stdout="outputLastz")

#get coordinates of best lastz alignment
bestPos1, bestPos2 = bestAlignment()

#cutting the best alignment sequence from the genome to complete
runner.run("python3", installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "newGenome1.fasta", "finalScaffold", bestPos1, bestPos2, "r")
shutil.copy(installationDirectory+"src/scripts/assembly/utils/joinScaffolds_careful.py", ".")
endStart = str(len(genomeToCompleteSeq)-2000)
endEnd = str(len(genomeToCompleteSeq))
runner.run("python3", installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "newGenome1.fasta", "finalScaffold", endStart, endEnd, "f")

for seq_record in SeqIO.parse("newGenome1.fasta", "fasta"):
	genomeToCompleteSeq = str(seq_record.seq)
genomeToCompleteSeq, which = endrebuild.rebuild_end(
	"3'", genomeToCompleteSeq,
	joiner("finalScaffold_"+endStart+"_"+endEnd+"_f.txt", "f", "finalScaffold_"+bestPos1+"_"+bestPos2+"_r.txt", "f", False),
	lambda piece: fuseSequences2(genomeToCompleteSeq, piece), assemblyReads, fillReads)
recordFromFill("3'", which)
outfile = open("newGenome2.fasta", "w")
outfile.write(">finalScaffold\n"+genomeToCompleteSeq+"\n")
outfile.close()
