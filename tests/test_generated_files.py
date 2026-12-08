"""Generated files must match their source; run scripts/export_params.py after editing params.yaml."""

import json

from nordwire.kit import KIT_SCHEMA_JSON, kit_schema
from nordwire.params import PARAMS_JSON, params_document


def test_params_json_matches_params_yaml(params):
    assert json.loads(PARAMS_JSON.read_text()) == params_document(params)


def test_kit_schema_matches_params_yaml(params):
    assert json.loads(KIT_SCHEMA_JSON.read_text()) == kit_schema(params)
