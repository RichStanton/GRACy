# Refuse an installation directory GRACy can't support, before touching anything (#96).
bash ./src/scripts/utils/check_install_path.sh "$(pwd)" || exit 1
installationPath=$(pwd)

# The space a fresh install takes at its peak, in GB (1024^3 bytes), rounded up: measured 8.6 GB with the
# locks of December 2026, and 7.1 GB once the downloads are deleted (#398). Chapter 2 of the manual gives
# the same number (test_install_failures).
NEEDED_GB=9
# A fresh install (no Miniforge yet) first checks that df shows that much free here, and stops before
# downloading anything if not. A re-run doesn't check. A quota isn't visible to df: a full one is
# recognised when conda fails (env_failure below).
if ! test -x "./src/miniforge/bin/conda"; then
	freeKb=$(df -Pk . 2>/dev/null | awk 'NR == 2 {print $4}')
	if test -n "$freeKb" && test "$freeKb" -lt $((NEEDED_GB * 1024 * 1024)); then
		echo "Not enough free space where GRACy is being installed ($installationPath): it needs about $NEEDED_GB GB, and $(awk -v k="$freeKb" 'BEGIN {printf "%.1f", k / 1048576}') GB is free."
		echo "Free some space, or install GRACy somewhere with more room (chapter 2 of the manual). Nothing was installed."
		exit 1
	fi
fi
echo "#!"$installationPath"/src/condaApp/bin/python" >GRACy.py
echo "installationDirectory = \""$installationPath"/\"" >> GRACy.py
echo " " >> GRACy.py
cat GRACy.py ./src/.GRACy_main.py >temp ; mv temp GRACy.py
chmod +x GRACy.py

# GRACy's conda envs (#193, ADR-0008). Miniforge (conda-forge's installer; Anaconda's own channels
# need a paid licence for organisations of 200+ people) installs each env from its explicit lock,
# envs/<env>.lock: the exact builds, nothing solved at install time. envs/<env>.yml is the readable
# source; envs/lock.sh regenerates a lock from it. Re-running install.sh adds any missing env and
# rebuilds any whose packages differ from its lock (#231).
#   app     -> src/condaApp      GRACy's own Python (3.12, PyQt5 5.15); GRACy.py and every module run on it
#   current -> src/condaCurrent  each tool once its upgrade passed its bar (#61): samtools, bwa, bowtie2, tabix, bgzip, picard, java, varscan, bcftools
#   tools   -> src/condaTools    every other bioinformatics tool, at the versions it had under Miniconda
#   spades  -> src/condaSpades   SPAdes 4.x (ADR-0002)
#   legacy  -> src/condaLegacy   ragout, mummer: frozen at their last release (ADR-0005)
#   lofreq  -> src/condaLofreq   lofreq 2.1.5, on htslib 1.24 until a build against 1.25 exists (#198)
MINIFORGE_VERSION="26.9.4-2"
MINIFORGE_INSTALLER="Miniforge3-$MINIFORGE_VERSION-Linux-x86_64.sh"
ENVS="app:condaApp:python current:condaCurrent:samtools tools:condaTools:bedtools spades:condaSpades:spades.py legacy:condaLegacy:ragout lofreq:condaLofreq:lofreq"

# What couldn't be installed, as "<part>: <what happened>": named in the last lines, whatever else is printed (#283).
incomplete=()
# The run's last lines, and its exit code: 0 only if everything is installed.
finish () {
	local part
	if test ${#incomplete[@]} = 0; then
		# conda's downloaded package files (about 1.5 GB) aren't needed once every env is installed: the
		# unpacked copies it keeps share their files with the envs (#398). A failed install keeps them, and
		# so does a package cache of the user's own (CONDA_PKGS_DIRS, e.g. CI's, kept between runs).
		if test -z "${CONDA_PKGS_DIRS:-}"; then
			local home; home=$(mktemp -d)   # as conda_ below: no user config
			HOME="$home" XDG_CONFIG_HOME="$home" ./src/miniforge/bin/conda clean --tarballs -y -q >> src/installation.log 2>&1
			rm -rf "$home"
		fi
		echo "GRACy is installed: every environment is up to date."
		exit 0
	fi
	echo
	echo "GRACy's installation is INCOMPLETE:"
	for part in "${incomplete[@]}"; do echo "  $part"; done
	echo "Run \`bash install.sh\` again: it keeps what is already installed and retries the rest."
	echo "If the same part fails again, the reason is above and in src/installation.log."
	exit 1
}

touch src/installation.log
if test -x "./src/miniforge/bin/conda"; then
	echo "Miniforge already installed"
else
	echo "Installing Miniforge $MINIFORGE_VERSION. Please wait...."
	if ! test -f "src/$MINIFORGE_INSTALLER"; then
		echo "Downloading the Miniforge installer...."
		# Under a temporary name until it is complete: wget leaves what it got when a download breaks
		# off, and the next run would take that for the installer (#283).
		wget -nv -O "src/$MINIFORGE_INSTALLER.part" \
			"https://github.com/conda-forge/miniforge/releases/download/$MINIFORGE_VERSION/$MINIFORGE_INSTALLER" \
			>> src/installation.log 2>&1 \
			&& mv "src/$MINIFORGE_INSTALLER.part" "src/$MINIFORGE_INSTALLER"
		rm -f "src/$MINIFORGE_INSTALLER.part"
	fi
	rm -rf ./src/miniforge   # half-made, as it has no conda: the installer refuses a folder that exists
	test -f "src/$MINIFORGE_INSTALLER" \
		&& bash "src/$MINIFORGE_INSTALLER" -b -p ./src/miniforge >> src/installation.log 2>&1
	if test -x "./src/miniforge/bin/conda"; then
		echo "Miniforge successfully installed"
	else
		echo "Miniforge was not installed. Please check file src/installation.log for details"
		rm -f "src/$MINIFORGE_INSTALLER"   # it may be what is broken: the next run downloads it again
		incomplete+=("Miniforge: not installed")
		finish
	fi
fi

# A scratch HOME while conda runs, so no user config (~/.condarc, e.g. the one GRACy's old installer
# wrote, which lists Anaconda's `defaults`) can change what is installed.
condaHome=$(mktemp -d)
conda_ () { HOME="$condaHome" XDG_CONFIG_HOME="$condaHome" ./src/miniforge/bin/conda "$@"; }
# An env is up to date when its packages are exactly its lock's (#231): `conda list --explicit --md5`
# against the lock's package lines, both sorted (the lock's comment and @EXPLICIT lines ignored).
matches_lock () {  # matches_lock <folder> <lock>
	diff -q <(grep '^http' "$2" | sort) <(conda_ list -p "./src/$1" --explicit --md5 2>/dev/null | grep '^http' | sort) >/dev/null
}
# Why a conda run failed, from its output (#398): "disk" (the disk or the quota is full), "network" (conda
# couldn't download: no connection, or a proxy in the way), or "other".
env_failure () {
	case "$1" in
	*"Disk quota exceeded"*|*"No space left on device"*) echo disk;;
	*CondaHTTPError*|*"CONNECTION FAILED"*|*ProxyError*|*"Failed to establish a new connection"*|\
	*"Temporary failure in name resolution"*|*"Could not resolve host"*|*"Network is unreachable"*) echo network;;
	*) echo other;;
	esac
}
# What the terminal says about a failed try: a plain sentence if the cause is recognised, then the last
# lines of conda's output, which may be the only copy when the disk is full (#398).
say_why () {  # say_why <kind> <conda's output>
	case "$1" in
	disk) echo "The disk or your quota is full where GRACy is being installed ($installationPath): it needs about $NEEDED_GB GB. Free some space, or ask for a bigger quota, then run \`bash install.sh\` again.";;
	network) echo "conda couldn't download GRACy's packages: there is no network, or a proxy or firewall is in the way. Check that this computer can reach https://conda.anaconda.org, then run \`bash install.sh\` again.";;
	esac
	echo "conda's last lines:"
	printf '%s\n' "$2" | grep -v '^[[:space:]]*$' | tail -n 5 | sed 's/^/    /'
}
# Why the install stopped, if it did: the envs after it aren't tried, and each says so.
stopped=""
# Creates ./src/$folder from $lock, for the env the loop below is at, and checks it as strictly as an
# existing one: its main program is there and its packages are its lock's. A failure is usually a dropped
# download, so it gets one more try (#283). What a failed try leaves is deleted. conda's output is kept in
# memory as well as logged, as a full disk can't take the log either (#398). A full disk isn't retried, and
# sets $stopped; so does no network, if the retry fails the same way.
create_env () {
	local try out kind first=""
	for try in 1 2; do
		if out=$(conda_ create -q -y -p "./src/$folder" --file "$lock" 2>&1); then
			printf '%s\n' "$out" >> src/installation.log 2>/dev/null
			if test -x "./src/$folder/bin/$check" && matches_lock "$folder" "$lock"; then
				return 0
			fi
			out="$folder: its packages differ from envs/$env.lock, or $check is missing"
			echo "$out" >> src/installation.log 2>/dev/null
			kind=other
		else
			printf '%s\n' "$out" >> src/installation.log 2>/dev/null
			kind=$(env_failure "$out")
		fi
		rm -rf "./src/$folder"
		say_why "$kind" "$out"
		if test $kind = disk; then
			stopped="the disk or your quota is full"
			return 1
		fi
		if test $try = 2; then
			test $kind = network && test "$first" = network && stopped="conda couldn't download"
			return 1
		fi
		first=$kind
		echo "$folder env failed to install; trying once more...."
	done
}
# How an env that create_env gave up on is listed at the end: with the reason, if the install stopped.
because () { test -n "$stopped" && echo " ($stopped)"; }
# An env that differs is rebuilt from its lock, not updated in place: `conda install --file` adds and
# replaces but never removes (#195's way, which left what a lock dropped). A conda env can't be moved
# (its own path is written into its files), so the old env is moved aside, the new one is created at the
# real path, and the old one is put back if that fails. A run stopped mid-rebuild leaves <env>.old: the
# next run puts it back first (unless the new env was complete), then compares again.
for spec in $ENVS; do
	env=${spec%%:*}; rest=${spec#*:}; folder=${rest%%:*}; check=${rest#*:}
	lock="./envs/$env.lock"; old="./src/$folder.old"
	if test -d "$old"; then
		if test -x "./src/$folder/bin/$check" && matches_lock "$folder" "$lock"; then
			rm -rf "$old"   # the rebuild had finished; only the old env's removal was left
		else
			rm -rf "./src/$folder"; mv "$old" "./src/$folder"
			echo "Restored the $env env ($folder) from an interrupted rebuild"
		fi
	fi
	if test -x "./src/$folder/bin/$check"; then
		if matches_lock "$folder" "$lock"; then
			echo "$folder env up to date"
			continue
		fi
		if test -n "$stopped"; then
			incomplete+=("$folder: not tried ($stopped)")
			continue
		fi
		echo "Rebuilding the $env env ($folder): its packages differ from envs/$env.lock. Please wait...."
		mv "./src/$folder" "$old"
		if create_env; then
			rm -rf "$old"
			echo "$folder env rebuilt"
		else
			mv "$old" "./src/$folder"
			echo "$folder env could not be rebuilt; the old one is kept. The reason is above, and in src/installation.log"
			incomplete+=("$folder: not rebuilt; the old version is kept$(because)")
		fi
		continue
	fi
	if test -n "$stopped"; then
		incomplete+=("$folder: not tried ($stopped)")
		continue
	fi
	echo "Installing the $env env ($folder). Please wait...."
	if create_env; then
		echo "$folder env successfully installed"
	else
		echo "$folder env was not installed. The reason is above, and in src/installation.log"
		incomplete+=("$folder: not installed$(because)")
	fi
done
rm -rf "$condaHome"

# lofreq's call-parallel wrapper needs one Python 2 division restored under Python 3 (ADR-0005).
# Applied on fresh and existing installs alike; harmless to repeat. Unpatched, GRACy runs but lofreq's
# quality threshold can shift, so the install is incomplete (#283).
if test -x "./src/condaLofreq/bin/lofreq"; then
	bash ./src/scripts/utils/patch_lofreq.sh "$(pwd)" 2>&1 | tee -a src/installation.log
	if test ${PIPESTATUS[0]} != 0; then
		echo "lofreq call-parallel could not be patched. Please check the message above"
		incomplete+=("LoFreq: call-parallel not patched")
	fi
fi

# The old envs are no longer used: src/conda (Miniconda, GRACy's Python and every tool before #193)
# and src/conda2 (Python 2, before #17). They are left in place, not deleted.
for old in conda conda2; do
	if test -d "./src/$old"; then
		echo "Note: src/$old (an old env) is no longer used and can be deleted."
	fi
done

# A user's conda configuration listing Anaconda's `defaults` (the old installer wrote one to ~/.condarc): pointed
# out, never edited (#226). Run with the user's real HOME; it never fails the install.
bash ./src/scripts/utils/check_condarc.sh

finish
