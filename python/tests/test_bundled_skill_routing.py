"""Tests pinning the skill-routing rule of the text `init` ships.

`init` copies the skills under `data/skills/` and, with `--agents-md`, the
routing table in `data/templates/AGENTS.md`. Every SDK skill those files name
must be one `init` can copy: a name that is not bundled sends the agent to a
skill that is not installed (#382). References to the skill #151 removed
outlived it by seven weeks because nothing checked the shipped text.

Reads the repository's packaged `data/` directory, the convention of
`test_cli_init.py`: it is what the wheel ships and what the CI mirror guard
compares `.agents/skills` against.
"""

import re
from pathlib import Path

import pytest

DATA_DIR = Path(__file__).resolve().parents[1] / "canvastekk_workflow_sdk" / "data"
SKILLS_DIR = DATA_DIR / "skills"
TEMPLATES_DIR = DATA_DIR / "templates"
# The pip install name shares the skills' prefix. It names a package, not a skill.
PACKAGE_NAME = "canvastekk-workflow-sdk"
SKILL_NAME_PATTERN = re.compile(r"canvastekk-[a-z0-9-]+")


def _bundled_skill_names() -> set[str]:
    """Skill names `init` can copy: every `data/skills` directory that holds a SKILL.md.

    The set form of the helper of the same name in `test_cli_init.py`.
    """
    return {path.name for path in SKILLS_DIR.iterdir() if (path / "SKILL.md").is_file()}


def _shipped_text_files() -> list[Path]:
    """Every file the package ships for agents: the bundled skills and the templates."""
    found = (path for directory in (SKILLS_DIR, TEMPLATES_DIR) for path in directory.rglob("*"))
    return sorted(path for path in found if path.is_file())


def _unbundled_skill_names(text: str) -> set[str]:
    """Skill-shaped names in `text` that `init` cannot copy."""
    named = set(SKILL_NAME_PATTERN.findall(text))
    return named - _bundled_skill_names() - {PACKAGE_NAME}


def test_shipped_text_is_found():
    """The parametrized test below skips silently on an empty file list; this one fails."""
    bundled = _bundled_skill_names()
    assert bundled, "no bundled skill found under data/skills"
    shipped = set(_shipped_text_files())
    assert {SKILLS_DIR / name / "SKILL.md" for name in bundled} <= shipped
    assert any(path.parent == TEMPLATES_DIR for path in shipped)


@pytest.mark.parametrize(
    "shipped_file",
    _shipped_text_files(),
    ids=lambda path: path.relative_to(DATA_DIR).as_posix(),
)
def test_shipped_text_names_only_bundled_skills(shipped_file: Path):
    """No bundled skill or template names an SDK skill that `init` does not copy (#382)."""
    unbundled = _unbundled_skill_names(shipped_file.read_text(encoding="utf-8"))
    assert not unbundled, (
        f"names a skill init cannot copy: {', '.join(sorted(unbundled))}. "
        f"Bundled: {', '.join(sorted(_bundled_skill_names()))}"
    )
