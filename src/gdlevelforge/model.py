"""Modèle de niveau et adaptateur gmdkit."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import base64
import colorsys
import gzip
import tempfile
import zlib

@dataclass
class GDObject:
    object_id: int
    x: float = 0
    y: float = 0
    rotation: float = 0
    scale: float = 1
    scale_x: float = 1
    scale_y: float = 1
    groups: list[int] = field(default_factory=list)
    z_layer: int = 0
    color_1: int | None = None
    color_2: int | None = None
    text: str | None = None
    color_rgb: tuple[int, int, int] | None = None
    raw: Any = None

class LevelDocument:
    """Utilise gmdkit pour lire/écrire et conserve les objets backend inconnus."""
    def __init__(self):
        self.backend: Any = None
        self.objects: list[GDObject] = []
        self.path: Path | None = None
        self.palette: dict[int, tuple[int, int, int]] = {}

    @classmethod
    def create_empty(cls) -> "LevelDocument":
        """Crée un niveau Geometry Dash vierge prêt à recevoir et sauver des objets."""
        try:
            from gmdkit import Level
            from gmdkit.models.interfaces import LevelSettings
            backend=Level.from_editor("Nouveau niveau")
            settings=backend.start.require_interface(LevelSettings)
            result=cls(); result.backend=backend
            result.palette={int(color.channel):(int(color.red),int(color.green),int(color.blue))
                            for color in settings.colors}
            return result
        except (ImportError,AttributeError,TypeError,ValueError) as exc:
            raise RuntimeError(f"Impossible de créer un niveau vierge avec gmdkit : {exc}") from exc

    @staticmethod
    def read(obj: Any, key: str, default: Any) -> Any:
        try:
            value = getattr(obj, key)
            return default if value is None else value
        except (AttributeError, KeyError, TypeError):
            return default

    @classmethod
    def open(cls, path: str | Path) -> "LevelDocument":
        source = Path(path)
        extension = source.suffix.lower()
        if extension not in {".gmd", ".gdlvl", ".gdlevel", ".gmdl"}:
            raise ValueError("Extension non reconnue; choisis .gmd, .gdlvl ou .gdlevel.")
        try:
            from gmdkit import Level
            if extension in {".gdlvl", ".gdlevel"}:
                # GDLVL 2.209: Base64 URL-safe(gzip(plist XML)). Tolérer aussi
                # les variantes gzip brut et zlib observées dans les exports.
                payload = source.read_bytes().strip().lstrip(b"\xef\xbb\xbf")
                if payload.startswith(b"<"):
                    xml = payload
                else:
                    try:
                        packed = base64.b64decode(payload + b"=" * (-len(payload) % 4), altchars=b"-_", validate=False)
                    except Exception as exc:
                        raise ValueError("le fichier n'est pas un plist XML ni du Base64 valide") from exc
                    try:
                        xml = gzip.decompress(packed)
                    except (OSError, EOFError):
                        try:
                            xml = zlib.decompress(packed, 15 | 32)
                        except zlib.error as exc:
                            raise ValueError("le contenu Base64 n'est ni un flux Gzip ni un flux Zlib valide") from exc
                if not xml.lstrip().startswith(b"<?xml") and b"<plist" not in xml[:512]:
                    raise ValueError("la décompression n'a pas produit un plist XML Geometry Dash")
                with tempfile.NamedTemporaryFile(suffix=".gmd") as temporary:
                    temporary.write(xml); temporary.flush()
                    backend = Level.from_gmd(temporary.name)
            else:
                backend = Level.from_gmd(str(source))
        except ImportError as exc:
            raise RuntimeError("gmdkit absent. Installe les dépendances avec pip install -r requirements.txt") from exc
        except Exception as exc:
            raise ValueError(f"Impossible de lire {source.name}: {exc}") from exc
        result = cls(); result.backend = backend; result.path = source
        try:
            from gmdkit.models import interfaces
            for raw in backend.objects:
                try:
                    i = raw.require_interface(interfaces.BaseObject)
                    groups = cls.read(i, "groups", [])
                    if isinstance(groups, int): groups = [groups] if groups else []
                    object_id = int(cls.read(i,"obj_id",1))
                    scale = float(cls.read(i,"scale",1))
                    text = None
                    if object_id == 914:
                        try:
                            text_interface = raw.require_interface(interfaces.Text)
                            text = str(cls.read(text_interface, "data", ""))
                        except (AttributeError, TypeError):
                            text = ""
                    color_1 = cls.read(i, "color_1", None)
                    color_2 = cls.read(i, "color_2", None)
                    color_rgb = None
                    if cls.read(i, "hsv_enabled_1", False):
                        hsv = cls.read(i, "hsv_1", None)
                        if hsv is not None:
                            values=colorsys.hsv_to_rgb((float(hsv.hue)%360)/360,
                                                       max(0,min(1,float(hsv.saturation))),
                                                       max(0,min(1,float(hsv.value))))
                            color_rgb=tuple(round(component*255) for component in values)
                    result.objects.append(GDObject(
                        object_id=object_id, x=float(cls.read(i,"x",0)), y=float(cls.read(i,"y",0)),
                        rotation=float(cls.read(i,"rotation",0)), scale=scale,
                        scale_x=float(cls.read(i,"scale_x",scale)), scale_y=float(cls.read(i,"scale_y",scale)),
                        groups=list(groups or []), z_layer=int(cls.read(i,"z_layer",0)),
                        color_1=int(color_1) if color_1 is not None else None,
                        color_2=int(color_2) if color_2 is not None else None,
                        text=text, color_rgb=color_rgb, raw=raw))
                except Exception:
                    continue
        except ImportError:
            pass
        try:
            from gmdkit.models.interfaces import LevelSettings
            settings = backend.start.require_interface(LevelSettings)
            result.palette = {int(color.channel): (int(color.red), int(color.green), int(color.blue))
                              for color in settings.colors}
        except (AttributeError, TypeError, ValueError):
            result.palette = {}
        return result

    def save(self, path: str | Path) -> None:
        if self.backend is None: raise RuntimeError("Aucun niveau chargé.")
        target = Path(path)
        if self.path and target.resolve() == self.path.resolve():
            raise ValueError("Choisis un autre nom pour préserver le fichier source.")
        from gmdkit import Object
        from gmdkit.models import interfaces
        from gmdkit.models.prop.groups import IDList
        for item in self.objects:
            if item.raw is None:
                try:
                    # gmdkit expose from_editor() (pas Object.default()) pour
                    # construire un objet avec ses propriétés d’édition valides.
                    item.raw = Object.from_editor(item.object_id,item.x,item.y)
                    interface = item.raw.require_interface(interfaces.BaseObject)
                    interface.x, interface.y = item.x, item.y
                    interface.rotation = item.rotation
                    interface.scale_x, interface.scale_y = item.scale_x, item.scale_y
                    interface.z_layer = item.z_layer
                    if item.color_1 is not None: interface.color_1 = item.color_1
                    if item.color_2 is not None: interface.color_2 = item.color_2
                    try: interface.groups = IDList(item.groups)
                    except (AttributeError, TypeError): pass
                except Exception as exc:
                    raise ValueError(f"Impossible de créer l'objet ID {item.object_id}: {exc}") from exc
                continue
            try:
                i = item.raw.require_interface(interfaces.BaseObject)
                i.x, i.y, i.rotation = item.x, item.y, item.rotation
                i.scale_x, i.scale_y = item.scale_x, item.scale_y
                i.z_layer = item.z_layer
                if item.color_1 is not None: i.color_1 = item.color_1
                if item.color_2 is not None: i.color_2 = item.color_2
                try: i.groups = IDList(item.groups)
                except (AttributeError, TypeError): pass
            except (AttributeError, TypeError): pass
        # Les objets Geometrize portent déjà leur représentation gmdkit dans
        # item.raw, mais n'ont pas encore été ajoutés à la liste sérialisée.
        present = {id(raw) for raw in self.backend.objects}
        for item in self.objects:
            if item.raw is not None and id(item.raw) not in present:
                self.backend.objects.append(item.raw)
                present.add(id(item.raw))
        try:
            if target.suffix.lower() in {".gdlvl", ".gdlevel"}:
                # On demande à gmdkit le plist XML, puis on enveloppe en GDLVL.
                with tempfile.NamedTemporaryFile(suffix=".gmd") as temporary:
                    self.backend.to_gmd(temporary.name)
                    xml = Path(temporary.name).read_bytes()
                target.write_bytes(base64.urlsafe_b64encode(gzip.compress(xml)))
            else:
                self.backend.to_gmd(str(target))
        except Exception as exc: raise OSError(f"Échec d'écriture: {exc}") from exc
