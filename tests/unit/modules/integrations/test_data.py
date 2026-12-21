"""Unit tests for the Luhn helpers behind the simulated bank's account number check."""

import random

import pytest

from api.app.modules.integrations.providers.data import (
    CLOSED_ACCOUNTS,
    REGISTERED_ACCOUNTS,
    generate_account_number,
    luhn_check_digit,
    luhn_valid,
    make_account_number,
)


class TestLuhnCheckDigit:
    @pytest.mark.parametrize(
        ("digits", "expected"),
        [
            ("7992739871", "3"),  # the textbook Luhn example: 79927398713
            ("1234567", "4"),
            ("0000000", "0"),
            ("", "0"),
            ("5", "9"),  # 5*2=10 -> 1, so 10-1=9
        ],
    )
    def test_known_values(self, digits, expected):
        assert luhn_check_digit(digits) == expected

    @pytest.mark.parametrize("digits", ["5", "6", "7", "8", "9"])
    def test_doubled_digits_over_nine_subtract_nine(self, digits):
        # The rightmost payload digit is doubled; 5..9 double to 10..18 and reduce to 1..9.
        doubled = int(digits) * 2 - 9
        assert luhn_check_digit(digits) == str((10 - doubled) % 10)

    def test_returns_a_single_digit(self):
        rng = random.Random(1)
        for _ in range(200):
            digits = f"{rng.randrange(10**7):07d}"
            check = luhn_check_digit(digits)
            assert len(check) == 1
            assert check.isdigit()


class TestLuhnValid:
    @pytest.mark.parametrize("number", ["79927398713", "12345674", "00000000", "0"])
    def test_valid_numbers(self, number):
        assert luhn_valid(number) is True

    @pytest.mark.parametrize("number", ["79927398710", "12345670", "12345675", "00000001"])
    def test_wrong_check_digit(self, number):
        assert luhn_valid(number) is False

    @pytest.mark.parametrize(
        "number",
        [
            "",
            "1234567a",
            "1234-5674",
            "1234 5674",
            " 12345674",
            "12345674 ",
            "-12345674",
            "١٢٣٤٥٦٧٤",  # Arabic-Indic digits: the computed check digit is ASCII, so never equal
        ],
    )
    def test_rejects_non_digit_input(self, number):
        assert luhn_valid(number) is False

    def test_detects_every_single_digit_error(self):
        number = make_account_number("1234567")
        for position in range(len(number)):
            for replacement in "0123456789":
                if replacement == number[position]:
                    continue
                mistyped = number[:position] + replacement + number[position + 1 :]
                assert luhn_valid(mistyped) is False, mistyped

    def test_detects_adjacent_transpositions(self):
        number = make_account_number("1234567")
        for i in range(len(number) - 1):
            a, b = number[i], number[i + 1]
            if a == b or {a, b} == {"0", "9"}:  # Luhn's one blind spot: 09 <-> 90
                continue
            swapped = number[:i] + b + a + number[i + 2 :]
            assert luhn_valid(swapped) is False, swapped

    @pytest.mark.parametrize("number", ["²2345670", "1²345674", "１２３４５６７４"])  # superscript, fullwidth
    def test_non_ascii_digits_are_rejected_not_crashed(self, number):
        # str.isdigit() accepts these, but int() cannot parse superscripts.
        assert luhn_valid(number) is False


class TestMakeAccountNumber:
    def test_appends_check_digit(self):
        assert make_account_number("1234567") == "12345674"

    def test_result_is_valid(self):
        for prefix in ("0000000", "1234567", "9999999", "7654321"):
            number = make_account_number(prefix)
            assert len(number) == 8
            assert number.startswith(prefix)
            assert luhn_valid(number)


class TestGenerateAccountNumber:
    def test_generates_valid_eight_digit_numbers(self):
        rng = random.Random(42)
        for _ in range(500):
            number = generate_account_number(rng)
            assert len(number) == 8
            assert number.isdigit()
            assert number[0] != "0"  # first seven digits come from 1_000_000..9_999_999
            assert luhn_valid(number)

    def test_is_deterministic_for_a_seed(self):
        first = [generate_account_number(random.Random(7)) for _ in range(3)]
        second = [generate_account_number(random.Random(7)) for _ in range(3)]
        assert first == second


class TestDatasets:
    @pytest.mark.parametrize(("sort_code", "account_number"), [*REGISTERED_ACCOUNTS, *CLOSED_ACCOUNTS])
    def test_fixture_accounts_pass_the_bank_check(self, sort_code, account_number):
        assert len(account_number) == 8
        assert luhn_valid(account_number)
