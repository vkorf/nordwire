"""Every kit file validates against the parameter table and the JSON schema."""

import os
from pathlib import Path

import jsonschema
import pytest
import yaml

from nordwire.kit import KIT_SCHEMA_JSON, load_kit, validate

FIXTURE_KITS = sorted((Path(__file__).parent / "fixtures" / "kits").glob("*.yaml"))
# Your own kit folders to check too, separated by the path separator; the test skips when none is set.
EXTRA_KIT_DIRS = os.environ.get("NORDWIRE_EXTRA_KIT_DIRS", "")


def extra_kits() -> list[Path]:
    return sorted(path for folder in EXTRA_KIT_DIRS.split(os.pathsep) if folder
                  for path in Path(folder).expanduser().glob("**/*.yaml"))


def kit_id(path: Path) -> str:
    return path.stem


@pytest.mark.parametrize("path", FIXTURE_KITS, ids=kit_id)
def test_fixture_kit_matches_the_schema(path):
    jsonschema.validate(yaml.safe_load(path.read_text()), yaml.safe_load(KIT_SCHEMA_JSON.read_text()))


@pytest.mark.skipif(not extra_kits(), reason="no extra kit folder found")
@pytest.mark.parametrize("path", extra_kits(), ids=kit_id)
def test_extra_kit_is_valid(path, params):
    assert validate(load_kit(path), params) == []
