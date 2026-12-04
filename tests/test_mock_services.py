"""
Writer: LifeLink Team

Parity tests for the in-memory mock services used by the UI toggle.
"""

from datetime import date

from blood_bank.ui.mock_services import (
    MockDonationService,
    MockMatchingService,
    MockStockService,
)


def build_services():
    """Create one shared set of mock repositories, as the UI does."""
    donation = MockDonationService()
    stock = MockStockService(donation.units_repo)
    matching = MockMatchingService(donation.units_repo, donation.requests_repo)
    return donation, stock, matching


def test_mock_dataset_counts():
    donation, stock, matching = build_services()

    assert len(donation.list_donors()) == 2
    assert stock.stock_by_type() == {
        "A+": 2,
        "A-": 0,
        "B+": 0,
        "B-": 0,
        "AB+": 0,
        "AB-": 0,
        "O+": 0,
        "O-": 2,
    }
    assert len(matching.list_requests()) == 2


def test_mock_eligibility_uses_the_same_rules():
    donation, _, _ = build_services()

    assert donation.check_eligibility(1)["eligible"] is True
    assert donation.check_eligibility(2)["eligible"] is False


def test_mock_donation_and_partial_issue_share_state():
    donation, stock, matching = build_services()

    result = donation.donate(1, "O-")
    assert result["eligible"] is True
    assert result["unit_barcode"] == "U-005"
    assert stock.stock_by_type()["O-"] == 3

    request_id, _, warnings = matching.create_request("Mock Hospital", "O-", 5, True)
    assert warnings == ["Marked urgent"]

    outcome = matching.issue(request_id)
    assert outcome["success"] is True
    assert outcome["issued_now"] == 3
    assert outcome["remaining"] == 2
    assert outcome["status"] == "pending"


def test_mock_export_csv_writes_rows(tmp_path):
    _, stock, _ = build_services()

    target = tmp_path / "mock_stock.csv"
    path, message = stock.export_csv(str(target))

    assert path == str(target)
    assert "Stock exported" in message
    assert len(target.read_text(encoding="utf-8-sig").splitlines()) == 5


def test_mock_expiry_cleanup_marks_nothing_for_today():
    _, stock, _ = build_services()

    count, message = stock.remove_expired(today=date.today())
    assert count == 0
    assert "0 expired unit(s) removed" in message
