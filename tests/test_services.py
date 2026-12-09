"""
Writer: LifeLink Team

End-to-end tests for the SQLite-backed service layer.
"""

from datetime import date, timedelta

import pytest

from blood_bank.core import RequestStatus, Rules, ValidationError
from blood_bank.services import can_receive, compatible_donor_types

# --------------------------------------------------------------------------
# Compatibility (R3)
# --------------------------------------------------------------------------


def test_compatible_donor_types_are_ordered_and_correct():
    assert compatible_donor_types("O-") == ["O-"]
    assert compatible_donor_types("A+") == ["A+", "A-", "O+", "O-"]
    assert compatible_donor_types("AB+") == [
        "AB+",
        "AB-",
        "A+",
        "A-",
        "B+",
        "B-",
        "O+",
        "O-",
    ]


def test_can_receive_uses_abo_rhd_rules():
    assert can_receive("AB+", "O-") is True
    assert can_receive("O-", "A+") is False
    assert can_receive("A+", "A-") is True
    assert can_receive("A-", "A+") is False


def test_compatible_donor_types_returns_a_copy():
    types = compatible_donor_types("A+")
    types.append("Z+")

    assert compatible_donor_types("A+") == ["A+", "A-", "O+", "O-"]


# --------------------------------------------------------------------------
# Donors and donations (R1/R4)
# --------------------------------------------------------------------------


def test_seed_has_the_documented_donor_dataset(donation):
    donors = donation.list_donors()
    assert len(donors) == 8
    assert donors[0].name == "Karim M"
    assert donors[0].blood_type.value == "O-"


def test_eligibility_reports_interval_and_weight_reasons(donation):
    karim = donation.check_eligibility(1)
    assert karim["eligible"] is True
    assert karim["days_since_last_donation"] == 97

    sara = donation.check_eligibility(2)
    assert sara["eligible"] is False
    assert "Donated less than 90 days ago" in sara["reasons"]

    hana = donation.search_donors("Hana")[0]
    assert donation.check_eligibility(hana.id)["eligible"] is False


def test_donation_inserts_unit_and_updates_last_donation(donation):
    before = len(donation.list_donors())
    result = donation.donate(1, "O-", today=date.today())

    assert result["eligible"] is True
    assert result["unit_barcode"] == "U-036"
    assert (
        result["expires"]
        == (date.today() + timedelta(days=Rules.BLOOD_SHELF_LIFE_IN_DAYS)).isoformat()
    )

    donor = donation.get_donor(1)
    assert donor.last_donation == date.today()
    assert len(donation.list_donors()) == before

    # A second donation on the same day must be rejected by R1.
    second = donation.donate(1, "O-", today=date.today())
    assert second["eligible"] is False


def test_donation_rejects_wrong_blood_type(donation):
    with pytest.raises(ValidationError):
        donation.donate(1, "A+")


def test_register_donor_validates_and_persists(donation):
    donor_id, message = donation.register_donor(
        "New Donor", "B+", date.today() - timedelta(days=365 * 25), 70, "5550001111"
    )
    assert donor_id > 0
    assert "Donor registered" in message
    assert donation.get_donor(donor_id).blood_type.value == "B+"


def test_register_rejects_duplicate_phone(donation):
    with pytest.raises(ValidationError):
        donation.register_donor(
            "Duplicate", "A+", date.today() - timedelta(days=365 * 30), 70, "1234567890"
        )


def test_eligibility_for_never_donated_donor_has_clear_message(donation):
    donor_id, _ = donation.register_donor(
        "First Timer",
        "B+",
        date.today() - timedelta(days=365 * 25),
        70,
        "5550002222",
    )

    result = donation.check_eligibility(donor_id)
    assert result["eligible"] is True
    assert result["message"] == "Eligible: no previous donation"


def test_delete_donor_is_refused_when_units_exist(donation):
    with pytest.raises(ValidationError):
        donation.delete_donor(1)


# --------------------------------------------------------------------------
# Stock board and expiry (R2/R8)
# --------------------------------------------------------------------------


def test_seed_stock_counts_match_the_demo(stock):
    assert stock.stock_by_type() == {
        "A+": 8,
        "A-": 2,
        "B+": 5,
        "B-": 0,
        "AB+": 3,
        "AB-": 0,
        "O+": 4,
        "O-": 3,
    }


def test_board_reports_low_stock_and_expiring_units(stock):
    board = stock.get_board()

    assert set(board["low_stock"]) == {"A-", "B+", "AB+", "O+", "O-", "B-", "AB-"}
    assert "U-028" in [unit.barcode for unit in board["expiring"]]
    assert board["warnings"]


def test_remove_expired_marks_only_past_units(stock, conn):
    from blood_bank.db import units_repo

    future = date.today() + timedelta(days=Rules.BLOOD_SHELF_LIFE_IN_DAYS + 1)
    available = len(units_repo.list_units(status="available", conn=conn))
    count, message = stock.remove_expired(today=future)
    assert count == available
    assert f"{available} expired unit(s) removed" in message
    assert all(value == 0 for value in stock.stock_by_type(today=future).values())


def test_export_stock_csv_writes_header_and_rows(stock, tmp_path):
    target = tmp_path / "exports" / "stock.csv"
    path, message = stock.export_csv(target)

    assert path == str(target)
    assert "Stock exported" in message
    lines = target.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].startswith("barcode,blood_type,donor_name")
    assert len(lines) == len(stock.valid_units()) + 1


def test_export_requests_csv_writes_header_and_rows(stock, matching, tmp_path):
    target = tmp_path / "exports" / "requests.csv"
    path, message = stock.export_requests_csv(target)

    assert path == str(target)
    assert "Requests exported" in message
    lines = target.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].startswith("id,hospital,blood_type,units,issued_count,remaining,status,urgent")
    assert len(lines) == len(matching.list_requests()) + 1


# --------------------------------------------------------------------------
# Requests, matching and partial issuing (R5/R6)
# --------------------------------------------------------------------------


def test_requests_are_ordered_urgent_first(matching):
    requests = matching.list_requests()
    assert requests[0].urgent is True
    assert requests[0].hospital == "General Hospital"


def test_suggest_and_issue_fulfils_a_pending_request(matching):
    suggestion = matching.suggest(1)
    assert len(suggestion["proposed_units"]) == 1
    assert suggestion["has_sufficient"] is True

    result = matching.issue(1)
    assert result["success"] is True
    assert result["issued_now"] == 1
    assert result["issued_count"] == 3
    assert result["status"] == RequestStatus.FULFILLED.value
    assert "Request #1 fulfilled" in result["message"]
    assert matching.get_request(1).is_complete is True


def test_partial_issue_keeps_request_pending(matching):
    request_id, _, warnings = matching.create_request("Nile Hospital", "O-", 5, True)
    assert warnings == ["Marked urgent"]

    suggestion = matching.suggest(request_id)
    assert len(suggestion["proposed_units"]) == 3
    assert suggestion["has_sufficient"] is False

    result = matching.issue(request_id)
    assert result["success"] is True
    assert result["issued_now"] == 3
    assert result["issued_count"] == 3
    assert result["remaining"] == 2
    assert result["status"] == RequestStatus.PENDING.value

    fresh = matching.get_request(request_id)
    assert fresh.is_pending is True
    assert any("Issued 3 of 5" in warning for warning in result["warnings"])


def test_issue_without_compatible_units_reports_failure(matching):
    matching.cancel(2)
    request_id, _, _ = matching.create_request("Empty Hospital", "O-", 1)

    # Drain the remaining O- stock through a matching request first.
    drain_id, _, _ = matching.create_request("Drain Hospital", "O-", 3)
    matching.issue(drain_id)

    result = matching.issue(request_id)
    assert result["success"] is False
    assert result["message"] == "No compatible units available"


def test_issue_reports_failure_when_selected_units_disappear(matching, monkeypatch):
    from blood_bank.services import matching_service

    # Simulate another operator taking the suggested units between the
    # suggestion and the issuing transaction.
    monkeypatch.setattr(
        matching_service.requests_repo,
        "issue_units",
        lambda *args, **kwargs: {"issued_now": 0, "issued_count": 2, "status": "pending"},
    )

    result = matching.issue(1)
    assert result["success"] is False
    assert result["message"] == "No compatible units available"
    assert matching.get_request(1).status == RequestStatus.PENDING


def test_cancel_only_allows_pending_requests(matching):
    request_id, _, _ = matching.create_request("Cancel Hospital", "A+", 1)
    message = matching.cancel(request_id)
    assert "cancelled" in message
    assert matching.get_request(request_id).status == RequestStatus.CANCELLED

    with pytest.raises(ValidationError):
        matching.cancel(request_id)


def test_create_request_validates_fields(matching):
    with pytest.raises(ValidationError):
        matching.create_request("", "A+", 1)
    with pytest.raises(ValidationError):
        matching.create_request("Hospital", "A+", 0)
    with pytest.raises(ValidationError):
        matching.create_request("Hospital", "Z+", 1)
