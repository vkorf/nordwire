"""Generated files must match their source; run scripts/export_params.py after editing a params.yaml."""

import json

import pytest

from nordwire.kit import kit_schema, kit_schema_json
from nordwire.params import DEVICES, device_data_dir, load_device_params, params_document


@pytest.mark.parametrize("device", DEVICES)
def test_params_json_matches_params_yaml(device):
    params_json = device_data_dir(device) / "params.json"
    assert json.loads(params_json.read_text()) == params_document(load_device_params(device), device)


@pytest.mark.parametrize("device", DEVICES)
def test_kit_schema_matches_params_yaml(device):
    assert json.loads(kit_schema_json(device).read_text()) == kit_schema(load_device_params(device), device)
