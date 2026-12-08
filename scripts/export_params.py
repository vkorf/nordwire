"""Write the generated files from data/nord_drum_3p/params.yaml: params.json and schema/kit.schema.json.

Run after editing params.yaml:  uv run python scripts/export_params.py
"""

import json
from pathlib import Path

from nordwire.kit import KIT_SCHEMA_JSON, kit_schema
from nordwire.params import PARAMS_JSON, load_params, params_document


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {path}")


def main() -> None:
    params = load_params()
    write_json(PARAMS_JSON, params_document(params))
    write_json(KIT_SCHEMA_JSON, kit_schema(params))


if __name__ == "__main__":
    main()
