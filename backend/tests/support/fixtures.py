"""Provisional canonical-aligned fixtures (PRE-D1-0) for Developer 2 mock & UI tests.

All actors, sources, IDs, and observations are strictly synthetic.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from tests.support.provisional_contracts import CONTRACT_VERSION

MOCK_CSRF_TOKEN = "mock-csrf-token-jalrelay-d2"
MOCK_SESSION_COOKIE = "jalrelay_mock_session"

SEED_ACTORS: list[dict[str, Any]] = [
    {"actor_id": "vol_ananya", "role": "volunteer", "display_name": "Ananya (Sample Volunteer 1)"},
    {
        "actor_id": "vol_karthik",
        "role": "volunteer",
        "display_name": "Karthik (Sample Volunteer 2)",
    },
    {
        "actor_id": "coord_meera",
        "role": "coordinator",
        "display_name": "Meera (Sample Coordinator)",
    },
]

SEED_SOURCES: list[dict[str, Any]] = [
    {
        "source_id": "src_school_kitchen",
        "display_name": "School Kitchen Tap",
        "display_names": {
            "en": "School Kitchen Tap",
            "ta": "பள்ளி சமையலறை குழாய்",
            "tanglish": "School Kitchen Tap",
        },
        "aliases": ["school tap", "kitchen tap", "பள்ளிக்கூட குழாய்", "பள்ளி சமையலறை குழாய்"],
    },
    {
        "source_id": "src_school_entrance",
        "display_name": "School Entrance Tap",
        "display_names": {
            "en": "School Entrance Tap",
            "ta": "பள்ளி நுழைவாயில் குழாய்",
            "tanglish": "School Entrance Tap",
        },
        "aliases": ["school tap", "entrance tap", "பள்ளிக்கூட குழாய்", "பள்ளி நுழைவாயில் குழாய்"],
    },
    {
        "source_id": "src_panchayat_well",
        "display_name": "Panchayat Open Well",
        "display_names": {
            "en": "Panchayat Open Well",
            "ta": "பஞ்சாயத்து திறந்த கிணறு",
            "tanglish": "Panchayat Open Well",
        },
        "aliases": ["panchayat well", "open well", "பஞ்சாயத்து திறந்த கிணறு"],
    },
    {
        "source_id": "src_temple_bore",
        "display_name": "Temple Road Borewell",
        "display_names": {
            "en": "Temple Road Borewell",
            "ta": "கோவில் தெரு போர்வெல்",
            "tanglish": "Temple Road Borewell",
        },
        "aliases": ["temple borewell", "borewell", "கோவில் தெரு போர்வெல்"],
    },
    {
        "source_id": "src_east_tank",
        "display_name": "East Street Overhead Tank",
        "display_names": {
            "en": "East Street Overhead Tank",
            "ta": "கிழக்கு தெரு மேல்நிலை தொட்டி",
            "tanglish": "East Street Overhead Tank",
        },
        "aliases": ["overhead tank", "east tank", "கிழக்கு தெரு மேல்நிலை தொட்டி"],
    },
]


def envelope(data: Any, request_id: str) -> dict[str, Any]:
    return {"data": data, "request_id": request_id, "contract_version": CONTRACT_VERSION}


def error_envelope(
    code: str,
    message: str,
    request_id: str,
    *,
    field_errors: dict[str, str] | None = None,
    retryable: bool = False,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "field_errors": field_errors or {},
            "retryable": retryable,
        },
        "request_id": request_id,
        "contract_version": CONTRACT_VERSION,
    }


def initial_reports() -> dict[str, dict[str, Any]]:
    """Return seeded synthetic reports covering all four lifecycle states and leading-zero IDs."""
    r1_event = {
        "event_id": "evt-0001-submitted",
        "actor_id": "vol_ananya",
        "actor_name": "Ananya (Sample Volunteer 1)",
        "action": "submit",
        "occurred_at": "2026-11-28T03:45:00Z",
        "previous_state": "draft",
        "new_state": "submitted",
        "reason": None,
        "submission_round": 1,
    }
    r2_event = {
        "event_id": "evt-0002-needs-info",
        "actor_id": "coord_meera",
        "actor_name": "Meera (Sample Coordinator)",
        "action": "request_information",
        "occurred_at": "2026-11-28T04:20:00Z",
        "previous_state": "submitted",
        "new_state": "needs_information",
        "reason": "Clarify whether vial blackened or stayed unclear after daylight check.",
        "submission_round": 1,
    }
    r3_event = {
        "event_id": "evt-0003-accepted",
        "actor_id": "coord_meera",
        "actor_name": "Meera (Sample Coordinator)",
        "action": "accept",
        "occurred_at": "2026-11-28T05:10:00Z",
        "previous_state": "submitted",
        "new_state": "accepted",
        "reason": None,
        "submission_round": 1,
    }
    return deepcopy(
        {
            "rep-0072-draft": {
                "report_id": "rep-0072-draft",
                "owner_id": "vol_ananya",
                "coordinator_id": None,
                "version": 1,
                "state": "draft",
                "fields": {
                    "source_id": None,
                    "sample_id": "0072",
                    "test_type": "h2s_observation",
                    "collected_at": "2026-11-27T01:30:00Z",
                    "observed_at": None,
                    "appearance": "blackened",
                },
                "missing_fields": ["source_id", "observed_at"],
                "submission_round": 0,
                "created_at": "2026-11-28T02:00:00Z",
                "updated_at": "2026-11-28T02:05:00Z",
                "latest_event": None,
                "events": [],
            },
            "rep-0072-submitted": {
                "report_id": "rep-0072-submitted",
                "owner_id": "vol_ananya",
                "coordinator_id": "coord_meera",
                "version": 2,
                "state": "submitted",
                "fields": {
                    "source_id": "src_school_entrance",
                    "sample_id": "0072",
                    "test_type": "h2s_observation",
                    "collected_at": "2026-11-27T01:30:00Z",
                    "observed_at": "2026-11-28T02:30:00Z",
                    "appearance": "blackened",
                },
                "missing_fields": [],
                "submission_round": 1,
                "created_at": "2026-11-28T02:30:00Z",
                "updated_at": "2026-11-28T03:45:00Z",
                "latest_event": r1_event,
                "events": [r1_event],
            },
            "rep-0041-needs-info": {
                "report_id": "rep-0041-needs-info",
                "owner_id": "vol_ananya",
                "coordinator_id": "coord_meera",
                "version": 3,
                "state": "needs_information",
                "fields": {
                    "source_id": "src_panchayat_well",
                    "sample_id": "0041",
                    "test_type": "h2s_observation",
                    "collected_at": "2026-11-27T02:00:00Z",
                    "observed_at": "2026-11-28T03:00:00Z",
                    "appearance": "unchanged",
                },
                "missing_fields": [],
                "submission_round": 1,
                "created_at": "2026-11-28T03:10:00Z",
                "updated_at": "2026-11-28T04:20:00Z",
                "latest_event": r2_event,
                "events": [r2_event],
            },
            "rep-0105-accepted": {
                "report_id": "rep-0105-accepted",
                "owner_id": "vol_karthik",
                "coordinator_id": "coord_meera",
                "version": 2,
                "state": "accepted",
                "fields": {
                    "source_id": "src_school_kitchen",
                    "sample_id": "0105",
                    "test_type": "h2s_observation",
                    "collected_at": "2026-11-27T02:30:00Z",
                    "observed_at": "2026-11-28T02:45:00Z",
                    "appearance": "unchanged",
                },
                "missing_fields": [],
                "submission_round": 1,
                "created_at": "2026-11-28T03:00:00Z",
                "updated_at": "2026-11-28T05:10:00Z",
                "latest_event": r3_event,
                "events": [r3_event],
            },
        }
    )
