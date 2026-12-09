"""
Writer: LifeLink Team

Tests for the shared foundations: parsing, enums, rules and messages.
"""

from datetime import date, datetime, timedelta

import pytest

from blood_bank.core import (
    BLOOD_TYPE_VALUES,
    BLOOD_TYPES,
    BloodType,
    BloodUnitStatus,
    ErrorMessage,
    RequestStatus,
    Rules,
    ValidationError,
    age_on,
    error_message,
    parse_date,
    validate_blood_type,
)
from blood_bank.models import BloodUnit, Donor, Request

# --------------------------------------------------------------------------
# Parsing and enums
# --------------------------------------------------------------------------


def test_parse_date_accepts_iso_text_and_dates():
    expected = date(2026, 1, 15)
    assert parse_date("2026-01-15") == expected
    assert parse_date(expected) == expected


def test_parse_date_accepts_whitespace_and_datetimes():
    expected = date(2026, 1, 15)
    assert parse_date(" 2026-01-15 ") == expected
    assert parse_date(datetime(2026, 1, 15, 9, 30)) == expected


def test_parse_date_rejects_bad_text():
    with pytest.raises(ValidationError) as caught:
        parse_date("15/01/2026")
    assert caught.value.field == "date"


def test_message_templates_render_and_stringify():
    assert error_message(ErrorMessage.FIELD_REQUIRED, field="name") == "name is required"
    assert str(ErrorMessage.DATE_FORMAT) == "Date must be YYYY-MM-DD"


def test_blood_type_constants_are_ordered_and_in_sync():
    expected = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
    assert BLOOD_TYPE_VALUES == expected
    assert BLOOD_TYPES == BLOOD_TYPE_VALUES


def test_validate_blood_type_is_case_insensitive():
    assert validate_blood_type("a+") == BloodType.A_POSITIVE
    assert validate_blood_type(BloodType.O_NEGATIVE) == BloodType.O_NEGATIVE


def test_validate_blood_type_rejects_unknown_value():
    with pytest.raises(ValidationError) as caught:
        validate_blood_type("C+")
    assert caught.value.field == "blood_type"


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


def test_unit_date_invariant_is_enforced_in_both_directions():
    unit = _unit()

    with pytest.raises(ValidationError):
        unit.collected = date(2026, 2, 5)  # same as expires
    with pytest.raises(ValidationError):
        unit.collected = date(2026, 2, 6)  # after expires

    unit.collected = date(2025, 12, 31)
    assert unit.collected == date(2025, 12, 31)


def test_unit_from_dict_refreshes_stale_expiry_status():
    unit = BloodUnit.from_dict(
        {
            "id": 1,
            "barcode": "U-001",
            "donor_id": 1,
            "blood_type": "A+",
            "collected": "2020-01-01",
            "expires": "2020-02-05",
            "status": "available",
        }
    )
    assert unit.status == BloodUnitStatus.EXPIRED


def test_unit_barcode_factory_rejects_non_positive_numbers():
    assert BloodUnit.make_barcode(42) == "U-042"
    with pytest.raises(ValidationError):
        BloodUnit.make_barcode(0)
    with pytest.raises(ValidationError):
        BloodUnit.make_barcode(True)


def test_donor_round_trip_preserves_dates_and_enums():
    donor = _donor(last_donation=date(2026, 1, 1))
    assert Donor.from_dict(donor.to_dict()).to_dict() == donor.to_dict()


def test_donor_name_allows_dots_but_rejects_digits():
    assert _donor(name="Dr. Karim").name == "Dr. Karim"
    with pytest.raises(ValidationError):
        _donor(name="Karim 2")


def test_from_dict_reports_missing_fields():
    with pytest.raises(ValidationError) as caught:
        Donor.from_dict({"id": 1})
    assert "Missing required fields" in str(caught.value)


# --------------------------------------------------------------------------
# Request model
# --------------------------------------------------------------------------


def _request(**overrides) -> Request:
    values = {
        "id": 1,
        "hospital": "General Hospital",
        "blood_type": "A+",
        "units": 3,
        "urgent": False,
        "status": RequestStatus.PENDING,
        "created_at": date(2026, 1, 1),
        "issued_count": 0,
    }
    values.update(overrides)
    return Request(**values)


def test_request_derived_state_and_round_trip():
    request = _request(issued_count=1)

    assert request.remaining == 2
    assert request.is_complete is False
    assert request.is_pending is True

    data = request.to_dict()
    assert data["remaining"] == 2
    assert Request.from_dict(data).to_dict() == data


def test_request_validate_fields_rejects_bool_and_limits():
    assert Request.validate_fields("General", "A+", True) == ["Units must be at least 1"]
    assert Request.validate_fields("General", "A+", 21) == ["Units cannot exceed 20"]
    assert Request.validate_fields("", "C+", 0) == [
        "hospital is required",
        "Invalid blood type",
        "Units must be at least 1",
    ]
    assert Request.validate_fields("General", "A+", 2) == []


def test_request_rejects_invalid_status_and_issued_count():
    with pytest.raises(ValidationError):
        _request(status="unknown")
    with pytest.raises(ValidationError):
        _request(units=2, issued_count=3)
    with pytest.raises(ValidationError):
        _request(urgent=1)
