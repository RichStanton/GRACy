# Refuse an installation directory GRACy can't support, before touching anything (#96).
bash ./src/scripts/utils/check_install_path.sh "$(pwd)" || exit 1
installationPath=$(pwd)
echo "#!"$installationPath"/src/condaApp/bin/python" >GRACy.py
echo "installationDirectory = \""$installationPath"/\"" >> GRACy.py
echo " " >> GRACy.py
cat GRACy.py ./src/.GRACy_main.py >temp ; mv temp GRACy.py
chmod +x GRACy.py

# GRACy's conda envs (#193, ADR-0008). Miniforge (conda-forge's installer; Anaconda's own channels
# need a paid licence for organisations of 200+ people) installs each env from its explicit lock,
# envs/<env>.lock: the exact builds, nothing solved at install time. envs/<env>.yml is the readable
# source; envs/lock.sh regenerates a lock from it. Re-running install.sh adds any missing env and
# leaves the others as they are.
#   app     -> src/condaApp      GRACy's own Python (3.12, PyQt5 5.15); GRACy.py and every module run on it
#   current -> src/condaCurrent  each tool once its upgrade passed its bar (#61): samtools, bwa, bowtie2, tabix, bgzip, picard, java, varscan, bcftools
#   tools   -> src/condaTools    every other bioinformatics tool, at the versions it had under Miniconda
#   spades  -> src/condaSpades   SPAdes 4.x (ADR-0002)
#   legacy  -> src/condaLegacy   ragout, mummer: frozen at their last release (ADR-0005)
#   lofreq  -> src/condaLofreq   lofreq 2.1.5, on htslib 1.24 until a build against 1.25 exists (#198)
MINIFORGE_VERSION="26.9.4-2"
MINIFORGE_INSTALLER="Miniforge3-$MINIFORGE_VERSION-Linux-x86_64.sh"
ENVS="app:condaApp:python current:condaCurrent:samtools tools:condaTools:bedtools spades:condaSpades:spades.py legacy:condaLegacy:ragout lofreq:condaLofreq:lofreq"

touch src/installation.log
if test -x "./src/miniforge/bin/conda"; then
	echo "Miniforge already installed"
else
	echo "Installing Miniforge $MINIFORGE_VERSION. Please wait...."
	if ! test -f "src/$MINIFORGE_INSTALLER"; then
		echo "Downloading the Miniforge installer...."
		wget -q -O "src/$MINIFORGE_INSTALLER" \
			"https://github.com/conda-forge/miniforge/releases/download/$MINIFORGE_VERSION/$MINIFORGE_INSTALLER"
	fi
	bash "src/$MINIFORGE_INSTALLER" -b -p ./src/miniforge >> src/installation.log 2>&1
	if test -x "./src/miniforge/bin/conda"; then
		echo "Miniforge successfully installed"
	else
		echo "Miniforge was not installed. Please check file src/installation.log for details"
		exit 1
	fi
fi

# A scratch HOME while conda runs, so no user config (~/.condarc, e.g. the one GRACy's old installer
# wrote, which lists Anaconda's `defaults`) can change what is installed.
condaHome=$(mktemp -d)
# Each env keeps a copy of the lock it was installed from (.gracy-env.lock). An env whose copy differs
# from envs/<env>.lock (an env step changed it, #195), or that has none, is brought up to the lock with
# `conda install --file`: the lock's exact builds, nothing solved. The copy is written only on success,
# so a failed update is tried again next time.
for spec in $ENVS; do
	env=${spec%%:*}; rest=${spec#*:}; folder=${rest%%:*}; check=${rest#*:}
	lock="./envs/$env.lock"; copy="./src/$folder/.gracy-env.lock"
	if test -x "./src/$folder/bin/$check"; then
		if cmp -s "$lock" "$copy"; then
			echo "$folder env up to date"
			continue
		fi
		echo "Updating the $env env ($folder) to envs/$env.lock. Please wait...."
		if HOME="$condaHome" XDG_CONFIG_HOME="$condaHome" ./src/miniforge/bin/conda install -q -y -p "./src/$folder" \
			--file "$lock" >> src/installation.log 2>&1; then
			cp "$lock" "$copy"
			echo "$folder env updated"
		else
			echo "$folder env was not updated. Please check file src/installation.log for details"
		fi
		continue
	fi
	echo "Installing the $env env ($folder). Please wait...."
	HOME="$condaHome" XDG_CONFIG_HOME="$condaHome" ./src/miniforge/bin/conda create -q -y -p "./src/$folder" \
		--file "$lock" >> src/installation.log 2>&1
	if test -x "./src/$folder/bin/$check"; then
		cp "$lock" "$copy"
		echo "$folder env successfully installed"
	else
		echo "$folder env was not installed. Please check file src/installation.log for details"
	fi
done
rm -rf "$condaHome"

# lofreq's call-parallel wrapper needs one Python 2 division restored under Python 3 (ADR-0005).
# Applied on fresh and existing installs alike; harmless to repeat.
if test -f "./src/condaLofreq/bin/lofreq2_call_pparallel.py"; then
	bash ./src/scripts/utils/patch_lofreq.sh "$(pwd)" || echo "lofreq call-parallel could not be patched. Please check the message above"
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
