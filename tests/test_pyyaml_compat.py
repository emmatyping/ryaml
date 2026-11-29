"""Test cases to prevent regressions in compatibility with pyyaml"""

import io
import math
import textwrap
import ryaml
import sys
from ryaml import RSafeLoader
import pytest

yaml = pytest.importorskip("yaml")

from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

CSafeLoader = getattr(yaml, "CSafeLoader", None)
CSafeDumper = getattr(yaml, "CSafeDumper", None)

def test_nonspecific_tag():
    assert ryaml.loads("x: ! 4444") == {"x": 4444}


def test_long_int():
    assert ryaml.loads(
        "x: 99999999999999999999999999999999999999999999999999999999"
    ) == {"x": 99999999999999999999999999999999999999999999999999999999}


def test_set_type():
    assert (
        ryaml.loads(
            textwrap.dedent(
                """
                # sets are represented as a
                # mapping where each key is
                # associated with the empty string
                --- !!set
                ? Mark McGwire
                ? Sammy Sosa
                ? Ken Griff
                """
            )
        )
        == set(["Mark McGwire", "Ken Griff", "Sammy Sosa"])
    )

# --- Comparison helpers ---

def approx_equal(a, b, rel_tol=1e-9):
    """Recursively compare structures, using math.isclose for floats."""
    if type(a) != type(b):
        return False
    if isinstance(a, float):
        # Handle NaN, inf
        if math.isnan(a) and math.isnan(b):
            return True
        return math.isclose(a, b, rel_tol=rel_tol)
    if isinstance(a, dict):
        if len(a) != len(b):
            return False
        # Compare sorted by repr since keys might be floats
        a_items = sorted(a.items(), key=repr)
        b_items = sorted(b.items(), key=repr)
        return all(approx_equal(ak, bk) and approx_equal(av, bv)
                    for (ak, av), (bk, bv) in zip(a_items, b_items))
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(approx_equal(x, y) for x, y in zip(a, b))
    return a == b

def _outcome(load, text):
    try:
        return load(text), None
    except Exception as e:
        return None, type(e)


# Every ryaml entry point that loads a whole stream, checked against CSafeLoader.
RYAML_LOAD_ALL = {
    "RSafeLoader": lambda text: list(yaml.load_all(text, Loader=RSafeLoader)),
    "loads_all": ryaml.loads_all,
    "loads_all(bytes)": lambda text: ryaml.loads_all(text.encode("utf-8")),
    "load_all": lambda text: ryaml.load_all(io.StringIO(text)),
}


def compare(text):
    pyyaml_val, pyyaml_exc = _outcome(
        lambda t: list(yaml.load_all(t, Loader=CSafeLoader)), text)

    for name, load in RYAML_LOAD_ALL.items():
        ryaml_val, ryaml_exc = _outcome(load, text)

        both_succeeded = (pyyaml_exc is None) and (ryaml_exc is None)
        both_failed    = (pyyaml_exc is not None) and (ryaml_exc is not None)

        assert both_succeeded or both_failed, (
            f"One raised, one didn't ({name}):\n"
            f"  pyyaml: {pyyaml_exc or pyyaml_val!r}\n"
            f"  ryaml:  {ryaml_exc  or ryaml_val!r}\n"
            f"  input:  {text!r}"
        )

        if both_succeeded:
            assert approx_equal(pyyaml_val, ryaml_val), (
                f"Result mismatch ({name}):\n"
                f"  pyyaml: {pyyaml_val!r}\n"
                f"  ryaml:  {ryaml_val!r}\n"
                f"  input:  {text!r}"
            )


@pytest.mark.skipif(
    sys.platform == "win32" or CSafeLoader is None,
    reason="needs LibYAML-backed PyYAML; libyaml inconsistent on Windows",
)
@given(st.text())
@settings(max_examples=5000, suppress_health_check=[HealthCheck.too_slow])
def test_any_text(text):
    compare(text)

@pytest.mark.skipif(
    sys.platform == "win32" or CSafeLoader is None,
    reason="needs LibYAML-backed PyYAML; libyaml inconsistent on Windows",
)
@given(st.binary())
@settings(max_examples=5000)
def test_any_bytes(data):
    text = data.decode("utf-8", errors="replace")
    compare(text)


# Build structured-but-varied YAML strings from fragments
yaml_scalars = st.one_of(
    st.integers(),
    st.floats(allow_nan=True, allow_infinity=True),
    st.text(max_size=20),
    st.none(),
    st.booleans(),
    st.just("~"),
    st.just("null"),
    st.just(".inf"),
    st.just("-.inf"),
    st.just(".nan"),
)

@pytest.mark.skipif(
    sys.platform == "win32" or CSafeLoader is None or CSafeDumper is None,
    reason="needs LibYAML-backed PyYAML; libyaml inconsistent on Windows",
)
@given(st.recursive(
    yaml_scalars,
    lambda children: st.one_of(
        st.lists(children, max_size=5),
        st.dictionaries(st.text(max_size=10), children, max_size=5),
    ),
    max_leaves=20,
))
@settings(max_examples=2000)
def test_structured_values(value):
    """Round-trip: serialize with CSafeDumper, then load with both."""
    try:
        text = yaml.dump(value, Dumper=CSafeDumper)
    except Exception:
        return  # pyyaml couldn't serialize it, skip
    compare(text)


# Streams built only from the parts around documents: whitespace, comments,
# markers and a BOM, with an occasional scalar. Empty and near-empty streams
# have zero or one documents and are easy to get wrong.
stream_parts = st.sampled_from([
    "", " ", "\t", "\n", "\r\n", "# c", "# c\n", "---", "--- ", "---\n",
    "...", "...\n", "--- ...", "%YAML 1.1\n", "\ufeff", "a", "a\n", "~",
])


@pytest.mark.skipif(
    sys.platform == "win32" or CSafeLoader is None,
    reason="needs LibYAML-backed PyYAML; libyaml inconsistent on Windows",
)
@given(st.lists(stream_parts, max_size=6).map("".join))
@settings(max_examples=1000)
def test_document_boundaries(text):
    compare(text)
    expected, expected_exc = _outcome(lambda t: yaml.load(t, Loader=CSafeLoader), text)
    actual, actual_exc = _outcome(ryaml.loads, text)
    assert (expected_exc is None) == (actual_exc is None), (text, expected_exc, actual_exc)
    assert approx_equal(expected, actual), (text, expected, actual)
