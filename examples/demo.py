"""Run from the repository root with python -B -m examples.demo."""

import io
import json

from PIL import Image, ImageDraw

from imgdedup import compare, fingerprint


def postcard(size=(240, 160), ink="#124675"):
    card = Image.new("RGB", size, "#fff4cd")
    draw = ImageDraw.Draw(card)
    w, h = size
    draw.rectangle((w // 4, 0, 3 * w // 4 - 1, h - 1), fill=ink)
    draw.ellipse((3 * w // 8, h // 4, 5 * w // 8 - 1, 3 * h // 4 - 1), fill="#feb856")
    buffer = io.BytesIO()
    card.save(buffer, format="PNG")
    return buffer.getvalue()


def demo():
    original = postcard()
    files = {"card.png": original, "copy.png": original,
             "small.png": postcard((120, 80)), "red.png": postcard(ink="#d82333")}
    return compare(fingerprint(name, data) for name, data in files.items())


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
