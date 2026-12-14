# 10. Troubleshooting and known limitations

*Still to be written ([#274](https://github.com/RichStanton/GRACy/issues/274)).* This chapter will cover what a failed sample means and where to look, common failures and their messages, what a warning asks you to check, and GRACy's known limitations.

Until then, these are the known limitations:

- **Some output folders are refused.** Assembly, annotation and `run_pipeline.py` can't work in a folder
  whose path has a space or certain other characters in it. They tell you before anything runs. [Chapter
  3](03-launching-and-the-gui.md#naming-output-folders-and-samples) says which names always work. Input
  files can be anywhere, except for
  [SNP calling](08-snp-calling.md#the-reads). GRACy's own folder can't have a space in its path either ([chapter
  2](02-installing.md#choose-the-folder-first)).
- **Linux only.** There is no native Windows or macOS version.
