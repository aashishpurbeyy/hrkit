"""Unit tests for the integrations request schemas."""

import pytest
from pydantic import TypeAdapter, ValidationError

from api.app.modules.integrations.schemas import AccountNumber, SortCode

account_number = TypeAdapter(AccountNumber)
sort_code = TypeAdapter(SortCode)


class TestAccountNumber:
    def test_accepts_eight_ascii_digits(self):
        assert account_number.validate_python("12345674") == "12345674"

    @pytest.mark.parametrize(
        "value",
        [
            "",
            "1234567",  # too short
            "123456789",  # too long
            "1234567a",
            "1234 5674",
            "١٢٣٤٥٦٧٤",  # Arabic-Indic digits
            "１２３４５６７４",  # fullwidth digits
            "²2345674",  # superscript
        ],
    )
    def test_rejects_anything_else(self, value):
        with pytest.raises(ValidationError):
            account_number.validate_python(value)


class TestSortCode:
    @pytest.mark.parametrize("value", ["201471", "20-14-71", "20 14 71", " 20-14 71 "])
    def test_normalises_to_dashed_form(self, value):
        assert sort_code.validate_python(value) == "20-14-71"

    @pytest.mark.parametrize(
        "value",
        [
            "",
            "20147",  # too short
            "2014711",  # too long
            "20-14-7a",
            "20.14.71",
            "٢٠-١٤-٧١",  # Arabic-Indic digits
            "２０-１４-７１",  # fullwidth digits
        ],
    )
    def test_rejects_anything_else(self, value):
        with pytest.raises(ValidationError):
            sort_code.validate_python(value)
