import json
import xml.etree.ElementTree as ET
from pathlib import Path

GID_MASK = 0x1FFFFFFF
ROOT = Path(__file__).resolve().parent.parent
MAP_JSON = ROOT / "game" / "assets" / "race_earth1.json"


def search_file(ref: str, hint_dir: Path) -> Path | None:
    if not ref:
        return None
    direct = (hint_dir / ref).resolve()
    if direct.is_file():
        return direct
    filename = Path(ref).name
    for found in ROOT.rglob(filename):
        if found.is_file():
            return found
    for found in Path.home().rglob(filename):
        if found.is_file():
            return found
    return None


def main():
    if not MAP_JSON.is_file():
        raise SystemExit(f"Fichier introuvable : {MAP_JSON}")

    data = json.loads(MAP_JSON.read_text(encoding="utf-8"))
    print(f"Carte : {MAP_JSON} ({data.get('width')}x{data.get('height')})\n")

    print("--- 1. TILESETS & IMAGES TROUVÉS ---")
    for ts in data.get("tilesets", []):
        gid = ts.get("firstgid", 1)
        src = ts.get("source", "")
        if src:
            tsx = search_file(src, MAP_JSON.parent)
            if not tsx:
                print(f"[MANQUANT] GID {gid} -> {src}")
                continue
            xml_root = ET.parse(tsx).getroot()
            img_tag = xml_root.find("image")
            if img_tag is not None:
                img_src = img_tag.attrib.get("source", "")
                img = search_file(img_src, tsx.parent)
                print(f"[OK] GID {gid} -> TSX: {tsx} -> IMG: {img or 'INTROUVABLE (' + img_src + ')'}")
            for tile_tag in xml_root.findall("tile"):
                tid = int(tile_tag.attrib.get("id", 0))
                t_img = tile_tag.find("image")
                if t_img is not None:
                    img_src = t_img.attrib.get("source", "")
                    img = search_file(img_src, tsx.parent)
                    print(f"[OK] GID {gid + tid} -> TSX: {tsx} -> IMG: {img or 'INTROUVABLE (' + img_src + ')'}")
        elif "image" in ts:
            img = search_file(ts["image"], MAP_JSON.parent)
            print(f"[OK] GID {gid} (embarqué) -> IMG: {img or 'INTROUVABLE'}")

    print("\n--- 2. CALQUES & GIDS UTILISÉS ---")
    for layer in data.get("layers", []):
        if layer.get("type") != "tilelayer":
            continue
        cells = layer.get("data", [])
        gids = sorted({int(c) & GID_MASK for c in cells if (int(c) & GID_MASK) != 0})
        count = sum(1 for c in cells if (int(c) & GID_MASK) != 0)
        print(f"Calque '{layer.get('name')}' (visible={layer.get('visible')}) : {count} tuiles | GIDs = {gids}")


if __name__ == "__main__":
    main()
