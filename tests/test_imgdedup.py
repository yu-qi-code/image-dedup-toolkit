"""Tests use in-memory images and a simulated tree. No fixtures are written."""

import contextlib
import io
import json
import stat
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

import imgdedup as tool
from examples.demo import demo, postcard


def solid(name, color, size=(16, 16)):
    buffer = io.BytesIO()
    Image.new("RGBA", size, color).save(buffer, format="PNG")
    return tool.fingerprint(name, buffer.getvalue())


class MatchingTests(unittest.TestCase):
    def test_demo(self):
        report = demo()
        self.assertEqual(report["images"], 4)
        self.assertEqual(report["exact"], [["card.png", "copy.png"]])
        self.assertEqual([(p["a"], p["b"]) for p in report["similar"]],
                         [("card.png", "small.png")])

    def test_same_hash_different_colors(self):
        red, blue = solid("red", "red"), solid("blue", "blue")
        self.assertEqual(red.dhash, blue.dhash)
        self.assertEqual(tool.compare([red, blue])["similar"], [])

    def test_same_color_different_aspect(self):
        a = solid("square", "red")
        b = solid("portrait", "red", (16, 32))
        self.assertEqual(tool.compare([a, b], max_distance=64)["similar"], [])

    def test_transparent_pixels_use_white_matte(self):
        a = solid("clear", (255, 0, 0, 0))
        b = solid("white", "white")
        self.assertEqual(tool.compare([a, b])["similar"][0]["mean_rgb_delta"], 0)

    def test_distance_cutoff_and_order(self):
        a = solid("a", "black")
        b = replace(solid("b", "#010101"), dhash=a.dhash ^ 0b111)
        c = replace(a, name="c")
        result = tool.compare([b, c, a], max_distance=3)
        self.assertEqual(result, tool.compare([a, b, c], max_distance=3))
        self.assertEqual(result["similar"][0]["hash_distance"], 3)
        self.assertEqual(tool.compare([b, a], max_distance=2)["similar"], [])
        self.assertEqual(tool.compare([b, a], exact_only=True)["similar"], [])

    def test_nontransitive_neighbors_stay_separate(self):
        result = tool.compare([solid("a", "#000000"), solid("b", "#0a0a0a"),
                               solid("c", "#141414")])
        self.assertEqual([(p["a"], p["b"]) for p in result["similar"]],
                         [("a", "b"), ("b", "c")])

    def test_validate_input(self):
        image = solid("same", "orange")
        with self.assertRaises(ValueError):
            tool.compare([image, image])
        for limit in (-1, 65):
            with self.assertRaises(ValueError):
                tool.compare([], max_distance=limit)
        with self.assertRaisesRegex(ValueError, "pixel limit"):
            tool.fingerprint("large", postcard(), max_pixels=100)


class ScanTests(unittest.TestCase):
    root = Path(__file__).resolve().parent

    def test_regular_file_limit(self):
        with self.assertRaisesRegex(ValueError, "byte limit"):
            tool._read(Path(__file__), 1)

    def test_reject_root_link(self):
        with patch.object(Path, "lstat", return_value=SimpleNamespace(st_mode=stat.S_IFLNK)):
            with self.assertRaisesRegex(ValueError, "symbolic link"):
                tool.scan(self.root)

    def test_reject_invalid_root_and_limits(self):
        with self.assertRaisesRegex(ValueError, "directory"):
            tool.scan(__file__)
        with self.assertRaises(ValueError):
            tool.scan(self.root, max_bytes=0)

    def test_nested_scan_json_status_and_skips(self):
        image = postcard()
        files = {"first.PNG": image, "nested/copy.png": image, "broken.jpg": b"broken"}
        tree = {self.root: ["first.PNG", "nested", "broken.jpg", "link", "note.txt", "pipe.gif"],
                self.root / "nested": ["copy.png"]}

        def mode(path):
            if path.name == "link":
                return SimpleNamespace(st_mode=stat.S_IFLNK)
            if path.name == "pipe.gif":
                return SimpleNamespace(st_mode=stat.S_IFIFO)
            return SimpleNamespace(st_mode=stat.S_IFDIR if path in tree or path in
                                   self.root.parents else stat.S_IFREG)

        def children(folder):
            return [folder / name for name in tree[folder]]

        def read(path, _max_bytes):
            return files[path.relative_to(self.root).as_posix()]

        output = io.StringIO()
        with patch.object(Path, "lstat", mode), patch.object(Path, "iterdir", children), \
                patch.object(tool, "_read", read), contextlib.redirect_stdout(output):
            self.assertEqual(tool.main([str(self.root), "--json"]), 1)
        report = json.loads(output.getvalue())
        self.assertEqual(report["exact"], [["first.PNG", "nested/copy.png"]])
        self.assertEqual([s["path"] for s in report["skipped"]],
                         ["broken.jpg", "link", "pipe.gif"])
        self.assertEqual(report["images"], 2)

    def test_empty_and_invalid_cli(self):
        output = io.StringIO()
        with patch.object(Path, "iterdir", return_value=[]), contextlib.redirect_stdout(output):
            self.assertEqual(tool.main([str(self.root)]), 0)
        self.assertIn("0 images", output.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as status:
            tool.main([str(self.root), "--max-distance", "65"])
        self.assertEqual(status.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
