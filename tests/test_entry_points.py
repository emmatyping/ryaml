"""Check the Python wrappers around the Rust loader and dumper."""

import io

import pytest
import ryaml

yaml = pytest.importorskip("yaml")

from hypothesis import given, strategies as st

STR = "tag:yaml.org,2002:str"


@pytest.mark.parametrize("load", [ryaml.load, ryaml.load_all])
@pytest.mark.parametrize("source", ["a: 1", b"a: 1", None])
def test_load_requires_a_file(load, source):
    with pytest.raises(TypeError, match="^fp must be a file-like object$"):
        load(source)


class NamedStream(io.StringIO):
    def __init__(self, text, name):
        super().__init__(text)
        self.name = name


@given(st.text())
def test_loader_keeps_its_stream_and_name(name):
    stream = NamedStream("a: 1", name)
    loader = ryaml.RSafeLoader(stream)
    assert loader.stream is stream
    assert loader.name == name


@pytest.mark.parametrize("source", ["a: 1", b"a: 1", io.StringIO("a: 1")])
def test_loader_name_without_a_named_stream(source):
    loader = ryaml.RSafeLoader(source)
    assert loader.stream is source
    assert loader.name == "<file>"


def test_loader_has_pyyaml_constructor_and_resolver_state():
    # Subclasses can use what BaseLoader's constructor and resolver set up.
    state = vars(yaml.constructor.BaseConstructor()) | vars(yaml.resolver.BaseResolver())
    assert state
    assert state.items() <= vars(ryaml.RSafeLoader("a: 1")).items()


@given(st.fixed_dictionaries({}, optional={
    "default_style": st.sampled_from([None, "'", '"', "|", ">"]),
    "default_flow_style": st.sampled_from([None, True, False]),
    "sort_keys": st.booleans(),
}))
def test_dumper_options_are_readable_like_pyyaml(options):
    # PyYAML's representer methods read these from the dumper.
    actual = ryaml.RSafeDumper(io.StringIO(), **options)
    expected = yaml.SafeDumper(io.StringIO(), **options)
    for name in ("default_style", "default_flow_style", "sort_keys"):
        assert getattr(actual, name) == getattr(expected, name), name


def test_dumps_uses_a_subclass_without_representers():
    class Indented(ryaml.RSafeDumper):
        def __new__(cls, stream, **options):
            return super().__new__(cls, stream, indent=4, **options)

    value = {"a": {"b": 1}}
    assert ryaml.dumps(value) == "a:\n  b: 1\n"
    assert ryaml.dumps(value, Dumper=Indented) == "a:\n    b: 1\n"


@pytest.mark.parametrize(("registry", "add"), [
    ("yaml_representers", ryaml.add_representer),
    ("yaml_multi_representers", ryaml.add_multi_representer),
])
def test_dumps_uses_a_single_kind_of_representer(monkeypatch, registry, add):
    # Registering either kind alone must turn off the fast path.
    class Value:
        pass

    dumper = ryaml.RSafeDumper
    monkeypatch.setattr(dumper, registry, dict(getattr(dumper, registry)))
    add(Value, lambda dumper, value: dumper.represent_scalar(STR, "custom"))
    assert ryaml.dumps([Value()]) == "- custom\n"
