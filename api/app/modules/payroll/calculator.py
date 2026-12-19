"""Monthly pay calculation using simplified UK rates (England, 2025/26).

This is for demonstration and is not a substitute for HMRC-approved payroll software:
it works on annual figures divided by 12, ignores cumulative tax and Scottish/Welsh rates,
and supports only L/M/N/T, BR and 0T tax codes.
"""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
TWO_PLACES = Decimal("0.01")

PERSONAL_ALLOWANCE = Decimal("12570")
ALLOWANCE_TAPER_THRESHOLD = Decimal("100000")
BASIC_RATE_BAND = Decimal("37700")
ADDITIONAL_RATE_THRESHOLD = Decimal("125140")
BASIC_RATE = Decimal("0.20")
HIGHER_RATE = Decimal("0.40")
ADDITIONAL_RATE = Decimal("0.45")

NI_PRIMARY_THRESHOLD = Decimal("12570")
NI_UPPER_EARNINGS_LIMIT = Decimal("50270")
NI_MAIN_RATE = Decimal("0.08")
NI_UPPER_RATE = Decimal("0.02")


def money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def personal_allowance(tax_code: str, annual_income: Decimal) -> Decimal | None:
    """Tax-free allowance for a tax code, or None for BR (everything taxed at the basic rate)."""
    code = tax_code.strip().upper()
    if code == "BR":
        return None
    if code == "0T":
        return ZERO
    match = re.fullmatch(r"(\d+)[LMNT]", code)
    allowance = Decimal(match.group(1)) * 10 if match else PERSONAL_ALLOWANCE
    if annual_income > ALLOWANCE_TAPER_THRESHOLD:  # lose £1 of allowance per £2 over £100k
        allowance = max(ZERO, allowance - (annual_income - ALLOWANCE_TAPER_THRESHOLD) / 2)
    return allowance


def annual_income_tax(taxable_pay: Decimal, tax_code: str = "1257L") -> Decimal:
    allowance = personal_allowance(tax_code, taxable_pay)
    if allowance is None:
        return money(taxable_pay * BASIC_RATE)
    taxable = max(ZERO, taxable_pay - allowance)
    additional = max(ZERO, taxable_pay - ADDITIONAL_RATE_THRESHOLD)
    basic = min(taxable, BASIC_RATE_BAND)
    higher = max(ZERO, taxable - basic - additional)
    return money(basic * BASIC_RATE + higher * HIGHER_RATE + additional * ADDITIONAL_RATE)


def annual_national_insurance(gross_pay: Decimal) -> Decimal:
    """Employee Class 1 National Insurance."""
    main_band = min(max(ZERO, gross_pay - NI_PRIMARY_THRESHOLD), NI_UPPER_EARNINGS_LIMIT - NI_PRIMARY_THRESHOLD)
    upper_band = max(ZERO, gross_pay - NI_UPPER_EARNINGS_LIMIT)
    return money(main_band * NI_MAIN_RATE + upper_band * NI_UPPER_RATE)


@dataclass(frozen=True)
class PayBreakdown:
    gross_pay: Decimal
    pension_contribution: Decimal
    income_tax: Decimal
    national_insurance: Decimal
    net_pay: Decimal


def monthly_pay(annual_salary: Decimal, tax_code: str = "1257L", pension_rate: Decimal = Decimal("5")) -> PayBreakdown:
    """One month's pay. Pension is taken before tax (net pay arrangement) but not before NI."""
    annual_salary = Decimal(annual_salary)
    annual_pension = annual_salary * Decimal(pension_rate) / 100
    gross = money(annual_salary / 12)
    pension = money(annual_pension / 12)
    tax = money(annual_income_tax(annual_salary - annual_pension, tax_code) / 12)
    ni = money(annual_national_insurance(annual_salary) / 12)
    return PayBreakdown(
        gross_pay=gross,
        pension_contribution=pension,
        income_tax=tax,
        national_insurance=ni,
        net_pay=gross - pension - tax - ni,
    )
