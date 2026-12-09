"""
Writer: LifeLink Team

In-memory services used by the "Mock Services" toggle and UI smoke tests.

They deliberately expose the same UI-facing methods and return the same model
objects as the real services, so the UI never needs to know which mode is
active. The mock layer is a subset: for example, ``MockStockService`` does not
implement ``export_requests_csv`` because the UI does not call it.
"""

from datetime import date, timedelta
from typing import Any

from ..core import (
    ErrorMessage,
    InfoMessage,
    RequestStatus,
    Rules,
    ValidationError,
    WarningMessage,
    info_message,
    parse_date,
    warning_message,
)
from ..models import BloodUnit, Donor, Request
from ..services.compatibility import can_receive, compatible_donor_types

TODAY = date.today()


# ==========================================================================
# Repositories
# ==========================================================================


class MockDonorsRepo:
    """In-memory donor repository."""

    def __init__(self) -> None:
        self.donors: dict[int, Donor] = {
            1: Donor(
                id=1,
                name="Karim M",
                blood_type="O-",
                birth_date=TODAY - timedelta(days=41 * 365),
                weight_kg=75,
                phone="1234567890",
                last_donation=TODAY - timedelta(days=97),
            ),
            2: Donor(
                id=2,
                name="Ahmed S",
                blood_type="A+",
                birth_date=TODAY - timedelta(days=34 * 365),
                weight_kg=68,
                phone="0987654321",
                last_donation=TODAY - timedelta(days=30),
            ),
        }
        self._next_id = 3

    def get_donor(self, donor_id: int) -> Donor | None:
        return self.donors.get(int(donor_id))

    def list_donors(self) -> list[Donor]:
        return list(self.donors.values())

    def search_donors(self, text: str, blood_type: str | None = None) -> list[Donor]:
        text = str(text).lower()
        donors = [
            donor
            for donor in self.donors.values()
            if text in donor.name.lower() or text in donor.phone
        ]
        if blood_type:
            donors = [donor for donor in donors if donor.blood_type.value == str(blood_type)]
        return donors

    def add_donor(
        self,
        name: str,
        blood_type: str,
        birth_date: date | str,
        weight_kg: float,
        phone: str,
    ) -> int:
        Donor.validate_registration(name, blood_type, birth_date, weight_kg, phone)
        if any(donor.phone == str(phone).strip() for donor in self.donors.values()):
            raise ValidationError(ErrorMessage.PHONE_ALREADY_REGISTERED.value)

        donor_id = self._next_id
        self._next_id += 1
        self.donors[donor_id] = Donor(
            id=donor_id,
            name=name,
            blood_type=blood_type,
            birth_date=birth_date,
            weight_kg=weight_kg,
            phone=phone,
        )
        return donor_id

    def update_donor(
        self,
        donor_id: int,
        phone: str | None = None,
        weight_kg: float | None = None,
        birth_date: date | str | None = None,
    ) -> bool:
        donor = self.get_donor(donor_id)
        if donor is None:
            raise ValidationError(ErrorMessage.DONOR_NOT_FOUND.value)

        if phone is not None:
            if any(
                other.id != donor.id and other.phone == str(phone).strip()
                for other in self.donors.values()
            ):
                raise ValidationError(ErrorMessage.PHONE_ALREADY_REGISTERED.value)
            donor.phone = phone
        if weight_kg is not None:
            donor.weight_kg = weight_kg
            if donor.weight_kg < Rules.LESS_DONOR_WEIGHT_IN_KG:
                raise ValidationError(ErrorMessage.DONOR_NOT_ELIGIBLE.value)
        if birth_date is not None:
            donor.birth_date = birth_date
        return True

    def delete_donor(self, donor_id: int) -> bool:
        return self.donors.pop(int(donor_id), None) is not None

    def eligible_donors(self, today: date | str | None = None) -> list[Donor]:
        check_date = parse_date(today) if today else date.today()
        result = []
        for donor in self.donors.values():
            days = donor.days_since_last_donation(check_date)
            if days is None or days >= Rules.MINIMUM_TIME_INTERVAL_BETWEEN_DONATIONS_IN_DAYS:
                result.append(donor)
        return result


class MockUnitsRepo:
    """In-memory blood-unit repository."""

    def __init__(self) -> None:
        self.units: dict[int, BloodUnit] = {
            1: BloodUnit(
                id=1,
                barcode="U-001",
                donor_id=2,
                blood_type="A+",
                collected=TODAY - timedelta(days=2),
                expires=TODAY + timedelta(days=33),
                donor_name="Ahmed S",
            ),
            2: BloodUnit(
                id=2,
                barcode="U-002",
                donor_id=2,
                blood_type="A+",
                collected=TODAY - timedelta(days=5),
                expires=TODAY + timedelta(days=30),
                donor_name="Ahmed S",
            ),
            3: BloodUnit(
                id=3,
                barcode="U-003",
                donor_id=1,
                blood_type="O-",
                collected=TODAY - timedelta(days=10),
                expires=TODAY + timedelta(days=25),
                donor_name="Karim M",
            ),
            4: BloodUnit(
                id=4,
                barcode="U-004",
                donor_id=1,
                blood_type="O-",
                collected=TODAY - timedelta(days=15),
                expires=TODAY + timedelta(days=20),
                donor_name="Karim M",
            ),
        }
        self._next_id = 5

    def get_unit(self, unit_id: int) -> BloodUnit | None:
        return self.units.get(int(unit_id))

    def get_unit_by_barcode(self, barcode: str) -> BloodUnit | None:
        return next(
            (unit for unit in self.units.values() if unit.barcode == barcode),
            None,
        )

    def next_unit_number(self) -> int:
        return max(self.units, default=0) + 1

    def insert_unit(
        self,
        donor_id: int,
        blood_type: str,
        collected: date | str | None = None,
        expires: date | str | None = None,
        barcode: str | None = None,
        conn=None,
    ) -> int:
        del conn
        collected_date = parse_date(collected) if collected else date.today()
        expiry_date = (
            parse_date(expires)
            if expires
            else collected_date + timedelta(days=Rules.BLOOD_SHELF_LIFE_IN_DAYS)
        )
        if barcode is None:
            barcode = BloodUnit.make_barcode(self.next_unit_number())
        if self.get_unit_by_barcode(barcode):
            raise ValidationError(ErrorMessage.BARCODE_EXISTS.value)

        unit_id = self._next_id
        self._next_id += 1
        self.units[unit_id] = BloodUnit(
            id=unit_id,
            barcode=barcode,
            donor_id=donor_id,
            blood_type=blood_type,
            collected=collected_date,
            expires=expiry_date,
            donor_name=f"Donor {donor_id}",
        )
        return unit_id

    def valid_units(
        self,
        today: date | str | None = None,
        blood_type: str | None = None,
    ) -> list[BloodUnit]:
        check_date = parse_date(today) if today else date.today()
        units = [
            unit
            for unit in self.units.values()
            if unit.status.value == "available"
            and unit.expires >= check_date
            and (blood_type is None or unit.blood_type.value == str(blood_type))
        ]
        return sorted(units, key=lambda unit: (unit.collected, unit.id))

    def stock_by_type(self, today: date | str | None = None) -> dict[str, int]:
        from ..core import BLOOD_TYPE_VALUES

        check_date = parse_date(today) if today else date.today()
        result = {blood_type: 0 for blood_type in BLOOD_TYPE_VALUES}
        for unit in self.units.values():
            if unit.status.value == "available" and unit.expires >= check_date:
                result[unit.blood_type.value] += 1
        return result

    def expiring_soon(
        self,
        days: int = Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
        today: date | str | None = None,
    ) -> list[BloodUnit]:
        check_date = parse_date(today) if today else date.today()
        return [
            unit for unit in self.valid_units(check_date) if 0 <= unit.days_left(check_date) <= days
        ]

    def mark_expired(self, today: date | str | None = None) -> int:
        check_date = parse_date(today) if today else date.today()
        count = 0
        for unit in self.units.values():
            if unit.status.value == "available" and unit.expires < check_date:
                unit.status = "expired"
                count += 1
        return count

    def count_units(self, donor_id: int | None = None) -> int:
        if donor_id is None:
            return len(self.units)
        return sum(1 for unit in self.units.values() if unit.donor_id == donor_id)


class MockRequestsRepo:
    """In-memory request repository."""

    def __init__(self) -> None:
        self.requests: dict[int, Request] = {
            1: Request(
                id=1,
                hospital="General Hospital",
                blood_type="A+",
                units=2,
                urgent=False,
                created_at=TODAY,
            ),
            2: Request(
                id=2,
                hospital="City Hospital",
                blood_type="O-",
                units=1,
                urgent=True,
                created_at=TODAY,
            ),
        }
        self._next_id = 3

    def get_request(self, request_id: int) -> Request | None:
        return self.requests.get(int(request_id))

    def list_requests(self, status: str | None = None) -> list[Request]:
        requests = list(self.requests.values())
        if status:
            requests = [request for request in requests if request.status.value == str(status)]
        return sorted(
            requests,
            key=lambda request: (not request.urgent, request.created_at, request.id),
        )

    def create_request(
        self,
        hospital: str,
        blood_type: str,
        units: int,
        urgent: bool = False,
    ) -> int:
        errors = Request.validate_fields(hospital, blood_type, units)
        if errors:
            raise ValidationError("; ".join(errors))

        request_id = self._next_id
        self._next_id += 1
        self.requests[request_id] = Request(
            id=request_id,
            hospital=hospital,
            blood_type=blood_type,
            units=int(units),
            urgent=urgent,
        )
        return request_id

    def update_status(self, request_id: int, status: str) -> bool:
        request = self.get_request(request_id)
        if request is None:
            return False
        request.status = status
        return True

    def cancel_request(self, request_id: int) -> bool:
        return self.update_status(request_id, RequestStatus.CANCELLED)

    def issued_count(self, request_id: int) -> int:
        request = self.get_request(request_id)
        return request.issued_count if request else 0


# ==========================================================================
# Services
# ==========================================================================


class MockDonationService:
    """In-memory donation service."""

    def __init__(
        self,
        donors_repo: MockDonorsRepo | None = None,
        units_repo: MockUnitsRepo | None = None,
        requests_repo: MockRequestsRepo | None = None,
    ) -> None:
        self.donors_repo = donors_repo or MockDonorsRepo()
        self.units_repo = units_repo or MockUnitsRepo()
        self.requests_repo = requests_repo or MockRequestsRepo()

    def list_donors(self) -> list[Donor]:
        return self.donors_repo.list_donors()

    def search_donors(self, text: str, blood_type: str | None = None) -> list[Donor]:
        return self.donors_repo.search_donors(text, blood_type)

    def get_donor(self, donor_id: int) -> Donor:
        donor = self.donors_repo.get_donor(donor_id)
        if donor is None:
            raise ValidationError(ErrorMessage.DONOR_NOT_FOUND.value)
        return donor

    def register_donor(
        self,
        name: str,
        blood_type: str,
        birth_date: date | str,
        weight_kg: float,
        phone: str,
    ) -> tuple[int, str]:
        donor_id = self.donors_repo.add_donor(name, blood_type, birth_date, weight_kg, phone)
        return donor_id, info_message(InfoMessage.DONOR_REGISTERED, donor_id=donor_id)

    def update_donor(
        self,
        donor_id: int,
        phone: str | None = None,
        weight_kg: float | None = None,
        birth_date: date | str | None = None,
    ) -> None:
        self.donors_repo.update_donor(donor_id, phone, weight_kg, birth_date)

    def delete_donor(self, donor_id: int) -> None:
        donor = self.get_donor(donor_id)
        if self.units_repo.count_units(donor.id) > 0:
            raise ValidationError(ErrorMessage.DONOR_HAS_BLOOD_UNITS.value)
        self.donors_repo.delete_donor(donor_id)

    def eligible_donors(self, today: date | str | None = None) -> list[Donor]:
        return self.donors_repo.eligible_donors(today)

    def check_eligibility(
        self,
        donor_id: int,
        today: date | str | None = None,
    ) -> dict[str, Any]:
        check_date = parse_date(today) if today else date.today()
        donor = self.get_donor(donor_id)
        eligible, reasons = donor.check_can_donate(check_date)
        days_since = donor.days_since_last_donation(check_date)

        if eligible:
            message = (
                info_message(InfoMessage.ELIGIBLE_NO_PREVIOUS_DONATION)
                if days_since is None
                else info_message(InfoMessage.DONOR_ELIGIBILITY, days=days_since)
            )
        else:
            message = ", ".join(reasons)

        return {
            "eligible": eligible,
            "donor": donor,
            "days_since_last_donation": days_since,
            "last_donation": donor.last_donation,
            "reasons": reasons,
            "message": message,
        }

    def donate(
        self,
        donor_id: int,
        blood_type: str,
        today: date | str | None = None,
        barcode: str | None = None,
    ) -> dict[str, Any]:
        donation_date = parse_date(today) if today else date.today()
        if donation_date > date.today():
            raise ValidationError(ErrorMessage.DATE_IN_FUTURE.value)

        donor = self.get_donor(donor_id)
        if donor.blood_type.value != str(blood_type):
            raise ValidationError(ErrorMessage.BLOOD_TYPE_MISMATCH.value)

        eligibility = self.check_eligibility(donor_id, donation_date)
        if not eligibility["eligible"]:
            return {
                "eligible": False,
                "donor": donor,
                "days_since_last_donation": eligibility["days_since_last_donation"],
                "reasons": eligibility["reasons"],
                "message": ErrorMessage.DONOR_NOT_ELIGIBLE.value,
            }

        unit_id = self.units_repo.insert_unit(
            donor_id=donor.id,
            blood_type=donor.blood_type.value,
            collected=donation_date,
            barcode=barcode,
        )
        donor.last_donation = donation_date
        unit = self.units_repo.get_unit(unit_id)
        assert unit is not None

        warnings: list[str] = []
        stock = self.units_repo.stock_by_type(donation_date)
        count = stock.get(donor.blood_type.value, 0)
        if count <= Rules.LOW_STOCK_THRESHOLD:
            warnings.append(
                warning_message(
                    WarningMessage.CRITICAL_STOCK,
                    blood_type=donor.blood_type.value,
                    count=count,
                )
            )

        return {
            "eligible": True,
            "donor": donor,
            "unit_barcode": unit.barcode,
            "expires": unit.expires.isoformat(),
            "message": info_message(
                InfoMessage.DONATION_RECORDED,
                barcode=unit.barcode,
                expires=unit.expires.isoformat(),
            ),
            "warnings": warnings,
        }


class MockStockService:
    """In-memory stock service."""

    def __init__(self, units_repo: MockUnitsRepo | None = None) -> None:
        self.units_repo = units_repo or MockUnitsRepo()

    def valid_units(
        self,
        today: date | str | None = None,
        blood_type: str | None = None,
    ) -> list[BloodUnit]:
        return self.units_repo.valid_units(today, blood_type)

    def stock_by_type(self, today: date | str | None = None) -> dict[str, int]:
        return self.units_repo.stock_by_type(today)

    def low_stock_alerts(
        self,
        threshold: int = Rules.LOW_STOCK_THRESHOLD,
        today: date | str | None = None,
    ) -> dict[str, int]:
        return {
            blood_type: count
            for blood_type, count in self.stock_by_type(today).items()
            if count <= threshold
        }

    def expiry_warnings(
        self,
        days: int = Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
        today: date | str | None = None,
    ) -> list[BloodUnit]:
        return self.units_repo.expiring_soon(days, today)

    def get_board(self, today: date | str | None = None) -> dict[str, Any]:
        stock = self.stock_by_type(today)
        low_stock = self.low_stock_alerts(today=today)
        expiring = self.expiry_warnings(today=today)
        warnings = [
            warning_message(
                WarningMessage.CRITICAL_STOCK,
                blood_type=blood_type,
                count=count,
            )
            for blood_type, count in sorted(low_stock.items())
        ]
        if expiring:
            warnings.append(
                warning_message(
                    WarningMessage.UNITS_EXPIRING,
                    count=len(expiring),
                    days=Rules.EXPIRATION_WARNING_PERIOD_IN_DAYS,
                )
            )
        return {
            "stock": stock,
            "units": self.valid_units(today),
            "low_stock": low_stock,
            "expiring": expiring,
            "warnings": warnings,
        }

    def remove_expired(self, today: date | str | None = None) -> tuple[int, str]:
        count = self.units_repo.mark_expired(today)
        return count, info_message(InfoMessage.EXPIRED_UNITS_REMOVED, count=count)

    def export_csv(self, path=None, today: date | str | None = None) -> tuple[str, str]:
        import csv
        import os

        check_date = parse_date(today) if today else date.today()
        if path is None:
            os.makedirs("exports", exist_ok=True)
            path = f"exports/stock_{check_date.isoformat()}.csv"

        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(
                [
                    "barcode",
                    "blood_type",
                    "donor_name",
                    "collected",
                    "expires",
                    "days_left",
                    "status",
                ]
            )
            for unit in self.units_repo.valid_units(check_date):
                writer.writerow(
                    [
                        unit.barcode,
                        unit.blood_type.value,
                        unit.donor_name or "",
                        unit.collected.isoformat(),
                        unit.expires.isoformat(),
                        unit.days_left(check_date),
                        unit.status.value,
                    ]
                )
        return path, info_message(InfoMessage.STOCK_EXPORTED, path=path)


class MockMatchingService:
    """In-memory matching service."""

    def __init__(
        self,
        units_repo: MockUnitsRepo | None = None,
        requests_repo: MockRequestsRepo | None = None,
    ) -> None:
        self.units_repo = units_repo or MockUnitsRepo()
        self.requests_repo = requests_repo or MockRequestsRepo()

    @staticmethod
    def compatible_donor_types(recipient_type: str) -> list[str]:
        return compatible_donor_types(recipient_type)

    @staticmethod
    def can_receive(recipient: str, donor: str) -> bool:
        return can_receive(recipient, donor)

    def create_request(
        self,
        hospital: str,
        blood_type: str,
        units: int,
        urgent: bool = False,
    ) -> tuple[int, str, list[str]]:
        request_id = self.requests_repo.create_request(hospital, blood_type, units, urgent)
        warnings = [info_message(InfoMessage.MARKED_URGENT)] if urgent else []
        return (
            request_id,
            info_message(InfoMessage.REQUEST_CREATED, request_id=request_id),
            warnings,
        )

    def list_requests(self, status: str | None = None) -> list[Request]:
        return self.requests_repo.list_requests(status)

    def get_request(self, request_id: int) -> Request:
        request = self.requests_repo.get_request(request_id)
        if request is None:
            raise ValidationError(ErrorMessage.REQUEST_NOT_FOUND.value)
        return request

    def cancel(self, request_id: int) -> str:
        request = self.get_request(request_id)
        if not request.is_pending:
            raise ValidationError(ErrorMessage.REQUEST_NOT_PENDING.value)
        self.requests_repo.cancel_request(request_id)
        return info_message(InfoMessage.REQUEST_CANCELLED, request_id=request_id)

    def find_matches(
        self,
        blood_type: str,
        today: date | str | None = None,
    ) -> list[BloodUnit]:
        check_date = parse_date(today) if today else date.today()
        matches: list[BloodUnit] = []
        for compatible_type in compatible_donor_types(blood_type):
            matches.extend(self.units_repo.valid_units(check_date, compatible_type))
        return matches

    def suggest(
        self,
        request_id: int,
        today: date | str | None = None,
    ) -> dict[str, Any]:
        request = self.get_request(request_id)
        remaining = request.remaining
        proposed = self.find_matches(request.blood_type.value, today)[:remaining]

        notes: list[str] = []
        warnings: list[str] = []
        if len(proposed) < remaining:
            notes.append(
                info_message(
                    InfoMessage.ONLY_AVAILABLE,
                    available=len(proposed),
                    needed=remaining,
                )
            )
            warnings.append(
                warning_message(
                    WarningMessage.PARTIAL_ISSUE,
                    issued=len(proposed),
                    needed=remaining,
                )
            )

        seen: set[str] = set()
        for unit in proposed:
            if unit.blood_type.value == request.blood_type.value:
                continue
            if unit.blood_type.value in seen:
                continue
            seen.add(unit.blood_type.value)
            notes.append(
                info_message(
                    InfoMessage.COMPATIBLE_NOTE,
                    blood_type=unit.blood_type.value,
                )
            )

        return {
            "request": request,
            "proposed_units": proposed,
            "has_sufficient": len(proposed) >= remaining,
            "notes": notes,
            "warnings": warnings,
        }

    def issue(
        self,
        request_id: int,
        today: date | str | None = None,
    ) -> dict[str, Any]:
        request = self.get_request(request_id)
        if not request.is_pending:
            raise ValidationError(ErrorMessage.REQUEST_NOT_PENDING.value)

        suggestion = self.suggest(request_id, today)
        proposed: list[BloodUnit] = suggestion["proposed_units"]
        if not proposed:
            return {
                "success": False,
                "message": ErrorMessage.NO_COMPATIBLE_UNITS.value,
                "status": request.status.value,
                "issued_count": request.issued_count,
                "warnings": [],
            }

        issued_now = 0
        for unit in proposed:
            if unit.status.value != "available":
                continue
            unit.status = "issued"
            unit.request_id = request.id
            issued_now += 1

        request.issued_count += issued_now
        request.status = RequestStatus.FULFILLED if request.is_complete else RequestStatus.PENDING

        warnings: list[str] = []
        if request.is_pending:
            warnings.append(
                warning_message(
                    WarningMessage.PARTIAL_ISSUE,
                    issued=issued_now,
                    needed=request.units,
                )
            )

        stock = self.units_repo.stock_by_type(today)
        count = stock.get(request.blood_type.value, 0)
        if count <= Rules.LOW_STOCK_THRESHOLD:
            warnings.append(
                warning_message(
                    WarningMessage.CRITICAL_STOCK,
                    blood_type=request.blood_type.value,
                    count=count,
                )
            )

        return {
            "success": True,
            "message": (
                f"{info_message(InfoMessage.REQUEST_FULFILLED, request_id=request.id)}. "
                f"{info_message(InfoMessage.OLDEST_UNIT_ISSUED)}"
                if request.is_complete
                else info_message(InfoMessage.OLDEST_UNIT_ISSUED)
            ),
            "issued_now": issued_now,
            "issued_count": request.issued_count,
            "remaining": request.remaining,
            "status": request.status.value,
            "warnings": warnings,
        }
