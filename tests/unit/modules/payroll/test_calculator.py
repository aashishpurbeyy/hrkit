"""Unit tests for the UK payroll calculator (2025/26 rates)."""

from dataclasses import FrozenInstanceError
from decimal import Decimal as D

import pytest

from api.app.modules.payroll.calculator import (
    PayBreakdown,
    annual_income_tax,
    annual_national_insurance,
    money,
    monthly_pay,
    personal_allowance,
)


class TestMoney:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (D("2.345"), D("2.35")),  # half rounds up, not to even
            (D("2.335"), D("2.34")),
            (D("2.344"), D("2.34")),
            (D("-2.345"), D("-2.35")),
            (D("10"), D("10.00")),
        ],
    )
    def test_rounds_half_up_to_pence(self, value, expected):
        result = money(value)
        assert result == expected
        assert result.as_tuple().exponent == -2


class TestPersonalAllowance:
    @pytest.mark.parametrize(
        ("tax_code", "expected"),
        [
            ("1257L", D("12570")),
            ("1257M", D("12570")),
            ("1257N", D("12570")),
            ("1257T", D("12570")),
            ("1100L", D("11000")),
            (" 1257l ", D("12570")),  # trimmed and case-insensitive
        ],
    )
    def test_allowance_from_tax_code(self, tax_code, expected):
        assert personal_allowance(tax_code, D("30000")) == expected

    def test_br_has_no_allowance(self):
        assert personal_allowance("BR", D("30000")) is None

    def test_0t_has_zero_allowance(self):
        assert personal_allowance("0T", D("30000")) == 0

    def test_0t_is_not_tapered(self):
        assert personal_allowance("0T", D("150000")) == 0

    def test_unsupported_code_falls_back_to_standard_allowance(self):
        assert personal_allowance("K100", D("30000")) == D("12570")

    @pytest.mark.parametrize(
        ("income", "expected"),
        [
            (D("100000"), D("12570")),  # taper starts above £100k
            (D("100002"), D("12569")),  # £1 lost per £2 over
            (D("110000"), D("7570")),
            (D("125140"), D("0")),  # fully withdrawn
            (D("200000"), D("0")),  # never negative
        ],
    )
    def test_allowance_tapers_above_100k(self, income, expected):
        assert personal_allowance("1257L", income) == expected

    def test_taper_applies_to_custom_allowance(self):
        assert personal_allowance("1100L", D("104000")) == D("9000")


class TestAnnualIncomeTax:
    @pytest.mark.parametrize(
        ("taxable_pay", "expected"),
        [
            (D("0"), D("0.00")),
            (D("10000"), D("0.00")),  # below allowance
            (D("12570"), D("0.00")),  # exactly the allowance
            (D("12570.03"), D("0.01")),  # 0.006 rounds up
            (D("30000"), D("3486.00")),  # basic rate only
            (D("50270"), D("7540.00")),  # top of basic band
            (D("60000"), D("11432.00")),  # into higher rate
            (D("110000"), D("33432.00")),  # higher rate with tapered allowance
            (D("125140"), D("42516.00")),  # no allowance left
            (D("150000"), D("53703.00")),  # into additional rate
        ],
    )
    def test_standard_code_bands(self, taxable_pay, expected):
        assert annual_income_tax(taxable_pay, "1257L") == expected

    def test_default_tax_code_is_1257l(self):
        assert annual_income_tax(D("60000")) == annual_income_tax(D("60000"), "1257L")

    @pytest.mark.parametrize(("taxable_pay", "expected"), [(D("30000"), D("6000.00")), (D("80000"), D("16000.00"))])
    def test_br_taxes_everything_at_basic_rate(self, taxable_pay, expected):
        assert annual_income_tax(taxable_pay, "BR") == expected

    @pytest.mark.parametrize(("taxable_pay", "expected"), [(D("30000"), D("6000.00")), (D("60000"), D("16460.00"))])
    def test_0t_taxes_from_first_pound(self, taxable_pay, expected):
        assert annual_income_tax(taxable_pay, "0T") == expected

    def test_tax_never_decreases_as_pay_rises(self):
        pays = [D(p) for p in range(0, 200_001, 2_500)]
        taxes = [annual_income_tax(p) for p in pays]
        assert taxes == sorted(taxes)


class TestAnnualNationalInsurance:
    @pytest.mark.parametrize(
        ("gross_pay", "expected"),
        [
            (D("0"), D("0.00")),
            (D("12570"), D("0.00")),  # primary threshold
            (D("30000"), D("1394.40")),  # 8% main rate
            (D("50270"), D("3016.00")),  # upper earnings limit
            (D("60000"), D("3210.60")),  # plus 2% above the limit
        ],
    )
    def test_ni_bands(self, gross_pay, expected):
        assert annual_national_insurance(gross_pay) == expected


class TestMonthlyPay:
    def test_typical_salary_with_pension(self):
        assert monthly_pay(D("36000"), "1257L", D("5")) == PayBreakdown(
            gross_pay=D("3000.00"),
            pension_contribution=D("150.00"),
            income_tax=D("360.50"),
            national_insurance=D("156.20"),
            net_pay=D("2333.30"),
        )

    def test_without_pension(self):
        pay = monthly_pay(D("36000"), "1257L", D("0"))
        assert pay.pension_contribution == D("0.00")
        assert pay.income_tax == D("390.50")
        assert pay.net_pay == D("2453.30")

    def test_high_earner(self):
        assert monthly_pay(D("150000")) == PayBreakdown(
            gross_pay=D("12500.00"),
            pension_contribution=D("625.00"),
            income_tax=D("4194.00"),
            national_insurance=D("417.55"),
            net_pay=D("7263.45"),
        )

    def test_pension_reduces_tax_but_not_ni(self):
        without = monthly_pay(D("40000"), pension_rate=D("0"))
        with_pension = monthly_pay(D("40000"), pension_rate=D("10"))
        assert with_pension.income_tax < without.income_tax
        assert with_pension.national_insurance == without.national_insurance

    def test_gross_is_rounded_to_pence(self):
        assert monthly_pay(D("25000")).gross_pay == D("2083.33")

    def test_accepts_int_salary_and_pension_rate(self):
        assert monthly_pay(36000, "1257L", 5) == monthly_pay(D("36000"), "1257L", D("5"))

    @pytest.mark.parametrize("salary", ["0", "12000", "25000", "36000", "55555.55", "99999", "125140", "250000"])
    @pytest.mark.parametrize("tax_code", ["1257L", "BR", "0T"])
    def test_net_pay_is_gross_minus_deductions(self, salary, tax_code):
        pay = monthly_pay(D(salary), tax_code)
        assert pay.net_pay == pay.gross_pay - pay.pension_contribution - pay.income_tax - pay.national_insurance
        for amount in (pay.gross_pay, pay.pension_contribution, pay.income_tax, pay.national_insurance, pay.net_pay):
            assert amount.as_tuple().exponent == -2

    def test_breakdown_is_immutable(self):
        pay = monthly_pay(D("36000"))
        with pytest.raises(FrozenInstanceError):
            pay.net_pay = D("0")  # type: ignore[misc]
