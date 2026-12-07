"""A fresh scratch folder for one batch (#144).

A module's pipeline writes, and deletes, its temporary files in its scratch folder (glossary: Scratch
folder). That must never be a folder holding the user's own files, such as the folder GRACy was started
from, where reads filtering used to delete every *.bam and move every <sample>* file.

`fresh(batch_dir, module)` makes a new hidden folder, `.scratch_<module>_XXXX`, inside the batch (output)
folder, and removes it afterwards with everything in it, even when the batch raises. Inside the batch
folder because it's writable and on the same filesystem as the results, so moving a result there is a
rename, not a copy (the system temp folder may be small on HPC nodes, and on another filesystem).
A killed process leaves the folder behind; its name says what it is. Qt-free.
"""

import contextlib
import os
import shutil
import tempfile


@contextlib.contextmanager
def fresh(batch_dir, module):
    """Yield the absolute path of a new, empty `.scratch_<module>_XXXX` folder inside `batch_dir` (made
    if it doesn't exist yet); remove the scratch folder after."""
    batch_dir = os.path.abspath(batch_dir)
    os.makedirs(batch_dir, exist_ok=True)
    path = tempfile.mkdtemp(prefix=".scratch_%s_" % module, dir=batch_dir)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
