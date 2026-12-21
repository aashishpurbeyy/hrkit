"""Self-generated datasets behind the simulated external services.

All banks, people and codes here are fictional.

Trigger values for demos and tests:
- Bank: sort code 99-99-99 simulates the bank being offline.
- DBS: surname "Unavailable" simulates the DBS service being offline.
- Home Office: share code ZZZZZZZZZ simulates the service being offline. Codes not in the
  dataset follow their first letter: U = unlimited, T = time-limited, N = no right to work,
  X = expired permission; anything else is not found.
"""

import random
from datetime import date

# Sort code -> (bank, branch)
SORT_CODES: dict[str, tuple[str, str]] = {
    "20-14-71": ("Northbridge Bank", "Leeds City"),
    "20-31-58": ("Northbridge Bank", "Manchester Piccadilly"),
    "30-92-16": ("Albion Savings Bank", "London Holborn"),
    "30-15-44": ("Albion Savings Bank", "Bristol Broadmead"),
    "40-11-62": ("Thames Mutual", "Reading"),
    "40-47-85": ("Thames Mutual", "Oxford High Street"),
    "60-83-12": ("Pennine Building Society", "Sheffield"),
    "77-91-03": ("Caledon Bank", "Glasgow Buchanan Street"),
    "09-01-28": ("Harbour Digital Bank", "Online"),
}
BANK_OUTAGE_SORT_CODE = "99-99-99"


def luhn_check_digit(digits: str) -> str:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return str((10 - total % 10) % 10)


def luhn_valid(number: str) -> bool:
    """Stands in for the UK modulus check that banks run on account numbers."""
    return number.isascii() and number.isdigit() and luhn_check_digit(number[:-1]) == number[-1]


def make_account_number(first_seven_digits: str) -> str:
    return first_seven_digits + luhn_check_digit(first_seven_digits)


def generate_account_number(rng: random.Random) -> str:
    return make_account_number(f"{rng.randrange(10**6, 10**7):07d}")


# Accounts known to the bank, for Confirmation of Payee name checks: (sort code, account) -> holder
REGISTERED_ACCOUNTS: dict[tuple[str, str], str] = {
    ("20-14-71", make_account_number("1234567")): "Priya Shah",
    ("30-92-16", make_account_number("2345678")): "Daniel Hughes",
    ("40-11-62", make_account_number("3456789")): "Olivia Bennett",
}

# Accounts that exist but reject incoming payments.
CLOSED_ACCOUNTS: set[tuple[str, str]] = {
    ("30-92-16", make_account_number("7654321")),
}

DBS_OUTAGE_SURNAME = "unavailable"

# (first name, last name, date of birth) -> disclosures on the person's record
DBS_RECORDS: dict[tuple[str, str, date], list[str]] = {
    ("morgan", "blake", date(1988, 4, 12)): ["Caution: theft (2016), spent"],
    ("jordan", "price", date(1979, 11, 3)): ["Conviction: driving while disqualified (2021)"],
    ("casey", "lloyd", date(1995, 7, 22)): ["Conviction: common assault (2019)"],
}

RTW_OUTAGE_SHARE_CODE = "ZZZZZZZZZ"

# Share code -> record held by the Home Office
SHARE_CODES: dict[str, dict] = {
    "W7K2M9P4Q": {
        "date_of_birth": date(1992, 3, 14),
        "outcome": "time_limited",
        "expiry_date": date(2028, 9, 30),
        "restrictions": "Sponsored worker: may only work for the sponsoring employer",
    },
    "A3F8R2L6N": {
        "date_of_birth": date(1986, 9, 2),
        "outcome": "unlimited",
        "expiry_date": None,
        "restrictions": None,
    },
    "H5D9T1C7B": {
        "date_of_birth": date(1998, 1, 27),
        "outcome": "time_limited",
        "expiry_date": date(2024, 12, 31),
        "restrictions": "Graduate visa",
    },
    "K8P3V6M2X": {
        "date_of_birth": date(2001, 6, 18),
        "outcome": "time_limited",
        "expiry_date": date(2027, 6, 30),
        "restrictions": "Student visa: maximum 20 hours per week during term time",
    },
}
