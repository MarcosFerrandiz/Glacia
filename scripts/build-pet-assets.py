#!/usr/bin/env python3
"""Regenera las tiras de sprites de gato y pingüino.

Uso (requiere Pillow):

    python3 scripts/build-pet-assets.py [directorio-de-trabajo]

Descarga los originales CC0 de OpenGameArt, recorta y empaqueta las tiras en
extension/assets/pets/. Solo hace falta para actualizar los assets; el
resultado ya está versionado.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

from PIL import Image

CAT_GIF = "https://opengameart.org/sites/default/files/cat-preview.gif"
PENGUIN_GIF = "https://opengameart.org/sites/default/files/lr_penguin_walk.gif"


def download(url: str, target: pathlib.Path) -> None:
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"descargando {url}")
    urllib.request.urlretrieve(url, target)


def gif_frames(path: pathlib.Path) -> list[Image.Image]:
    image = Image.open(path)
    frames = []
    for index in range(image.n_frames):
        image.seek(index)
        frames.append(image.convert("RGBA"))
    return frames


def key_background(image: Image.Image, color: tuple[int, int, int], tol: int = 8) -> Image.Image:
    image = image.convert("RGBA")
    pixels = image.load()
    width, height = image.size
    for y in range(height):
        for x in range(width):
            r, g, b, a = pixels[x, y]
            if a and abs(r - color[0]) <= tol and abs(g - color[1]) <= tol and abs(b - color[2]) <= tol:
                pixels[x, y] = (0, 0, 0, 0)
    return image


def strip(frames: list[Image.Image]) -> Image.Image:
    width, height = frames[0].size
    sheet = Image.new("RGBA", (width * len(frames), height), (0, 0, 0, 0))
    for index, frame in enumerate(frames):
        sheet.alpha_composite(frame, (index * width, 0))
    return sheet


def main() -> None:
    work = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/glacia-pets")
    root = pathlib.Path(__file__).resolve().parent.parent
    out = root / "extension" / "assets" / "pets"

    download(CAT_GIF, work / "cat.gif")
    download(PENGUIN_GIF, work / "penguin.gif")

    cat = [
        key_background(frame, (164, 117, 160))
        for frame in gif_frames(work / "cat.gif")
    ]
    cat_dir = out / "cat"
    cat_dir.mkdir(parents=True, exist_ok=True)
    strip(cat).save(cat_dir / "sheet.png")
    (cat_dir / "manifest.json").write_text(json.dumps({
        "kind": "cat",
        "frameWidth": cat[0].width,
        "frameHeight": cat[0].height,
        "frames": len(cat),
        "fps": 5.0,
        "facing": "left",
        "displayHeight": 60,
        "speedScale": 1.33,
        "footprint": {"radius": 5.0, "depth": 0.35, "offset": 5.0},
        "idleFrame": 0,
        "jumpFrame": 2,
        "source": "https://opengameart.org/content/cat-sprites",
        "author": "Shepardskin",
        "license": "CC0 1.0",
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    penguin = [frame.crop((33, 51, 63, 96)) for frame in gif_frames(work / "penguin.gif")]
    peng_dir = out / "penguin"
    peng_dir.mkdir(parents=True, exist_ok=True)
    strip(penguin).save(peng_dir / "sheet.png")
    (peng_dir / "manifest.json").write_text(json.dumps({
        "kind": "penguin",
        "frameWidth": penguin[0].width,
        "frameHeight": penguin[0].height,
        "frames": len(penguin),
        "fps": 10.0,
        "facing": "right",
        "displayHeight": 45,
        "speedScale": 0.87,
        "footprint": {"radius": 4.0, "depth": 0.3, "offset": 4.0},
        "idleFrame": 0,
        "jumpFrame": 2,
        "source": "https://opengameart.org/content/penguin-for-loderunner",
        "author": "biodegradableguy",
        "license": "CC0 1.0",
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("assets regenerados en", out)


if __name__ == "__main__":
    main()
