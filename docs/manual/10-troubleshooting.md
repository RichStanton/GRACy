# 10. Troubleshooting and known limitations

*Still to be written ([#274](https://github.com/RichStanton/GRACy/issues/274)).* This chapter will cover what a failed sample means and where to look, common failures and their messages, what a warning asks you to check, and GRACy's known limitations.

Until then, these are the known limitations:

- **Spaces in paths.** Assembly fails if the path of its read files has a space in it, and annotation
  fails if the path of its output folder does. The other modules work. GRACy's own folder can't have one
  either ([chapter 2](02-installing.md#choose-the-folder-first)).
- **Linux only.** There is no native Windows or macOS version.
