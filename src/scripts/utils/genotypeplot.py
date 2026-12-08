"""The genotype plot, drawn without a window (#134).

`plot_genotypes` was the drawing in the genotyping window's `plotGenotypes`; the window keeps the
folder check, its two dialogs and its log lines. The drawing is unchanged but uses matplotlib's
object API (`Figure` with an Agg canvas) instead of pyplot, so it loads no Qt, keeps no global figures
and is safe on a worker thread (#139). matplotlib is imported when a plot is drawn, not on import.
"""


def plot_genotypes(idcards, png_path):
	"""One ring per ID card (`<sample>_1_IDCard.txt`), outermost first, coloured by genotype for each of
	the 13 hypervariable genes; the cards' names listed alongside. Saved as a 300 dpi PNG at png_path.

	Any number of cards is drawn (#168). Up to 14 the rings step 0.07 inwards and the names 0.05
	down, as they always did (the PNG is unchanged); from 15 the ring step is 0.95/n, so the innermost
	ring stays outside the centre (it went negative: a ValueError), and the name step is 0.85/n, with a
	smaller font, so every name stays in the panel."""
	from matplotlib.backends.backend_agg import FigureCanvasAgg
	from matplotlib.figure import Figure
	from matplotlib.patches import Patch
	from matplotlib import colors as colorcode

	genes = ["ul139","ul146","ul120","ul74","ul73","ul20","ul11","ul9","ul1","rl13","rl12","rl6","rl5a"]
	colorDict = {"G1":"blue","G1A":"lightblue","G1B":"darkblue","G1C":"deepskyblue","G2":"red","G2A":"lightcoral","G2B":"darkred","G3":"salmon","G3A":"green","G3B":"darkgreen","G4":"lightgreen","G4A":"yellow","G4B":"darkseagreen","G4C":"pink","G4D":"maroon","G5":"magenta","G6":"orchid","G7":"purple","G8":"silver","G9":"blueviolet","G10":"darkcyan","G11":"navy","G12":"black","G13":"gray","G14":"lightgray"}
	numberOfPlots = idcards
	n = len(numberOfPlots)
	# Up to 14 cards: today's literals, so the same float sums and a byte-identical PNG (#168).
	if n <= 14:
		ringStep, innerRadius = 0.07, 0.95   # a 0.05 ring, a 0.02 gap
	else:
		ringStep = 0.95 / n
		innerRadius = 1 - ringStep * 5 / 7   # the ring keeps 5/7 of the step, the gap 2/7
	nameStep = min(0.05, 0.85 / n) if n else 0.05
	nameSize = 14 if nameStep >= 0.05 else 14 * nameStep / 0.05   # 14 pt names would overlap

	shift = 0
	fig = Figure(figsize=(20,10))
	FigureCanvasAgg(fig)
	plot1 = fig.add_subplot(1,2,1)

	for sample in numberOfPlots:
		inputFile = sample
		hg = {}
		infile = open(inputFile)
		while True:
			line = infile.readline().rstrip()
			if not line:
				break
			fields = line.split("\t")
			if not fields[0] in hg:
				hg[fields[0]] = []
			for a in range(1,len(fields),+4):
				hg[fields[0]].append((fields[a],fields[a+1]))

		sizes = []
		colors = []

		for gene in genes:
			if len(hg[gene])>0:
				for item in hg[gene]:
					colors.append(colorDict[item[0]])
					sizes.append(float(item[1]))
				colors.append("white")
				sizes.append(0.05)
			else:
				colors.append("white")
				sizes.append(1)
				colors.append("white")
				sizes.append(0.05)

		plot1.pie(sizes,radius=1-shift,colors=colors)
		plot1.pie([1],radius=innerRadius-shift,colors=["white"])

		shift = shift + ringStep

	legend_elements = []
	for item in colorDict:
		legend_elements.append(Patch(facecolor=colorcode.to_rgba(colorDict[item]),label=item))

	plot1.legend(handles=legend_elements,loc=0,bbox_to_anchor=(1.12, 0.9),prop={'family': 'Arial'})   # was plt.legend: the current axes

	plot1.text(1,0.16,"UL139",rotation=14,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(0.80,0.61,"UL146",rotation=37,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(0.4,0.93,"UL120",rotation=62,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(-0.15,1.02,"UL74",rotation=-85,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(-0.66,0.84,"UL73",rotation=-60,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(-1.05,0.46,"UL20",rotation=-30,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(-1.22,-0.05,"UL11",rotation=3,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(-1.05,-0.57,"UL9",rotation=24,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(-0.67,-0.94,"UL1",rotation=50,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(-0.17,-1.16,"RL13",rotation=75,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(0.35,-1.13,"RL12",rotation=-70,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(0.75,-0.81,"RL6",rotation=-45,fontweight='bold',fontsize=12,fontname="arial")
	plot1.text(0.97,-0.36,"RL5A",rotation=-14,fontweight='bold',fontsize=12,fontname="arial")

	plot2 = fig.add_subplot(1,2,2)
	plot2.axis('off')
	yLabel = 0.9
	for sample in numberOfPlots:
		plot2.text(0.15,yLabel,(sample.split("/"))[-1],fontsize=nameSize)
		yLabel = yLabel - nameStep

	fig.savefig(png_path,dpi=300)
