import argparse

import pytest

from zombie_escape.zombie_escape import _parse_character_spec


@pytest.mark.parametrize("value", ["mbl", "fkd", "MYD"])
def test_parse_character_spec_accepts_compact_codes(value: str) -> None:
    assert _parse_character_spec(value) == value.lower()


@pytest.mark.parametrize("value", ["male", "female", "mb", "xbl", "mbx"])
def test_parse_character_spec_rejects_non_compact_codes(value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        _parse_character_spec(value)
