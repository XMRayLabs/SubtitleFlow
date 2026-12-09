"""翻译目标语言：提示词、缓存指纹、任务参数与界面选择。"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from subtitleflow.api import APIConfig
from subtitleflow.jobs import Job, JobOptions
from subtitleflow.srt import Cue, render
from subtitleflow.translate import PROMPT, prompt, translate


class RecordingClient:
    def __init__(self, config=None, cancel=None):
        self.config = config or APIConfig("https://example.test/v1", "secret", "test")
        self.systems = []
        self.calls = 0

    def check(self):
        pass

    def json_chat(self, system, content):
        self.systems.append(system)
        self.calls += 1
        return [{"id": x["id"], "text": "T"} for x in json.loads(content)]


def cues():
    return [Cue(1, 0, 900, "Hello."), Cue(2, 1000, 1900, "Bye.")]


class TargetLanguageTests(unittest.TestCase):
    def test_default_prompt_is_unchanged_simplified_chinese(self):
        self.assertTrue(PROMPT.startswith("Translate subtitle text into natural Simplified Chinese.\n"))
        self.assertIn("{id,text}", PROMPT)

    def test_prompt_names_the_chosen_language(self):
        self.assertIn("natural French.", prompt("fr"))
        with self.assertRaises(ValueError):
            prompt("xx")

    def test_every_language_has_a_prompt_and_unique_name(self):
        from subtitleflow.translate import LANGUAGES
        names = [name for name, _ in LANGUAGES.values()]
        self.assertEqual(len(names), len(set(names)))
        for code, (_, english) in LANGUAGES.items():
            self.assertIn(f"natural {english}.", prompt(code))

    def test_translate_sends_target_language_prompt(self):
        client = RecordingClient()
        with tempfile.TemporaryDirectory() as tmp:
            translate(cues(), client, 20, Path(tmp) / "c.json", language="en")
        self.assertTrue(client.systems and all("natural English." in s for s in client.systems))

    def test_changing_language_does_not_reuse_cached_translations(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "c.json"
            translate(cues(), RecordingClient(), 20, cache, language="zh-CN")
            again = RecordingClient()
            translate(cues(), again, 20, cache, language="zh-CN")
            self.assertEqual(again.calls, 0)
            other = RecordingClient()
            translate(cues(), other, 20, cache, language="ja")
            self.assertEqual(other.calls, 1)

    def test_job_passes_language_and_rejects_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "a.srt"
            source.write_text(render(cues()), encoding="utf-8")
            api = APIConfig("https://example.test/v1", "secret", "test")
            client = RecordingClient()
            with patch("subtitleflow.jobs.Client", lambda *a, **k: client):
                Job([source], base / "out", JobOptions(mode="translate", target_language="de"),
                    api, threading.Event()).run()
            self.assertIn("natural German.", client.systems[0])
            with self.assertRaises(ValueError):
                Job([source], base / "out", JobOptions(mode="translate", target_language="xx"),
                    api, threading.Event()).run()


class TargetLanguageGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from subtitleflow import gui
        self.window = gui.Window(load_preferences=False)

    def tearDown(self):
        self.window.close()

    def test_language_choice_shown_only_when_translating(self):
        w = self.window
        w.mode.setCurrentIndex(w.mode.findData("merge"))
        self.assertTrue(w.target_language.isHidden())
        w.mode.setCurrentIndex(w.mode.findData("translate"))
        self.assertFalse(w.target_language.isHidden())

    def test_choice_reaches_options_note_and_is_restored(self):
        w = self.window
        w.mode.setCurrentIndex(w.mode.findData("both"))
        w.target_language.setCurrentIndex(w.target_language.findData("fr"))
        self.assertEqual(w.options().target_language, "fr")
        self.assertIn("法语", w.mode_note.text())
        w.apply_options({"target_language": "en"})
        self.assertEqual(w.target_language.currentData(), "en")
        w.apply_options({})
        self.assertEqual(w.target_language.currentData(), "zh-CN")


if __name__ == "__main__":
    unittest.main()
