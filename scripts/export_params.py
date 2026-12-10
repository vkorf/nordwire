"""Write the generated files from each device's data/<device>/params.yaml: its params.json and kit schema.

Run after editing a params.yaml:  uv run python scripts/export_params.py
"""

import json
from pathlib import Path

from nordwire.kit import kit_schema, kit_schema_json
from nordwire.params import DEVICES, device_data_dir, load_device_params, params_document


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {path}")


def main() -> None:
    for device in DEVICES:
        params = load_device_params(device)
        write_json(device_data_dir(device) / "params.json", params_document(params, device))
        write_json(kit_schema_json(device), kit_schema(params, device))


if __name__ == "__main__":
    main()
