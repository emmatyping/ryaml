"""Check that ryaml's exceptions behave like the PyYAML ones they subclass."""

import pytest
import ryaml

yaml = pytest.importorskip("yaml")

from hypothesis import given, strategies as st

MARKED_ERRORS = [
    (ryaml.ScannerError, yaml.scanner.ScannerError),
    (ryaml.ParserError, yaml.parser.ParserError),
    (ryaml.ComposerError, yaml.composer.ComposerError),
    (ryaml.ConstructorError, yaml.constructor.ConstructorError),
]
marked_errors = st.sampled_from(MARKED_ERRORS)
text = st.one_of(st.none(), st.text(max_size=10))
positions = st.integers(0, 99)
marks = st.one_of(
    st.none(),
    st.builds(yaml.Mark, st.just("<file>"), positions, positions, positions,
              st.none(), st.none()),
)


@given(marked_errors, text, text)
def test_message_like_pyyaml(errors, context, problem):
    actual, expected = (error(context, None, problem) for error in errors)
    assert str(actual) == str(expected)


@given(marked_errors, text, marks, text, marks, text)
def test_attributes_like_pyyaml(errors, context, context_mark, problem, problem_mark, note):
    args = (context, context_mark, problem, problem_mark, note)
    actual, expected = (error(*args) for error in errors)
    expected_attributes = dict(vars(expected))
    if context is not None and context_mark is None and problem is None:
        # A lone string is the problem: that is how Rust raises these errors.
        expected_attributes.update(context=None, problem=context)
    assert vars(actual) == expected_attributes


@pytest.mark.parametrize(("source", "error"), [
    pytest.param("'", ryaml.ScannerError, id="scanner"),
    pytest.param("]", ryaml.ParserError, id="parser"),
    pytest.param("*a", ryaml.ComposerError, id="composer"),
    pytest.param("!x 1", ryaml.ConstructorError, id="constructor"),
])
def test_errors_from_rust_have_a_problem(source, error):
    with pytest.raises(error) as info:
        ryaml.loads(source)
    assert info.value.problem
    assert info.value.context is None
