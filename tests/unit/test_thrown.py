import itertools

from lexlegis.thrown import MAX_CAUSE_DEPTH, describe_thrown, error_type, show


class CustomError(Exception):
    pass


def chain(*excs: BaseException) -> BaseException:
    for outer, inner in itertools.pairwise(excs):
        outer.__cause__ = inner
    return excs[0]


def test_single_exception() -> None:
    assert error_type(ValueError("x")) == ("builtins.ValueError",)


def test_custom_class_uses_module_and_qualname() -> None:
    assert error_type(CustomError()) == (f"{__name__}.CustomError",)


def test_nested_class_uses_qualname() -> None:
    class Inner(Exception):
        pass

    assert error_type(Inner()) == (f"{__name__}.test_nested_class_uses_qualname.<locals>.Inner",)


def test_cause_chain_in_order() -> None:
    e = chain(KeyError(), ValueError(), CustomError())
    assert error_type(e) == ("builtins.KeyError", "builtins.ValueError", f"{__name__}.CustomError")


def test_context_is_not_followed() -> None:
    e = KeyError("outer")
    e.__context__ = ValueError("inner")
    assert error_type(e) == ("builtins.KeyError",)


def test_system_exit_has_a_type() -> None:
    assert error_type(SystemExit(1)) == ("builtins.SystemExit",)


def test_exception_group_members_are_not_inspected() -> None:
    a = ExceptionGroup("g", [ValueError()])
    b = ExceptionGroup("g", [KeyError()])
    assert error_type(a) == error_type(b) == ("builtins.ExceptionGroup",)


def test_self_cycle_stops() -> None:
    e = ValueError()
    e.__cause__ = e
    assert error_type(e) == ("builtins.ValueError",)


def test_two_element_cycle_stops_after_each_once() -> None:
    a, b = ValueError(), KeyError()
    a.__cause__ = b
    b.__cause__ = a
    assert error_type(a) == ("builtins.ValueError", "builtins.KeyError")


def test_two_equal_types_are_not_a_cycle() -> None:
    assert error_type(chain(ValueError(), ValueError())) == ("builtins.ValueError",) * 2


def test_depth_is_capped_at_100() -> None:
    excs = [ValueError(str(i)) for i in range(150)]
    assert len(error_type(chain(*excs))) == MAX_CAUSE_DEPTH == 100


def test_exactly_100_deep_is_whole() -> None:
    assert len(error_type(chain(*[ValueError() for _ in range(100)]))) == 100


class BadCause(Exception):
    @property
    def __cause__(self) -> BaseException | None:  # type: ignore[override]
        raise RuntimeError("no")


def test_unreadable_cause_adds_marker_and_stops() -> None:
    assert error_type(BadCause()) == (f"{__name__}.BadCause", "<unreadable>")


class BadMeta(type):
    @property
    def __module__(cls) -> str:  # type: ignore[override]
        raise RuntimeError("no")


def test_unreadable_qualname_is_the_marker() -> None:
    cls = BadMeta("Weird", (Exception,), {})
    assert error_type(cls()) == ("<unreadable>",)


def test_describe_thrown() -> None:
    assert describe_thrown(ValueError("boom")) == "ValueError: boom"
    assert describe_thrown(ValueError()) == "ValueError: "
    assert describe_thrown(SystemExit(3)) == "SystemExit: 3"


class BadText(Exception):
    def __str__(self) -> str:
        raise RuntimeError("no")


def test_describe_thrown_never_raises() -> None:
    assert describe_thrown(BadText()) == "BadText: (value cannot be shown)"


def test_show() -> None:
    assert show("a") == "'a'"
    assert show(5) == "5"
    assert show(True) == "True"
    assert show(None) == "None"
    assert show([1]) == "a list"
    assert show(len) == "a function"
    assert show("x" * 500) == "'" + "x" * 79 + "..."


def test_show_never_raises() -> None:
    class Evil:
        def __getattribute__(self, name: str) -> object:
            raise RuntimeError(name)

    text = show(Evil())
    assert text == "a value"
