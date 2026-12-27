"""Find exact duplicates and visually similar pairs in a local image collection."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageOps

FORMATS = ("PNG", "JPEG", "WEBP", "GIF", "BMP", "TIFF")
SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
MAX_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 24_000_000


@dataclass(frozen=True)
class Fingerprint:
    name: str
    sha256: str
    aspect: float
    dhash: int
    colors: bytes


def fingerprint(name: str, data: bytes, *, max_pixels: int = MAX_PIXELS) -> Fingerprint:
    """Describe an encoded image in memory. Only the first frame is compared."""
    with Image.open(io.BytesIO(data), formats=FORMATS) as source:
        if source.width * source.height > max_pixels:
            raise ValueError("pixel limit exceeded")
        oriented = ImageOps.exif_transpose(source)
        # Use a common matte so invisible RGB values do not affect the result.
        rgba = oriented.convert("RGBA")
        rgb = Image.new("RGB", rgba.size, "white")
        rgb.paste(rgba, mask=rgba.getchannel("A"))

    small = rgb.resize((9, 8), Image.Resampling.LANCZOS).convert("L").tobytes()
    dhash = 0
    for row in range(0, 72, 9):
        for i in range(row, row + 8):
            dhash = (dhash << 1) | (small[i] > small[i + 1])
    colors = rgb.resize((8, 8), Image.Resampling.BOX).tobytes()
    return Fingerprint(name, hashlib.sha256(data).hexdigest(), rgb.width / rgb.height,
                       dhash, colors)


def compare(images: Iterable[Fingerprint], *, max_distance: int = 8,
            exact_only: bool = False) -> dict:
    """Group by digest and return visual pairs between group representatives."""
    if not 0 <= max_distance <= 64:
        raise ValueError("max_distance must be between 0 and 64")
    groups: dict[str, list[Fingerprint]] = {}
    names = set()
    for image in sorted(images, key=lambda item: item.name):
        if image.name in names:
            raise ValueError("image names must be unique")
        names.add(image.name)
        groups.setdefault(image.sha256, []).append(image)
    exact = [[item.name for item in group] for group in groups.values() if len(group) > 1]
    pairs = []
    if not exact_only:
        representatives = [group[0] for group in groups.values()]
        for index, left in enumerate(representatives):
            for j in range(index + 1, len(representatives)):
                right = representatives[j]
                distance = (left.dhash ^ right.dhash).bit_count()
                if distance > max_distance:
                    continue
                ratio = max(left.aspect, right.aspect) / min(left.aspect, right.aspect)
                if ratio > 1.05:
                    continue
                delta = sum(abs(a - b) for a, b in zip(left.colors, right.colors))
                mean = delta / len(left.colors)
                if mean <= 12:
                    pairs.append({"a": left.name, "b": right.name,
                                  "hash_distance": distance,
                                  "mean_rgb_delta": round(mean, 2),
                                  "aspect_delta_pct": round((ratio - 1) * 100, 2)})
    return {"images": len(names), "exact": exact, "similar": pairs}


def _check_root(root: Path) -> None:
    for path in [*reversed(root.parents), root]:
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("scan path contains a symbolic link")
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("scan path must be a directory")


def _read(path: Path, max_bytes: int) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("not a regular file")
        if info.st_size > max_bytes:
            raise ValueError("byte limit exceeded")
        data = stream.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("byte limit exceeded")
        return data


def scan(directory: str | Path, *, max_bytes: int = MAX_BYTES, max_pixels: int = MAX_PIXELS,
         max_distance: int = 8, exact_only: bool = False) -> dict:
    """Scan recursively. Report skipped entries using paths relative to directory."""
    if max_bytes < 1 or max_pixels < 1 or not 0 <= max_distance <= 64:
        raise ValueError("invalid scan limits")
    root = Path(directory).absolute()
    _check_root(root)
    images = []
    skipped = []
    pending = [root]
    while pending:
        folder = pending.pop()
        try:
            entries = sorted(folder.iterdir())
        except OSError as exc:
            skipped.append({"path": folder.relative_to(root).as_posix(),
                            "reason": exc.strerror or type(exc).__name__})
            continue
        for path in entries:
            name = path.relative_to(root).as_posix()
            try:
                mode = path.lstat().st_mode
                if stat.S_ISLNK(mode):
                    raise ValueError("symbolic link")
                if stat.S_ISDIR(mode):
                    pending.append(path)
                elif path.suffix.lower() in SUFFIXES:
                    if not stat.S_ISREG(mode):
                        raise ValueError("not a regular file")
                    images.append(fingerprint(name, _read(path, max_bytes),
                                              max_pixels=max_pixels))
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
                if isinstance(exc, Image.UnidentifiedImageError):
                    reason = "unrecognized image"
                elif isinstance(exc, OSError):
                    reason = exc.strerror or type(exc).__name__
                else:
                    reason = str(exc) or type(exc).__name__
                skipped.append({"path": name, "reason": reason})
    report = compare(images, max_distance=max_distance, exact_only=exact_only)
    report["skipped"] = sorted(skipped, key=lambda item: item["path"])
    return report


def _display(report: dict) -> None:
    print(f"{report['images']} images, {len(report['exact'])} exact groups, "
          f"{len(report['similar'])} similar pairs, {len(report['skipped'])} skipped")
    for group in report["exact"]:
        print("Exact:", " = ".join(map(repr, group)))
    for pair in report["similar"]:
        print(f"Similar: {pair['a']!r} ~ {pair['b']!r} "
              f"(hash {pair['hash_distance']}, RGB {pair['mean_rgb_delta']}, "
              f"aspect {pair['aspect_delta_pct']}%)")
    for skip in report["skipped"]:
        print(f"Skipped: {skip['path']!r} ({skip['reason']})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", help="directory to scan recursively")
    parser.add_argument("--json", action="store_true", help="write a JSON report to stdout")
    parser.add_argument("--exact-only", action="store_true", help="skip visual comparisons")
    parser.add_argument("--max-distance", type=int, default=8,
                        help="maximum differing hash bits, 0–64 (default: 8)")
    parser.add_argument("--max-mib", type=int, default=32,
                        help="file size limit in MiB (default: 32)")
    parser.add_argument("--max-pixels", type=int, default=MAX_PIXELS,
                        help="decoded pixel limit per image (default: 24000000)")
    args = parser.parse_args(argv)
    try:
        report = scan(args.directory, max_bytes=args.max_mib * 1024 * 1024,
                      max_pixels=args.max_pixels, max_distance=args.max_distance,
                      exact_only=args.exact_only)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _display(report)
    return 1 if report["skipped"] else 0


if __name__ == "__main__":
    sys.exit(main())
