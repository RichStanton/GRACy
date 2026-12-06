"""A coverage plot, drawn without a window (#133).

`plot_coverage` was the reads filtering window's `plotCoveragePlot`. The averaging is unchanged; the
drawing uses matplotlib's object API (`Figure` with an Agg canvas) instead of pyplot, so it loads no
Qt, keeps no global figures and is safe on a worker thread (#138). The four files it writes are the
same as pyplot's (the reads filtering golden checks them).
"""

import numpy as nm
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure


def plot_coverage(covFile, expName):
	"""Plot `samtools depth -a` output (`covFile`) averaged over 200 bp windows, titled `expName`, as
	<expName>_covPlot.png, .pdf, .eps and .svg in the current folder."""
	position = []
	coverage = []
	windowSize = 0
	avPos = 0
	covFile = open(covFile)
	coverageToPlot = []
	positionToPlot = []
	while True:
		line = covFile.readline().rstrip()
		if not line:
			break
		fields = line.split("\t")
		position.append(int(fields[1]))
		coverage.append(int(fields[2]))
		windowSize +=1
		if windowSize == 200:
			avPos += 200
			positionToPlot.append(avPos)
			avCoverage = nm.mean(coverage)
			coverageToPlot.append(int(avCoverage))
			position = []
			coverage = []
			windowSize = 0

	fig = Figure(figsize=(20,10))
	FigureCanvasAgg(fig)
	ax = fig.add_subplot()
	ax.plot(positionToPlot,coverageToPlot,linewidth=0.3)
	ax.set_xticks(nm.arange(0,235000,10000))
	ax.set_xlabel("Position (bp)")
	ax.set_ylabel("Coverage")
	ax.set_title(expName)
	fig.savefig(expName+"_covPlot.png",format='png')
	fig.savefig(expName+"_covPlot.pdf",format='pdf')
	fig.savefig(expName+"_covPlot.eps",format='eps')
	fig.savefig(expName+"_covPlot.svg",format='svg')
