"""
Chargeur et cache centralisé des assets (PNG, véhicules, cartes Tiled JSON/TSX)
pour Earth and Space Race.
"""

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
import _r2d2

GID_MASK = 0x1FFFFFFF
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "game" / "assets"
CARS_DIR = ROOT_DIR / "game" / "cars"


@dataclass(slots=True)
class TrackData:
    name: str
    width: int
    height: int
    layers: list[list[int]]
    gid_textures: dict[int, _r2d2.Texture]
    road_gids: set[int]
    wall_gids: set[int]
    finish_gids: set[int]


class AssetManager:
    def __init__(self):
        self._tex_cache: dict[Path, _r2d2.Texture] = {}
        self._file_index: dict[str, Path] = {}
        for folder in (ASSETS_DIR, CARS_DIR, ROOT_DIR):
            if folder.is_dir():
                for p in folder.rglob("*"):
                    if p.is_file() and p.name not in self._file_index:
                        self._file_index[p.name] = p

    def find_file(self, ref: str, hint_dir: Path | None = None) -> Path | None:
        if not ref:
            return None
        if hint_dir:
            direct = (hint_dir / ref).resolve()
            if direct.is_file():
                return direct
        return self._file_index.get(Path(ref).name)

    def load_png(self, path: Path) -> _r2d2.Texture:
        resolved = path.resolve()
        if resolved in self._tex_cache:
            return self._tex_cache[resolved]
        tex = _r2d2.Texture()
        if not tex.load(str(resolved), True):
            raise RuntimeError(f"Échec de chargement PNG : {resolved}")
        self._tex_cache[resolved] = tex
        return tex

    def solid_tex(self, r: int, g: int, b: int, a: int = 255) -> _r2d2.Texture:
        tex = _r2d2.Texture()
        tex.load_from_memory([r, g, b, a], 1, 1, True)
        return tex

    def load_car_textures(self) -> list[_r2d2.Texture]:
        car_files = sorted(CARS_DIR.glob("*.png")) if CARS_DIR.is_dir() else []
        if not car_files:
            fallback = self.find_file("car.png", ASSETS_DIR) or self.find_file("player.png", ASSETS_DIR)
            if fallback:
                car_files = [fallback]
        return [self.load_png(p) for p in car_files] if car_files else [self.solid_tex(55, 205, 255, 255)]

    def load_track(self, track_filename: str) -> TrackData:
        map_path = ASSETS_DIR / track_filename
        if not map_path.is_file():
            raise FileNotFoundError(f"Circuit introuvable : {map_path}")

        raw = json.loads(map_path.read_text(encoding="utf-8"))
        w, h = int(raw["width"]), int(raw["height"])

        gid_textures: dict[int, _r2d2.Texture] = {}
        wall_gids: set[int] = set()
        road_gids: set[int] = set()
        finish_gids: set[int] = set()

        for ts in raw.get("tilesets", []):
            firstgid = int(ts.get("firstgid", 1))
            src = ts.get("source", "")
            if not src:
                continue
            tsx_path = self.find_file(src, map_path.parent)
            if not tsx_path:
                continue

            xml_root = ET.parse(tsx_path).getroot()
            ts_name = (xml_root.attrib.get("name", "") + " " + tsx_path.stem).lower()

            img_node = xml_root.find("image")
            if img_node is not None:
                img_path = self.find_file(img_node.attrib.get("source", ""), tsx_path.parent)
                if img_path:
                    gid_textures[firstgid] = self.load_png(img_path)
                    label = ts_name + " " + img_path.stem.lower()
                    if "mur" in label or "wall" in label:
                        wall_gids.add(firstgid)
                    elif "arrivee" in label or "finish" in label or "portail" in label or "ligne" in label:
                        finish_gids.add(firstgid)
                    elif "route" in label or "road" in label or "piste" in label:
                        road_gids.add(firstgid)

        layers = [
            [int(c) & GID_MASK for c in layer.get("data", [])]
            for layer in raw.get("layers", [])
            if layer.get("type") == "tilelayer" and layer.get("visible", True)
        ]

        return TrackData(
            name=map_path.name,
            width=w,
            height=h,
            layers=layers,
            gid_textures=gid_textures,
            road_gids=road_gids,
            wall_gids=wall_gids,
            finish_gids=finish_gids,
        )

    def cleanup(self):
        self._tex_cache.clear()
