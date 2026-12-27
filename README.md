# Image Dedup Toolkit

English · [简体中文](README.zh-CN.md)

Find byte-identical files and likely resized or re-encoded copies in a local photo folder. The scanner reads images and prints a report. It has no move, delete, upload or cache commands.

## Try it

From the repository root, use Python 3.10+ with a compatible Pillow release.

```sh
python -m pip install .
python -B -m examples.demo
```

Replace `./photos` with the folder you want to inspect.

```sh
python -B -m imgdedup ./photos
python -B -m imgdedup ./photos --json --max-distance 4
python -B -m imgdedup ./photos --exact-only
```

The demo creates four postcards entirely in memory. It reports one exact group (`card.png`, `copy.png`) and one visual pair (`card.png`, `small.png`). A red variant stays separate.

## Read the report

- `images` counts successfully decoded files. Paths are relative to the selected folder.
- `exact` groups files by the SHA-256 digest of their encoded bytes. Different metadata can change the digest. Hard links count as separate paths.
- `similar` compares the alphabetically first path from each digest group. Each pair passes three tests on its EXIF-oriented first frame, composited on white.

| Pair field | Measurement | Default maximum |
| --- | --- | ---: |
| `hash_distance` | Differing bits in a 64-bit horizontal difference hash | 8 |
| `mean_rgb_delta` | Mean absolute channel difference between 8×8 color samples, on a 0–255 scale | 12 |
| `aspect_delta_pct` | Larger width/height ratio divided by the smaller, minus one, as a percentage | 5% |

Use `--max-distance` (0–64) to adjust only the hash threshold. Even zero can match different files. Pairs stay separate because A resembling B and B resembling C does not imply A resembles C. Review candidates visually before acting.

`skipped` lists paths and reasons. Exit status **0** means a complete scan, **1** means some entries were skipped, and **2** signals invalid arguments or an invalid root. A report with skips is still printed. Finding duplicates alone returns 0.

## Scope and limits

- Scans subfolders, including hidden entries, for PNG, JPEG (.jpg, .jpeg), WebP, GIF, BMP and TIFF (.tif, .tiff). Other suffixes are ignored. Decoder availability depends on Pillow.
- The root path must be free of symbolic links. Links inside the tree are reported and skipped. Use a trusted, stable folder. Checks do not isolate the scanner from concurrent path changes.
- Per-file defaults are 32 MiB and 24 million pixels. Adjust with `--max-mib` and `--max-pixels`. Pillow can impose additional limits. Both modes decode images. Large files can consume several times their decoded size in memory.
- Visual comparison takes quadratic time in the number of unique digests. Dense results can also use quadratic memory. For large folders, start with `--exact-only` to bypass pair comparisons.
- Similar layouts, solid fills or small text differences can yield false matches. Crops, rotations and large color shifts may be missed. Later animation frames and color profile conversion are outside the visual comparison.

## Python API and tests

```python
from imgdedup import scan

report = scan("photos", max_distance=4)
for pair in report["similar"]:
    print(pair["a"], pair["b"], pair["mean_rgb_delta"])
```

For encoded image bytes, use `fingerprint(name, data)` and pass the resulting records with unique names to `compare(records)`. The caller controls the byte budget for in-memory inputs. See [the demo](examples/demo.py).

Run `python -B -m unittest discover -s tests -v` from the repository root.

[MIT License](LICENSE)
