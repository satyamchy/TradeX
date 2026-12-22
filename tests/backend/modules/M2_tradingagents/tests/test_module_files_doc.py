"""MODULE_FILES.md must describe every file of the module (so the knowledge file stays current)."""

from pathlib import Path

MODULE = Path(__file__).resolve().parents[1]
DOC = (MODULE / "MODULE_FILES.md").read_text(encoding="utf-8")


def test_every_code_file_is_documented():
    missing = [p.name for p in sorted(MODULE.glob("*.py")) if f"`{p.name}`" not in DOC]
    assert not missing, f"add these to MODULE_FILES.md: {missing}"


def test_every_test_file_is_documented():
    missing = [p.name for p in sorted((MODULE / "tests").glob("*.py"))
               if p.name != "__init__.py" and f"`{p.name}`" not in DOC]
    assert not missing, f"add these tests to MODULE_FILES.md: {missing}"


def test_documented_files_exist():
    import re

    names = set(re.findall(r"^\| `([A-Za-z_]+\.(?:py|md|txt))`", DOC, flags=re.M))
    absent = [n for n in names if not any((MODULE / d / n).exists() for d in ("", "tests"))]
    assert not absent, f"MODULE_FILES.md mentions files that do not exist: {absent}"
