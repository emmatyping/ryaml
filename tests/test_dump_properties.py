"""Property-based checks that ryaml writes strings exactly like PyYAML."""

import os

import pytest
import ryaml

yaml = pytest.importorskip("yaml")

from hypothesis import given, settings, strategies as st

CSafeDumper = getattr(yaml, "CSafeDumper", None)
pytestmark = pytest.mark.skipif(
    CSafeDumper is None, reason="PyYAML was built without LibYAML"
)

# Pieces that decide the style, where lines fold and what is escaped.
texts = st.lists(
    st.sampled_from(["a", "bc", "word", " ", "  ", "\n", "\t", "'", '"', "\\", "#", ":", "-",
                     "- ", ": ", " #", "?", "!", "%", "é", "中", "😀", "\x85", "\u2028",
                     "\ufeff", "\x07"]),
    max_size=25,
).map("".join)
values = st.one_of(
    texts,
    st.lists(texts, max_size=3),
    st.dictionaries(texts, texts, max_size=3),
)
options = st.fixed_dictionaries({}, optional={
    "default_style": st.sampled_from(["'", '"', "|", ">"]),
    "default_flow_style": st.sampled_from([None, True, False]),
    "allow_unicode": st.booleans(),
    "width": st.integers(1, 40),
    "indent": st.integers(1, 10),
    "line_break": st.sampled_from(["\n", "\r", "\r\n"]),
    "canonical": st.booleans(),
})


# RYAML_PROPERTY_EXAMPLES=20000 for a longer search than the default run.
@settings(
    max_examples=int(os.environ.get("RYAML_PROPERTY_EXAMPLES", "300")), deadline=None
)
@given(values, options)
def test_strings_like_csafedumper(value, options):
    actual = yaml.dump(value, Dumper=ryaml.RSafeDumper, **options)
    assert actual == yaml.dump(value, Dumper=CSafeDumper, **options)
