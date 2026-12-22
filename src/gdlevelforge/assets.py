"""Chargement des atlas Geometry Dash au format Cocos2d plist."""
from __future__ import annotations

import plistlib
import re
from pathlib import Path
from typing import Any
from collections.abc import Sequence

from PIL import Image
from PySide6.QtGui import QImage, QPixmap


_RECT = re.compile(r"\{\{\s*(\d+)\s*,\s*(\d+)\s*\},\s*\{\s*(\d+)\s*,\s*(\d+)\s*\}\}")
_PAIR = re.compile(r"\{\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\}")


class AtlasCatalog:
    """Extrait les sous-images décrites par les plist fournis avec le projet."""
    def __init__(self, folder: Path | None = None):
        self.folder = folder or Path(__file__).resolve().parents[2] / "assets" / "atlases"
        self.sprite_folder = self.folder.parent / "sprites"
        self.frames: dict[str, QPixmap] = {}
        self._tinted: dict[tuple[str, tuple[int, int, int]], QPixmap] = {}
        self._load()

    @staticmethod
    def _value(value: Any) -> str:
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return str(value)

    def _load(self) -> None:
        for plist_path in sorted(self.folder.glob("*.plist")):
            try:
                with plist_path.open("rb") as stream:
                    atlas = plistlib.load(stream)
                texture = atlas.get("metadata", {}).get("textureFileName", plist_path.with_suffix(".png").name)
                image_path = self.folder / texture
                if not image_path.is_file():
                    continue
                image = Image.open(image_path).convert("RGBA")
                for name, metadata in atlas.get("frames", {}).items():
                    match = _RECT.search(self._value(metadata.get("textureRect", "")))
                    if not match:
                        continue
                    x, y, width, height = map(int, match.groups())
                    frame = image.crop((x, y, x + width, y + height))
                    if metadata.get("textureRotated", False):
                        # N'appliquer la rotation que si elle rapproche le crop
                        # des dimensions visibles consignées dans le plist.
                        trimmed = self._point(metadata.get("spriteSize"))
                        if trimmed:
                            normal_error = abs(frame.width / frame.height - trimmed[0] / trimmed[1])
                            rotated_error = abs(frame.height / frame.width - trimmed[0] / trimmed[1])
                            if rotated_error < normal_error:
                                frame = frame.transpose(Image.Transpose.ROTATE_90)
                    # Les atlas rognent souvent les pixels transparents. Recréer
                    # le canvas source et réappliquer l'offset pour recentrer
                    # les boutons décoratifs et les icônes asymétriques.
                    source_size = self._point(metadata.get("spriteSourceSize"))
                    if source_size and source_size[0] >= frame.width and source_size[1] >= frame.height:
                        canvas = Image.new("RGBA", (round(source_size[0]), round(source_size[1])))
                        offset = self._point(metadata.get("spriteOffset")) or (0.0, 0.0)
                        left = round((source_size[0] - frame.width) / 2 + offset[0])
                        top = round((source_size[1] - frame.height) / 2 - offset[1])
                        canvas.alpha_composite(frame, (left, top))
                        frame = canvas
                    raw = frame.tobytes("raw", "RGBA")
                    qimage = QImage(raw, frame.width, frame.height, frame.width * 4,
                                    QImage.Format.Format_RGBA8888).copy()
                    self.frames.setdefault(name, QPixmap.fromImage(qimage))
            except (OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException):
                continue
        # Les images explicitement extraites ont priorité sur les crops maison.
        for sprite_path in sorted(self.sprite_folder.rglob("*.png")):
            pixmap = QPixmap(str(sprite_path))
            if not pixmap.isNull():
                self.frames[sprite_path.name] = pixmap

    @classmethod
    def _point(cls, value: Any) -> tuple[float, float] | None:
        match = _PAIR.search(cls._value(value))
        if not match:
            return None
        return float(match.group(1)), float(match.group(2))

    def object_sprite(self, object_id: int) -> QPixmap | None:
        """Utilise le catalogue d'objets gmdkit pour trouver le vrai nom de sprite."""
        try:
            from gmdkit import Object
            metadata = Object.get_frame(object_id)
            if metadata is not None:
                sprite = self.frames.get(metadata.frame)
                if sprite is not None:
                    return sprite
        except (ImportError, AttributeError, TypeError):
            pass
        # Repli pour les sprites de blocs dont l'ID et le nom de famille coïncident.
        return self.frames.get(f"block{object_id:03d}_01_001.png")

    def tinted_sprite(self, name: str, sprite: QPixmap,
                      color: Sequence[int] | None) -> QPixmap:
        """Teinte un sprite colorable en conservant ombres et transparence."""
        if color is None:
            return sprite
        rgb = tuple(max(0, min(255, int(value))) for value in color[:3])
        key = (name, rgb)
        if key in self._tinted:
            return self._tinted[key]
        image = sprite.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        for y in range(image.height()):
            for x in range(image.width()):
                pixel = image.pixelColor(x, y)
                if pixel.alpha() == 0:
                    continue
                image.setPixelColor(x, y, type(pixel)(
                    pixel.red() * rgb[0] // 255,
                    pixel.green() * rgb[1] // 255,
                    pixel.blue() * rgb[2] // 255,
                    pixel.alpha()))
        result = QPixmap.fromImage(image)
        self._tinted[key] = result
        return result

    def background_icons(self) -> list[tuple[str, QPixmap]]:
        return sorted(((name, pixmap) for name, pixmap in self.frames.items()
                       if name.startswith("bgIcon_") and name.endswith("_001.png")),
                      key=lambda pair: pair[0])
