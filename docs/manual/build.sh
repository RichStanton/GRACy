#!/bin/bash
# Build the user manual's PDF from its chapters (#266, ADR-0009). Run from anywhere:
#
#   bash docs/manual/build.sh [output.pdf]     default: docs/manual/_build/GRACy-manual.pdf
#
# The chapters (docs/manual/NN-*.md, in number order) go through pandoc to typst, which writes the PDF.
# Both come from the docs env (envs/docs.yml), which install.sh doesn't install: the first run creates it
# as src/condaDocs from envs/docs.lock with GRACy's Miniforge, and a later run rebuilds it if its
# packages differ from the lock. DOCS_ENV and CONDA point elsewhere (CI uses its own Miniforge).
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
out=${1:-$here/_build/GRACy-manual.pdf}
case "$out" in /*) ;; *) out="$(pwd)/$out" ;; esac
docsEnv=${DOCS_ENV:-$repo/src/condaDocs}
CONDA=${CONDA:-$repo/src/miniforge/bin/conda}
lock="$repo/envs/docs.lock"

matches_lock () {
	diff -q <(grep '^http' "$lock" | sort) \
		<(HOME="$scratch" XDG_CONFIG_HOME="$scratch" "$CONDA" list -p "$docsEnv" --explicit --md5 2>/dev/null | grep '^http' | sort) >/dev/null
}

scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT

if ! test -x "$CONDA"; then
	if test -x "$docsEnv/bin/pandoc" && test -x "$docsEnv/bin/typst"; then
		echo "No conda at $CONDA to check the docs env against envs/docs.lock; using it as it is" >&2
	else
		echo "The docs env ($docsEnv) isn't there, and there's no conda at $CONDA to create it." >&2
		echo "Run install.sh first (it installs Miniforge), or set CONDA to a conda." >&2
		exit 1
	fi
elif ! { test -x "$docsEnv/bin/pandoc" && matches_lock; }; then
	echo "Creating the docs env ($docsEnv) from envs/docs.lock. Please wait...."
	rm -rf "$docsEnv"
	# A scratch HOME, so no user conda config can add a channel (as in install.sh).
	if ! HOME="$scratch" XDG_CONFIG_HOME="$scratch" "$CONDA" create -q -y -p "$docsEnv" --file "$lock" >"$scratch/create.log" 2>&1; then
		echo "Could not create the docs env:" >&2
		tail -20 "$scratch/create.log" >&2
		exit 1
	fi
fi

chapters=("$here"/[0-9][0-9]-*.md)
mkdir -p "$(dirname "$out")"
# pandoc writes the typst source next to the chapters, so their image paths (img/...) resolve, and
# typst compiles it with the manual's folder as its root.
typ="$here/.GRACy-manual.typ"
trap 'rm -rf "$scratch" "$typ"' EXIT
"$docsEnv/bin/pandoc" --standalone --from markdown --to typst \
	--metadata title="GRACy — Genome Reconstruction and Annotation of Cytomegalovirus" \
	--metadata subtitle="User manual" --toc --toc-depth=1 --lua-filter "$here/pdf-links.lua" \
	-o "$typ" "${chapters[@]}" || { echo "pandoc failed" >&2; exit 1; }
# A link to a file would lead nowhere in the PDF (pdf-links.lua turns the chapters' links into its own).
if dead=$(grep -oE '#link\("[^"]*"' "$typ" | grep -vE '"(https?:|mailto:)'); then
	echo "These links lead nowhere in the PDF:" >&2
	echo "$dead" >&2
	exit 1
fi
"$docsEnv/bin/typst" compile --root "$here" "$typ" "$out" || { echo "typst failed" >&2; exit 1; }
echo "Built $out (${#chapters[@]} chapters)"
