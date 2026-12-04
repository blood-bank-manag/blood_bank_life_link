"""
Writer: LifeLink Team

Tests for the shared foundations: parsing, enums, rules and messages.
"""

from datetime import date, timedelta

import pytest

from blood_bank.core import (
    BloodType,
    Rules,
    ValidationError,
    age_on,
    parse_date,
    validate_blood_type,
)
from blood_bank.models import BloodUnit, Donor

# --------------------------------------------------------------------------
# Parsing and enums
# --------------------------------------------------------------------------


def test_parse_date_accepts_iso_text_and_dates():
    expected = date(2026, 1, 15)
    assert parse_date("2026-01-15") == expected
    assert parse_date(expected) == expected


def test_parse_date_rejects_bad_text():
    with pytest.raises(ValidationError):
        parse_date("15/01/2026")


def test_validate_blood_type_is_case_insensitive():
    assert validate_blood_type("a+") == BloodType.A_POSITIVE
    assert validate_blood_type(BloodType.O_NEGATIVE) == BloodType.O_NEGATIVE


def test_validate_blood_type_rejects_unknown_value():
    with pytest.raises(ValidationError):
        validate_blood_type("C+")


def test_age_on_respects_birthday_not_yet_reached():
    birth = date(2000, 12, 31)
    assert age_on(birth, date(2025, 12, 30)) == 24
    assert age_on(birth, date(2025, 12, 31)) == 25


def test_rule_values_match_the_project_plan():
    assert Rules.MINIMUM_TIME_INTERVAL_BETWEEN_DONATIONS_IN_DAYS == 90
    assert Rules.BLOOD_SHELF_LIFE_IN_DAYS == 35
    assert Rules.LESS_AGE_IN_YEARS == 18
    assert Rules.MAX_AGE_IN_YEARS == 65
    assert Rules.LESS_DONOR_WEIGHT_IN_KG == 50
    assert Rules.LOW_STOCK_THRESHOLD == 5
    assert Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS == 3


# --------------------------------------------------------------------------
# Donor model
# --------------------------------------------------------------------------


def _donor(**overrides) -> Donor:
    values = {
        "id": 1,
        "name": "Karim M",
        "blood_type": "O-",
        "birth_date": "1990-01-01",
        "weight_kg": 75,
        "phone": "1234567890",
        "last_donation": None,
    }
    values.update(overrides)
    return Donor(**values)


def test_donor_without_last_donation_is_eligible():
    assert _donor().is_eligible(date(2026, 1, 1)) is True


def test_donor_inside_90_day_window_is_not_eligible():
    donor = _donor(last_donation=date(2026, 1, 1))
    eligible, reasons = donor.check_can_donate(date(2026, 3, 1))
    assert eligible is False
    assert "Donated less than 90 days ago" in reasons


def test_donor_exactly_90_days_after_donation_is_eligible():
    donor = _donor(last_donation=date(2026, 1, 1))
    assert donor.is_eligible(date(2026, 4, 1)) is True


def test_underweight_donor_is_not_eligible():
    donor = _donor(weight_kg=49)
    assert donor.is_eligible(date(2026, 1, 1)) is False


def test_registration_rejects_minors_and_underweight_donors():
    with pytest.raises(ValidationError):
        Donor.validate_registration(
            "Young Donor", "A+", date.today() - timedelta(days=365 * 17), 60, "1234567890"
        )

    with pytest.raises(ValidationError):
        Donor.validate_registration(
            "Light Donor", "A+", date.today() - timedelta(days=365 * 30), 45, "1234567891"
        )


def test_donor_rejects_bad_phone_and_future_donation():
    with pytest.raises(ValidationError):
        _donor(phone="abc")
    with pytest.raises(ValidationError):
        _donor(last_donation=date.today() + timedelta(days=1))


# --------------------------------------------------------------------------
# Blood unit model
# --------------------------------------------------------------------------


def _unit(**overrides) -> BloodUnit:
    values = {
        "id": 1,
        "barcode": "U-001",
        "donor_id": 1,
        "blood_type": "A+",
        "collected": date(2026, 1, 1),
        "expires": date(2026, 2, 5),
    }
    values.update(overrides)
    return BloodUnit(**values)


def test_new_unit_expires_after_35_days():
    unit = BloodUnit.new(
        id=1,
        barcode="U-001",
        donor_id=1,
        blood_type="A+",
        collected=date(2026, 1, 1),
    )
    assert unit.expires == date(2026, 2, 5)


def test_unit_expiry_flags():
    unit = _unit()
    assert unit.is_expired(date(2026, 2, 6)) is True
    assert unit.is_expired(date(2026, 2, 5)) is False
    assert unit.is_expiring_soon(date(2026, 2, 3)) is True
    assert unit.is_expiring_soon(date(2026, 1, 1)) is False


def test_unit_rejects_invalid_barcode_and_expiry_order():
    with pytest.raises(ValidationError):
        _unit(barcode="X-1")
    with pytest.raises(ValidationError):
        _unit(expires=date(2025, 12, 1))
