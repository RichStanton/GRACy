#!/bin/bash
# check_condarc.sh — point out a user conda config that lists Anaconda's `defaults` channel (#226).
#
# GRACy's installer before #193 ran `conda config --add channels bioconda`, which wrote the user's
# ~/.condarc with `bioconda` and `defaults`, so every conda on the machine takes packages from Anaconda's
# `defaults`. GRACy no longer uses it (ADR-0008), and can't tell its lines from the user's, so this only
# tells: it never edits, prompts or fails (exit 0 always). install.sh runs it on every run, with the
# user's real HOME. Checks the user-level config files conda reads; system-wide ones are the admins'.
config_home=${XDG_CONFIG_HOME:-$HOME/.config}
files=()
for f in "$config_home/conda/.condarc" "$config_home/conda/condarc" "$config_home"/conda/condarc.d/*.y*ml \
         "$HOME/.config/conda/.condarc" "$HOME/.config/conda/condarc" "$HOME"/.config/conda/condarc.d/*.y*ml \
         "$HOME/.conda/.condarc" "$HOME/.conda/condarc" "$HOME"/.conda/condarc.d/*.y*ml "$HOME/.condarc"; do
	test -f "$f" || continue
	case " ${files[*]} " in *" $f "*) continue ;; esac   # ~/.config twice when XDG_CONFIG_HOME is unset
	files+=("$f")
done

# The lines of a YAML config that put `defaults` under its top-level `channels`, as "line N: <line>":
# a block list (`channels:` then `- defaults`) or an inline one (`channels: [bioconda, defaults]`).
defaults_lines () {
	awk '
	/^channels:[ \t]*\[/ { if ($0 ~ /[[, \t]["\047]?defaults["\047]?[ \t]*[],]/) print "line " NR ": " $0; next }
	/^channels:[ \t]*(#.*)?$/ { inside = 1; next }
	inside && /^[^ \t#-]/ { inside = 0 }
	inside && /^[ \t]*-[ \t]*["\047]?defaults["\047]?[ \t]*(#.*)?$/ { line = $0; sub(/^[ \t]+/, "", line); print "line " NR ": " line }
	' "$1"
}

for f in "${files[@]}"; do
	found=$(defaults_lines "$f")
	[ -n "$found" ] || continue
	echo
	echo "Note: your conda configuration $f lists Anaconda's \`defaults\` channel:"
	echo "$found" | sed 's/^/    /'
	echo "It may have been added by GRACy's installer before December 2026. It makes every conda on this"
	echo "machine, not just GRACy's, take packages from Anaconda's \`defaults\`, whose terms need a"
	echo "paid licence for organisations of 200+ people. GRACy doesn't use it: its own conda ignores this"
	echo "file. If nothing else you use needs it, remove it with:"
	echo "    conda config --remove channels defaults --file \"$f\""
	echo "or delete $f. GRACy has not changed it."
done
exit 0
