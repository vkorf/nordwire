"""The wheel carries its data: an install outside a clone finds the parameter table, schemas and kits."""

import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

CHECK = """
import json, sys
from nordwire import params, kit, pattern, resources
from nordwire.cli import KIT_INDEX_JSON
assert resources.ROOT == resources.BUNDLED_ROOT, resources.ROOT
assert params.load_params()
assert params.load_device_params('nord-drum-2')
json.loads(kit.KIT_SCHEMA_JSON.read_text())
json.loads(pattern.PATTERN_SCHEMA_JSON.read_text())
print(len(json.loads(KIT_INDEX_JSON.read_text())))
"""


@pytest.fixture(scope="module")
def unpacked_wheel(tmp_path_factory) -> Path:
    uv = shutil.which("uv")
    if not uv:
        pytest.skip("uv is not installed")
    out = tmp_path_factory.mktemp("wheel")
    subprocess.run([uv, "build", "--wheel", "-q", "-o", str(out)], cwd=ROOT, check=True, timeout=300)
    [wheel] = out.glob("*.whl")
    target = out / "site"
    zipfile.ZipFile(wheel).extractall(target)
    return target


def test_wheel_has_no_mp3_previews(unpacked_wheel):
    assert list(unpacked_wheel.rglob("*.mp3")) == []


def test_wheel_finds_its_data_outside_the_clone(unpacked_wheel):
    result = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(unpacked_wheel)!r})\n{CHECK}"],
                            capture_output=True, text=True, timeout=120, cwd=unpacked_wheel)
    assert result.returncode == 0, result.stderr
    assert int(result.stdout.strip()) == len(json.loads((ROOT / "kits" / "index.json").read_text()))
