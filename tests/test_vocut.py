"""End-to-end rendering, portability and invalid-input regressions, no packages needed."""

import base64
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "vocut"
EXAMPLES = ROOT / "examples"
ARTICLE = SKILL / "assets" / "stone-bell.md"


class VoCutTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        self.input = self.workspace / "试用 稿.md"
        self.output = self.input.with_suffix(".html")
        self.script = SKILL / "scripts" / "vocut.py"

    def run_cli(self, *options, success=True):
        result = subprocess.run(
            [sys.executable, "-IS", str(self.script), str(self.input), *map(str, options)],
            cwd=self.workspace, capture_output=True, text=True, encoding="utf-8",
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
        return result

    def write(self, text):
        self.input.write_text(text, encoding="utf-8")

    def html(self):
        return self.output.read_text(encoding="utf-8")

    def test_fresh_install_rebuilds_annotated_example(self):
        installed = self.workspace / "empty home" / "skills" / "vocut"
        shutil.copytree(SKILL, installed)
        self.script = installed / "scripts" / "vocut.py"
        self.input = installed / "assets" / ARTICLE.name
        self.run_cli("--check")
        self.assertFalse(self.input.with_suffix(".html").exists())
        self.run_cli("-o", self.output)
        self.assertEqual(self.output.read_bytes(), (EXAMPLES / "stone-bell.html").read_bytes())
        self.assertNotIn(str(installed), self.html())

    def test_portable_images_and_second_article(self):
        self.input = EXAMPLES / "visual-essay.md"
        media = EXAMPLES / "media"
        self.run_cli("--images", media, "--output", self.output)
        self.assertEqual(self.output.read_bytes(), (EXAMPLES / "visual-essay.html").read_bytes())
        for image in media.glob("*.png"):
            self.assertIn(base64.b64encode(image.read_bytes()).decode(), self.html())
            self.assertNotIn(image.name, self.html())

    def test_plain_draft_preserves_sentences_and_closing_quotes(self):
        passage = '我读这篇文章，还有一点警醒。童子敲石时，在场的人也都亲眼看了、亲耳听了。'
        self.write('\ufeff# 读图\n\n' + passage + '\n\n“哪块石头敲不响？”苏轼却把问题倒过来问。')
        self.run_cli()
        self.assertIn("我读这篇文章，还有一点警醒。</h2>", self.html())
        self.assertIn("童子敲石时，在场的人也都亲眼看了、亲耳听了。</p>", self.html())
        self.assertIn("“哪块石头敲不响？”</h2>", self.html())
        self.assertEqual(self.html().count('class="beat plain"'), 2)
        self.assertNotIn("石钟山记", self.html())

    def test_english_interface_without_sample_copy(self):
        self.write("Voiceover-first long-form video editor.\n\nDesigned for knowledge creators.")
        self.run_cli("--lang", "en")
        self.assertIn('<html lang="en">', self.html())
        self.assertIn("Voiceover-first long-form video editor.", self.html())
        self.assertNotIn("石钟山", self.html())
        self.assertIn("试用 稿", self.html())

    def test_markup_is_text_and_notes_are_private(self):
        self.write("# <title> &\n<!-- cue\nprivate -->\n## <b>tag</b>\n</script><img onerror=alert(1)>")
        self.run_cli()
        self.assertIn("&lt;title&gt; &amp;", self.html())
        self.assertIn("&lt;/script&gt;&lt;img", self.html())
        self.assertEqual(self.html().count("</script>"), 1)
        self.assertNotIn("private", self.html())

    def test_missing_text_and_broken_scene_report_reason(self):
        cases = [
            ("", "讲稿"), ("# 石钟山记", "讲稿"), ("## 湖口", "缺少正文"),
            ("## 岸上\n@原话 余方心動欲還\n苏轼", "@出处"),
            ("## 岸上\n@对照 童子 | 舟中\n苏轼", "第 2 行"),
            ("## 湖口\n@并列 石孔 |\n苏轼", "第 2 行"),
            ("## 湖口\n@焦点 崖脚\n@图 1.png | 船\n苏轼", "第 3 行"),
            ("# 湖口\n<!-- 不展示", "注释"),
        ]
        for content, hint in cases:
            with self.subTest(content=content):
                self.write(content)
                self.assertIn(hint, self.run_cli(success=False).stderr)
                self.assertFalse(self.output.exists())

    def test_unsafe_and_malformed_reference_links_fail(self):
        for link in ["javascript:alert(1)", "file:///etc", "https://", "https://[", "https://a:b@host"]:
            with self.subTest(link=link):
                self.write("## 石钟山记\n@出处 苏轼 | " + link + "\n读图")
                self.assertIn("出处", self.run_cli(success=False).stderr)
                self.assertFalse(self.output.exists())

    def test_image_requires_consent_and_stays_under_image_root(self):
        images = self.workspace / "media"
        images.mkdir()
        secret = self.workspace / "outside.png"
        shutil.copyfile(EXAMPLES / "cover.png", secret)
        self.write("## 读图\n@图 outside.png | 封面\n读图")
        self.assertIn("--images", self.run_cli(success=False).stderr)
        (images / "bad.png").write_bytes(b"not an image")
        for name in ("../outside.png", str(secret), "missing.png", "bad.png", "https://invalid"):
            with self.subTest(name=name):
                self.write("## 读图\n@图 " + name + " | 封面\n读图")
                self.run_cli("--images", images, success=False)
                self.assertFalse(self.output.exists())
        try:
            (images / "linked.png").symlink_to(secret)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.write("## 读图\n@图 linked.png | 封面\n读图")
        self.assertIn("目录内", self.run_cli("--images", images, success=False).stderr)

    def test_custom_cover_works_without_embedded_default_art(self):
        self.write("# 读图\n@封面 cover.png | 版画\n## 湖口\n两种听法")
        self.run_cli("--images", EXAMPLES)
        self.assertIn('alt="版画" src="data:image/png;base64,', self.html())
        self.assertNotIn('id="ridge"', self.html())

    def test_plain_example_reproduces_without_images(self):
        self.input = EXAMPLES / "评论何时换画面.txt"
        self.run_cli("-o", self.output)
        self.assertEqual(self.output.read_bytes(), (EXAMPLES / "plain.html").read_bytes())

    def test_plain_text_cues_preserve_the_authors_words(self):
        # Take the unannotated copy straight from the public manuscript.
        draft = "\n".join(line for line in (EXAMPLES / "visual-essay.md").read_text("utf-8").splitlines()
                          if not line.startswith(("#", "@"))).strip()
        self.write(draft)
        self.run_cli()
        page = self.html()
        self.assertIn('<strong>白天，</strong>有人举起斧头。', page)
        self.assertIn('<strong>夜里，</strong>船上的人没动手。', page)
        self.assertIn('那个“<mark>方</mark>”字', page)
        self.assertIn('<h2>敲一块石头能听见响，可要是没人敲呢？</h2>', page)
        self.assertIn('<strong>这里请</strong>他回头读一个字。', page)
        self.assertNotIn('<blockquote>', page)
        self.assertNotIn('<aside>', page)

    def test_ordered_dates_in_body_only(self):
        # [SYNTHESIZED] Formatting fixture, no historical assertions.
        dates = "2000 年，A。到了 2001 年，B。"
        for text in (dates, "## A & B\n@焦点 A / B\n" + dates,
                     "In 2000, A. In 2001, B."):
            self.write(text)
            self.run_cli("--force")
            self.assertIn("<time>2000</time>", self.html())
            self.assertIn("<time>2001</time>", self.html())
            self.assertLess(self.html().index("<time>2000"), self.html().index("<time>2001"))
        for text in ("## A\n@正文\n" + dates, "## A\n@出处 " + dates + "\nA",
                     "## A\n@并列 A | B\n" + dates, "2001 年，B。2000 年，A。",
                     "2000 年，A。B。2001 年，C。", "2000, A. 2001, B."):
            self.write(text)
            self.run_cli("--force")
            self.assertNotIn("<time>", self.html())

    def test_plain_and_directed_cover_art(self):
        self.write("## 读图\n两种听法")
        self.run_cli()
        self.assertNotIn('id="ridge"', self.html())
        self.assertNotIn('id="lace"', self.html())
        self.write("@风格 账簿\n## 读图\n两种听法")
        self.run_cli("--force")
        self.assertIn('id="lace"', self.html())
        self.write("@风格 山水\n@风格 账簿\n## 读图\n两种听法")
        self.assertIn("第 2 行", self.run_cli("--check", success=False).stderr)

    def test_equal_and_ordered_items_are_distinct(self):
        self.write("## 听水\n@并列 崖脚的石隙 | 江心的石孔\n原文里能找到的是两处声响相互应和。"
                   "\n## 两次听声\n@先后 举斧敲石 | 乘舟听水\n白天，有人举起斧头。夜里，船上的人没动手。")
        self.run_cli()
        self.assertIn('<ul class="group"><li>崖脚的石隙</li><li>江心的石孔</li></ul>', self.html())
        self.assertIn('<ol class="group"><li>举斧敲石</li><li>乘舟听水</li></ol>', self.html())
        self.assertNotIn('class="pair"', self.html())

    def test_existing_file_and_input_never_silently_overwritten(self):
        self.write("## 回程还有一声\n船绕回两山之间。")
        self.output.write_bytes(b"keep")
        self.assertIn("已存在", self.run_cli(success=False).stderr)
        self.assertEqual(self.output.read_bytes(), b"keep")
        self.assertIn("不能覆盖", self.run_cli("--force", "-o", self.input, success=False).stderr)
        self.run_cli("--force")
        self.assertIn("船绕回两山之间。", self.html())

    def test_bad_encoding_missing_file_and_wrong_extension(self):
        self.assertIn("找不到", self.run_cli(success=False).stderr)
        self.input.write_bytes(b"\xff")
        self.assertIn("UTF-8", self.run_cli(success=False).stderr)
        self.write("回程还有一声")
        self.assertIn(".html", self.run_cli("-o", "draft.md", success=False).stderr)
        self.assertFalse((self.workspace / "draft.md").exists())


if __name__ == "__main__":
    unittest.main()
