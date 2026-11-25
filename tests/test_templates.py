"""Every mustache template shipped with python_magnetsetup must parse.

An unclosed section (e.g. ``{{#T_magnet}}`` without ``{{/T_magnet}}``) makes
chevron fail at setup time, for every simulation using that template.
"""

from pathlib import Path

import chevron.tokenizer
import pytest

TEMPLATES = Path(__file__).resolve().parents[1] / "python_magnetsetup" / "templates"
TEMPLATE_FILES = sorted(TEMPLATES.rglob("*.mustache"))


def test_templates_are_found():
    assert len(TEMPLATE_FILES) > 300


@pytest.mark.parametrize(
    "template", TEMPLATE_FILES, ids=[str(p.relative_to(TEMPLATES)) for p in TEMPLATE_FILES]
)
def test_template_tokenizes(template):
    list(chevron.tokenizer.tokenize(template.read_text()))
