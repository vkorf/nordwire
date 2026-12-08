"""Where nordwire's data lives: the parameter table, the schemas, the kit library and the kit design guide.

In a clone (or an editable install) they are read from the repository. A wheel carries a copy under
`nordwire/_data/` (see `[tool.hatch.build.targets.wheel.force-include]` in pyproject.toml).
"""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parents[1]
BUNDLED_ROOT = PACKAGE_DIR / "_data"


def resource_root() -> Path:
    return REPO_ROOT if (REPO_ROOT / "data" / "nord_drum_3p").is_dir() else BUNDLED_ROOT


ROOT = resource_root()
