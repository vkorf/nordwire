"""Write kits/index.json from the kit library: one entry per kits/<style>/<slug>.yaml.

Each entry has the kit's name, style, tempo, file and preview (the .mp3 next to the kit, or null).
Run after adding, renaming or editing a kit:  uv run python scripts/build_kit_index.py
"""

import json
from pathlib import Path

from nordwire.kit import load_kit

KITS_DIR = Path(__file__).resolve().parents[1] / "kits"
INDEX_JSON = KITS_DIR / "index.json"


def preview_for(kit_path: Path) -> Path | None:
    preview = kit_path.with_suffix(".mp3")
    return preview if preview.exists() else None


def index_entry(kit_path: Path, kits_dir: Path) -> dict:
    kit = load_kit(kit_path)
    preview = preview_for(kit_path)
    return {
        "name": kit.name,
        "style": kit.style,
        "tempo": kit.tempo_bpm,
        "file": kit_path.relative_to(kits_dir).as_posix(),
        "preview": preview.relative_to(kits_dir).as_posix() if preview else None,
    }


def kit_index(kits_dir: Path = KITS_DIR) -> list[dict]:
    return [index_entry(path, kits_dir) for path in sorted(kits_dir.glob("*/*.yaml"))]


def main() -> None:
    INDEX_JSON.write_text(json.dumps(kit_index(), indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {INDEX_JSON}")


if __name__ == "__main__":
    main()
