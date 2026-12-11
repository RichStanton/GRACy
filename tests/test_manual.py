"""The user manual's skeleton and build (#266, ADR-0009).

The manual is Markdown in docs/manual/, one file per chapter, built to a PDF by docs/manual/build.sh
(pandoc, typst as the PDF engine) from a docs env that install.sh doesn't install. Its screenshots come
from docs/manual/screenshots.py, which opens GRACy's windows with Qt's offscreen platform. The PDF
build itself is checked in CI (.github/workflows/manual.yml), where the docs env is created; these
tests need neither pandoc nor a display.
"""

import os
import re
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

    def test_ci_builds_the_pdf_on_a_pr_touching_the_manual(self):
        workflow = read(".github", "workflows", "manual.yml")
        self.assertIn("docs/manual/**", workflow)
        self.assertIn("docs/manual/build.sh", workflow)
        self.assertIn("upload-artifact", workflow)


class TheScreenshots(unittest.TestCase):
    def run_script(self, out):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        result = subprocess.run([sys.executable, os.path.join(MANUAL, "screenshots.py"), "--out", out],
                                env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr)
        return sorted(os.listdir(out))

    def test_captures_the_reads_filtering_window_with_no_display_and_the_same_files_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = self.run_script(tmp)
            self.assertIn("readsfiltering-window.png", first)
            width, height = png_size(os.path.join(tmp, "readsfiltering-window.png"))
            self.assertGreater(width, 400)
            self.assertGreater(height, 300)
            self.assertEqual(self.run_script(tmp), first)

    def test_the_committed_images_are_the_ones_it_makes(self):
        with tempfile.TemporaryDirectory() as tmp:
            made = self.run_script(tmp)
        self.assertEqual(sorted(f for f in os.listdir(os.path.join(MANUAL, "img")) if f.endswith(".png")), made)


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
