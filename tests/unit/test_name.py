import pytest

from lexlegis.errors import ConfigurationError
from lexlegis.name import law_name


@pytest.mark.parametrize(
    ("class_name", "name"),
    [
        ("BalanceNeverNegativeLaw", "balance_never_negative"),
        ("WalletLaw", "wallet"),
        ("Wallet", "wallet"),
        ("HTTPServerLaw", "http_server"),
        ("Order2PayLaw", "order2_pay"),
        ("SomeLawLaw", "some_law"),
        ("snake_caseLaw", "snake_case"),
        ("A", "a"),
        ("Law_", "law_"),
        ("LawLaw", "law"),
        ("XLaw", "x"),
        ("lowerLaw", "lower"),
        ("_PrivateLaw", "_private"),
    ],
)
def test_law_name(class_name: str, name: str) -> None:
    assert law_name(class_name) == name


@pytest.mark.parametrize("class_name", ["Law", ""])
def test_empty_name_is_an_error(class_name: str) -> None:
    with pytest.raises(ConfigurationError):
        law_name(class_name)


def test_law_alone_message() -> None:
    with pytest.raises(ConfigurationError, match="only Law"):
        law_name("Law")


@pytest.mark.parametrize(
    "class_name", ["Café", "Wallet Law", "Wallet-Law", "Wallet\n", "\uff37allet", "名前"]
)
def test_non_ascii_or_other_characters_are_an_error(class_name: str) -> None:
    with pytest.raises(ConfigurationError, match="ASCII letters, digits and _"):
        law_name(class_name)


def test_non_string_is_an_error() -> None:
    with pytest.raises(ConfigurationError, match="must be a string"):
        law_name(5)  # type: ignore[arg-type]
