#!/bin/bash
# check_install_path.sh PATH — can GRACy be installed in PATH? (#96)
# Exits 0 (silently) if so. Otherwise names what's wrong on stderr and exits 1.
#
# Refused: whitespace (space, tab, newline) and " ' \ $ `. Miniconda can't install into a path with
# spaces (install.sh's relative `-p ./conda` used to slip past its check), a #! line can't contain
# one, and install.sh writes the path unescaped into GRACy.py's Python string. install.sh runs this
# on the logical $(pwd) before it does anything else.
path=$1
found=()
check() { case "$path" in *"$1"*) found+=("$2") ;; esac; }
check " " "a space"
check $'\t' "a tab"
check $'\n' "a newline"
check '"' 'a double quote (")'
check "'" "a single quote (')"
check '\' 'a backslash (\)'
check '$' 'a dollar sign ($)'
check '`' 'a backtick (`)'
[ ${#found[@]} -eq 0 ] && exit 0
list=$(printf '%s, ' "${found[@]}")
{
	echo "GRACy can't be installed in this folder:"
	echo "  $path"
	echo "Its path contains ${list%, }."
	echo "The installation directory must not contain whitespace or any of \" ' \\ \$ \`"
	echo "(Miniconda can't install into such a path). Move or copy GRACy to a folder whose path"
	echo "has none of these, e.g. \$HOME/GRACy, and run install.sh there. Nothing was installed or changed."
} >&2
exit 1
