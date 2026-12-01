#!/usr/bin/env python3
"""Regenera las tiras de sprites de gato y pingüino.

Uso (requiere Pillow):

    python3 scripts/build-pet-assets.py [directorio-de-trabajo]

Descarga los originales CC0 de OpenGameArt, recorta y empaqueta las tiras en
extension/assets/pets/. Solo hace falta para actualizar los assets; el
resultado ya está versionado.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile

from PIL import Image

#: límite de Pillow frente a imágenes descomunales (bombas de descompresión)
Image.MAX_IMAGE_PIXELS = 20_000_000

CAT_ZIP = "https://opengameart.org/sites/default/files/cat%20sprite.zip"
PENGUIN_GIF = "https://opengameart.org/sites/default/files/lr_penguin_walk.gif"
CAT_WALK = "cat sprite/catwalkx4.gif"

#: SHA-256 de los originales CC0; si cambian, actualiza el hash conscientemente
SHA256 = {
    CAT_ZIP: "370fcc5c7c6f6a4388fdde08892b30b126de83518a1a4f94f9282b00b1e28376",
    PENGUIN_GIF: "151716603fe81bd4542fa7276dae9a1c83873904433ecb622afe41ee30896d03",
}
CAT_WALK_SHA256 = "cdf3ab76776a1fdf02926d2c3fcdb3fa60f2147b0f77468f554e9d34d15cb510"


def file_sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, target: pathlib.Path) -> None:
    expected = SHA256.get(url)
    if expected is None:
        raise ValueError(f"URL no permitida: {url}")
    if target.exists() and file_sha256(target) == expected:
        return

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"solo se permite HTTPS: {url}")

    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"descargando {url}")
    with urllib.request.urlopen(url, timeout=30) as response:  # nosec B310
        data = response.read()
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(
            f"hash inesperado para {url}: {actual} (esperado {expected})"
        )
    target.write_bytes(data)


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
    work = pathlib.Path(
        sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="glacia-pets-")
    )
    work.mkdir(parents=True, exist_ok=True)
    root = pathlib.Path(__file__).resolve().parent.parent
    out = root / "extension" / "assets" / "pets"

    download(CAT_ZIP, work / "cat.zip")
    download(PENGUIN_GIF, work / "penguin.gif")

    with zipfile.ZipFile(work / "cat.zip") as archive:
        cat_gif = work / "catwalkx4.gif"
        cat_gif.write_bytes(archive.read(CAT_WALK))
    if file_sha256(cat_gif) != CAT_WALK_SHA256:
        raise ValueError("hash inesperado del GIF de caminar del gato")

    cat = [
        key_background(frame, (164, 117, 160))
        for frame in gif_frames(cat_gif)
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
