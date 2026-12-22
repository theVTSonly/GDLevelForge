"""Nettoyage et génération de séquences de triggers."""
from .model import GDObject

def remove_duplicates(objects: list[GDObject], tolerance: float = .001) -> int:
    seen = set(); kept = []
    for obj in objects:
        key = (obj.object_id, round(obj.x/tolerance), round(obj.y/tolerance),
               round(obj.rotation, 3), round(obj.scale_x, 3), round(obj.scale_y, 3), tuple(obj.groups))
        if key not in seen: seen.add(key); kept.append(obj)
    removed = len(objects)-len(kept); objects[:] = kept
    return removed

def cascade(object_id: int, start: float, end: float, step: float,
            first_group: int, count: int) -> list[GDObject]:
    if step <= 0 or count < 1: raise ValueError("Le pas doit être positif et quantité ≥ 1.")
    if end < start: raise ValueError("La fin doit être supérieure ou égale au début.")
    available = int((end-start)//step)+1
    return [GDObject(object_id, start + step*i, 0, groups=[first_group+i])
            for i in range(min(count, available))]
