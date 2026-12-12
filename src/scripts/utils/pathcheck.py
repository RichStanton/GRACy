"""The characters a module's tools can't handle in the path of its output folder, or in a sample's
name, which names a folder there (#284).

Input files can be anywhere and called anything: each module gives its tools links to them, or copies,
with plain names. The output folder can't be hidden that way, because the tools work from its real
path, so an awkward one is refused before anything runs. The lists were measured with the real tools,
one character at a time, and tests/test_path_characters.py keeps them true.
"""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Tools:
    """A module's tools, and what they can't handle in a path."""
    module: str
    characters: str
    any_whitespace: bool = False   # every kind, not only those in `characters`
    non_ascii: bool = False

    def refuses(self, character):
        return (character in self.characters or (self.any_whitespace and character.isspace())
                or (self.non_ascii and not character.isascii()))


# SPAdes runs shell commands in its folder, and refuses non-ASCII paths. A folder with * or ? in its name
# fails only beside one whose name it matches. The colon is BLAST's: -db takes it as part of a list.
ASSEMBLY = Tools("assembly", "\"'\\$&();|<>*?:`", any_whitespace=True, non_ascii=True)
# makeblastdb and the -db option of the BLAST searches.
ANNOTATION = Tools("annotation", " \"\\:")

_NAMES = {" ": "a space", "\t": "a tab", "\n": "a line break", "\r": "a line break", "\"": "a double quote (\")",
          "'": "an apostrophe (')", "`": "a backtick (`)", "\\": "a backslash (\\)"}


def _name(character):
    if character in _NAMES:
        return _NAMES[character]
    return "\"%s\"" % character if character.isprintable() else "the character U+%04X" % ord(character)


def found(text, tools):
    """The characters in `text` that `tools` can't handle, each named once, in order."""
    return list(dict.fromkeys(_name(c) for c in text if tools.refuses(c)))


def listed(names, word="and"):
    """'a', 'a and b', 'a, b and c'."""
    return names[0] if len(names) == 1 else "%s %s %s" % (", ".join(names[:-1]), word, names[-1])


def _one_line(path):
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in path)


def folder_problem(folder, tools, what="The output folder's path", advice="Choose a folder"):
    """Why `tools` can't work in `folder` (which needn't exist yet), as one line that says what to do;
    None if they can. The folder's real path decides: it's the one the tools see."""
    real = os.path.realpath(folder)
    names = found(real, tools)
    if not names:
        return None
    without = {1: "doesn't", 2: "has neither"}.get(len(names), "has none of them")
    return "%s contains %s, which the %s tools can't handle. %s whose path %s: %s" % (
        what, listed(names), tools.module, advice, without, _one_line(real))
