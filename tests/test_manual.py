"""The user manual's skeleton and build (#266, ADR-0009).

The manual is Markdown in docs/manual/, one file per chapter, built to a PDF by docs/manual/build.sh
(pandoc, typst as the PDF engine) from a docs env that install.sh doesn't install. Its screenshots come
from docs/manual/screenshots.py, which opens GRACy's windows with Qt's offscreen platform. The PDF
build itself is checked in CI (.github/workflows/manual.yml), where the docs env is created; these
tests need neither pandoc nor a display.
"""

import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANUAL = os.path.join(REPO, "docs", "manual")

# ADR-0009's chapters, in order.
CHAPTERS = [
    "What GRACy is",
    "Installing",
    "Launching and the GUI",
    "Reads filtering",
    "Genotyping",
    "De novo assembly",
    "Annotation",
    "SNP calling",
    "ENA submission",
    "Troubleshooting and known limitations",
    "Running the whole pipeline",
    "Differences from upstream GRACy",
]


def read(*parts):
    with open(os.path.join(REPO, *parts)) as fh:
        return fh.read()


def chapter_files():
    return sorted(f for f in os.listdir(MANUAL) if re.match(r"\d\d-.*\.md$", f))


def links(text):
    """The link and image targets in Markdown text, outside its code blocks."""
    text = re.sub(r"(?ms)^```.*?^```", "", text)
    return re.findall(r"\]\(([^)\s]+)\)", text)


def anchors(text):
    """The anchors GitHub gives a Markdown file's headings."""
    headings = re.findall(r"(?m)^#+ (.*)$", re.sub(r"(?ms)^```.*?^```", "", text))
    return {re.sub(r"[^\w\- ]", "", h.replace("`", "").lower()).replace(" ", "-") for h in headings}


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


class TheChapters(unittest.TestCase):
    def test_twelve_chapters_in_order_each_headed_with_its_number_and_title(self):
        files = chapter_files()
        self.assertEqual(len(files), len(CHAPTERS), files)
        for number, (name, title) in enumerate(zip(files, CHAPTERS), start=1):
            with self.subTest(name):
                self.assertTrue(name.startswith("%02d-" % number))
                first = read("docs", "manual", name).splitlines()[0]
                self.assertEqual(first, "# %d. %s" % (number, title))

    def test_the_index_links_every_chapter(self):
        index = read("docs", "manual", "README.md")
        for name in chapter_files():
            with self.subTest(name):
                self.assertIn("(%s)" % name, index)

    def test_every_image_a_chapter_shows_exists(self):
        for name in chapter_files():
            for image in re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", read("docs", "manual", name)):
                with self.subTest(chapter=name, image=image):
                    self.assertTrue(os.path.isfile(os.path.join(MANUAL, image)))


    def test_every_chapter_is_written(self):   # #267, #268, #269, #270, #271, #272, #273, #274, #275, #276
        for name in chapter_files():
            with self.subTest(name):
                self.assertNotIn("Still to be written", read("docs", "manual", name))

    def test_every_relative_link_leads_somewhere(self):
        pages = [("README.md",)] + [("docs", "manual", f) for f in chapter_files() + ["README.md"]]
        for page in pages:
            for target in links(read(*page)):
                if re.match(r"https?:", target):
                    continue
                with self.subTest(page=page[-1], target=target):
                    path, _, anchor = target.partition("#")
                    full = os.path.normpath(os.path.join(REPO, *page[:-1], path)) if path else os.path.join(REPO, *page)
                    self.assertTrue(os.path.exists(full), full)
                    if anchor:
                        with open(full) as fh:
                            self.assertIn(anchor, anchors(fh.read()))


class TheReadme(unittest.TestCase):
    """A quick start (#267): what GRACy is, installing, launching, and where the manual is."""

    # A phrase from each section the README used to hold -> the chapter that is now its one home.
    MOVED = {
        "must not contain whitespace": "02-installing.md",
        "GRACY_SCALE": "03-launching-and-the-gui.md",
        "Read1_toAssemble": "06-de-novo-assembly.md",
        "make_confs.py --reads": "06-de-novo-assembly.md",
        "Leave intermediate files": "06-de-novo-assembly.md",
        "run_pipeline.py --reads": "11-running-the-whole-pipeline.md",
    }

    def test_it_installs_launches_and_links_the_manual(self):
        readme = read("README.md")
        for text in ("bash install.sh", "./GRACy.py", "(docs/manual/README.md)"):
            with self.subTest(text):
                self.assertIn(text, readme)

    def test_what_it_held_beyond_that_is_in_the_manual_only(self):
        for text, chapter in self.MOVED.items():
            with self.subTest(text):
                self.assertNotIn(text, read("README.md"))
                self.assertIn(text, read("docs", "manual", chapter))


class TheCitation(unittest.TestCase):
    """How to cite GRACy (#380): the original paper and this fork, the same in CITATION.cff and chapter 1."""

    DOI = "10.1093/ve/veaa099"
    REPO_URL = "https://github.com/RichStanton/GRACy-NG"

    def test_citation_cff_names_the_paper_first_and_this_fork(self):
        cff = read("CITATION.cff")
        self.assertRegex(cff, r'(?m)^cff-version: 1\.2\.0$')
        self.assertRegex(cff, r'(?m)^repository-code: "?%s"?$' % re.escape(self.REPO_URL))
        preferred = cff.split("preferred-citation:", 1)[1].split("\nreferences:", 1)[0]
        self.assertIn(self.DOI, preferred)
        self.assertIn("Virus Evolution", preferred)
        self.assertIn(self.DOI, cff.split("\nreferences:", 1)[1])

    FORK_AUTHORS = [("Camiolo", "Salvatore"), ("Stanton", "Richard"), ("Keddie", "Iain")]

    def test_the_fork_names_the_same_authors_in_both(self):
        # #388: the fork's authors, in this order, in CITATION.cff and in chapter 1's entry for the fork.
        cff = read("CITATION.cff").split("\nauthors:", 1)[1].split("\nrepository-code:", 1)[0]
        self.assertEqual(re.findall(r"family-names: (.+)\n\s+given-names: (.+)", cff), self.FORK_AUTHORS)
        section = read("docs", "manual", "01-what-gracy-is.md").split("## Citing GRACy", 1)[1]
        entry = next(item for item in section.split("\n- ") if self.REPO_URL in item)
        self.assertTrue(entry.startswith(", ".join(f"{family} {given[0]}" for family, given in self.FORK_AUTHORS) + ". "), entry)

    def test_chapter_1_gives_both_and_the_readme_links_it(self):
        chapter = read("docs", "manual", "01-what-gracy-is.md")
        self.assertIn("citing-gracy", anchors(chapter))
        section = chapter.split("## Citing GRACy", 1)[1].split("\n## ", 1)[0]
        self.assertIn("https://doi.org/" + self.DOI, section)
        self.assertIn(self.REPO_URL, section)
        self.assertIn("(docs/manual/01-what-gracy-is.md#citing-gracy)", read("README.md"))


class TheDocsEnv(unittest.TestCase):
    def test_pandoc_and_typst_from_conda_forge_in_an_explicit_lock(self):
        self.assertRegex(read("envs", "docs.yml"), r"(?m)^\s*-\s*pandoc=")
        self.assertRegex(read("envs", "docs.yml"), r"(?m)^\s*-\s*typst=")
        lock = read("envs", "docs.lock").splitlines()
        self.assertIn("@EXPLICIT", lock)
        urls = [line for line in lock if line.startswith("http")]
        names = {url.rsplit("/", 1)[1].rsplit("-", 2)[0] for url in urls}
        self.assertTrue({"pandoc", "typst"} <= names, names)
        for url in urls:
            self.assertTrue(url.startswith("https://conda.anaconda.org/conda-forge/"), url)

    def test_install_sh_does_not_install_it(self):
        envs = re.search(r'(?m)^ENVS="([^"]*)"', read("install.sh")).group(1)
        self.assertNotIn("docs", [spec.split(":")[0] for spec in envs.split()])
        self.assertNotIn("condaDocs", envs)

    def test_a_docs_lock_change_does_not_start_the_pipeline_smoke_tests(self):
        # The smoke workflow runs on a PR changing an env's lock; the docs env runs no pipeline.
        self.assertIn("docs.lock", read(".github", "workflows", "smoke.yml"))


class TheBuild(unittest.TestCase):
    def test_without_the_docs_env_or_a_conda_it_fails_and_says_what_it_needs(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, DOCS_ENV=os.path.join(tmp, "condaDocs"), CONDA=os.path.join(tmp, "no-conda"))
            out = os.path.join(tmp, "manual.pdf")
            result = subprocess.run(["bash", os.path.join(MANUAL, "build.sh"), out], env=env,
                                    capture_output=True, text=True, timeout=60)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("docs env", result.stderr)
            self.assertIn("install.sh", result.stderr)
            self.assertFalse(os.path.exists(out))
            self.assertFalse(os.path.exists(os.path.join(tmp, "condaDocs")))

    DOCS_ENV = os.environ.get("DOCS_ENV", os.path.join(REPO, "src", "condaDocs"))

    @unittest.skipUnless(os.path.exists(os.path.join(DOCS_ENV, "bin", "pandoc")),
                         "no docs env (bash docs/manual/build.sh creates it); runs in manual.yml")
    def test_a_link_lands_in_its_own_chapter_when_chapters_share_a_heading(self):   # #370
        # Both chapters have "Warnings". The real build.sh and pdf-links.lua run on them, and the typst
        # they make (kept with MANUAL_TYP) is read for where each link goes. A link's text names its target:
        # "to-beta-warnings" is Beta's Warnings, "to-beta" Beta's title.
        chapters = {
            "01-alpha.md": "# 1. Alpha\n\n## Warnings\n\n[to-alpha-warnings](#warnings) "
                           "[to-beta-warnings](02-beta.md#warnings) [to-beta](02-beta.md) "
                           "[to-repo](../../operations/x.md)\n",
            "02-beta.md": "# 2. Beta\n\n## Warnings\n\n[to-beta-warnings](#warnings) "
                          "[to-alpha-warnings](01-alpha.md#warnings) [to-alpha](01-alpha.md)\n",
        }
        with tempfile.TemporaryDirectory() as tmp:
            manual = os.path.join(tmp, "docs", "manual")
            os.makedirs(manual)
            for name in ("build.sh", "pdf-links.lua"):
                shutil.copy(os.path.join(MANUAL, name), manual)
            shutil.copy(os.path.join(REPO, "pyproject.toml"), tmp)   # the title page's version (#394)
            for name, text in chapters.items():
                with open(os.path.join(manual, name), "w") as fh:
                    fh.write(text)
            typ = os.path.join(tmp, "manual.typ")
            env = dict(os.environ, DOCS_ENV=self.DOCS_ENV, CONDA=os.path.join(tmp, "no-conda"), MANUAL_TYP=typ)
            result = subprocess.run(["bash", os.path.join(manual, "build.sh"), os.path.join(tmp, "m.pdf")],
                                    env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr)
            with open(typ) as fh:
                lines = fh.read().splitlines()

        where = {}   # a heading's label -> (its chapter's name, its own name)
        chapter = None
        for line, after in zip(lines, lines[1:]):
            heading = re.match(r"(=+) (.*)$", line)
            label = re.match(r"<([^>]+)>$", after)
            if heading and label:
                name = re.sub(r"^[\d\\.]+\s*", "", heading.group(2).replace("\\", "")).lower()
                if heading.group(1) == "=":
                    chapter = name
                where[label.group(1)] = (chapter, name)
        self.assertEqual({c for c, _ in where.values()}, {"alpha", "beta"}, lines)

        links = re.findall(r"#link\(<([^>]+)>\)\[([^\]]*)\]", "\n".join(lines))
        self.assertEqual(len(links), 6, lines)
        for label, text in links:
            with self.subTest(text, label=label):
                self.assertIn(label, where)
                target = text.split("-")[1:]
                expected = (target[0], target[1] if len(target) > 1 else target[0])
                self.assertEqual(where[label], expected)
        self.assertIn('#link("https://github.com/RichStanton/GRACy-NG/blob/master/operations/x.md")',
                      "\n".join(lines))

    def test_ci_builds_the_pdf_on_a_pr_touching_the_manual(self):
        workflow = read(".github", "workflows", "manual.yml")
        self.assertIn("docs/manual/**", workflow)
        self.assertIn("docs/manual/build.sh", workflow)
        self.assertIn("upload-artifact", workflow)


class TheScreenshots(unittest.TestCase):
    """`--quick` leaves out the captures that need a real batch run; `--list` names every image."""

    def run_script(self, *args, path=None):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        if path is not None:
            env["PATH"] = path
        result = subprocess.run([sys.executable, os.path.join(MANUAL, "screenshots.py")] + list(args),
                                env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def test_captures_the_reads_filtering_window_with_no_display_and_the_same_files_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_script("--quick", "--out", tmp)
            first = sorted(os.listdir(tmp))
            self.assertIn("readsfiltering-window.png", first)
            width, height = png_size(os.path.join(tmp, "readsfiltering-window.png"))
            self.assertGreater(width, 400)
            self.assertGreater(height, 300)
            self.run_script("--quick", "--out", tmp)
            self.assertEqual(sorted(os.listdir(tmp)), first)

    def test_the_committed_images_are_the_ones_it_makes(self):
        listed = self.run_script("--list").stdout.split()
        self.assertEqual(sorted(f for f in os.listdir(os.path.join(MANUAL, "img")) if f.endswith(".png")),
                         sorted(listed))

    @unittest.skipUnless(shutil.which("Xvfb"), "Xvfb not installed (apt install xvfb)")
    def test_captures_the_real_launcher_with_every_module_button_drawn(self):   # #267
        from PIL import Image
        sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
        import launcher
        with tempfile.TemporaryDirectory() as tmp:
            self.run_script("--quick", "--out", tmp)
            with Image.open(os.path.join(tmp, "launcher.png")) as image:
                image = image.convert("RGB")
        self.assertEqual(image.size, launcher.WINDOW)
        for name, _icon, x, y, size in launcher.TILES + [("logo",) + launcher.LOGO]:
            with self.subTest(name):
                tile = image.crop((x, y, x + size, y + size))
                self.assertGreater(len(tile.getcolors(size * size)), 50)   # an icon, not a blank button

    def test_without_xvfb_the_launcher_is_skipped_and_it_says_so(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as empty:
            result = self.run_script("--quick", "--out", tmp, path=empty)
            self.assertNotIn("launcher.png", os.listdir(tmp))
            self.assertIn("readsfiltering-window.png", os.listdir(tmp))
        self.assertIn("launcher.png", result.stderr)
        self.assertIn("xvfb", result.stderr)


class The2020Pdf(unittest.TestCase):
    def test_archived_not_at_the_repo_root(self):
        self.assertFalse(os.path.exists(os.path.join(REPO, "GRACy manual.pdf")))
        archived = [f for f in os.listdir(os.path.join(REPO, "operations", "archive")) if f.endswith(".pdf")]
        self.assertEqual(len(archived), 1, archived)

    def test_nothing_maintained_points_at_its_old_path(self):
        tracked = subprocess.run(["git", "-C", REPO, "ls-files"], capture_output=True, text=True).stdout.split("\n")
        # Historical copies (archive/, agent_workspace/, operations/archive/, the journal) are left as they were.
        skip = ("archive/", "agent_workspace/", "operations/archive/", "operations/journal/", "operations/decisions/")
        for path in tracked:
            if not path.endswith((".md", ".py", ".sh", ".yml")) or path.startswith(skip):
                continue
            if path == "tests/test_manual.py":
                continue
            with self.subTest(path):
                self.assertNotIn("GRACy manual.pdf", read(path))


if __name__ == "__main__":
    unittest.main()
