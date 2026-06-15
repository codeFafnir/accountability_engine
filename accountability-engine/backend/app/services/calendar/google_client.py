from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

from app.config import settings


SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]


@dataclass(frozen=True)
class CalendarEventDTO:
    external_id: str
    title: str
    starts_at: datetime
    ends_at: datetime
    attendee_emails: list[str]
    is_all_day: bool


MOCK_EVENTS = [
    CalendarEventDTO(
        external_id="mock-event-1",
        title="Sprint planning",
        starts_at=datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc),
        ends_at=datetime(2026, 5, 20, 11, 0, tzinfo=timezone.utc),
        attendee_emails=["jake@example.com", "priya@example.com"],
        is_all_day=False,
    ),
]


def oauth_flow(state: str | None = None) -> Flow:
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.google_redirect_uri],
        }
    }
    flow = Flow.from_client_config(client_config, scopes=SCOPES, state=state)
    flow.redirect_uri = settings.google_redirect_uri
    return flow


def get_authorization_url(state: str | None = None) -> str:
    if not settings.google_client_id or not settings.google_client_secret:
        return "http://localhost:8000/api/v1/oauth/google/mock"
    flow = oauth_flow(state)
    url, _ = flow.authorization_url(access_type="offline", prompt="consent")
    return url


def exchange_code(code: str) -> str:
    if not settings.google_client_id:
        return "mock-refresh-token"
    flow = oauth_flow()
    flow.fetch_token(code=code)
    credentials = flow.credentials
    return credentials.refresh_token or ""


def fetch_events(refresh_token: str | None, time_min: datetime, time_max: datetime) -> list[CalendarEventDTO]:
    if not refresh_token or not settings.google_client_id:
        return [
            e
            for e in MOCK_EVENTS
            if time_min <= e.starts_at <= time_max or time_min <= e.ends_at <= time_max
        ]

    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=SCOPES,
    )
    service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
    events_result = (
        service.events()
        .list(
            calendarId="primary",
            timeMin=time_min.isoformat(),
            timeMax=time_max.isoformat(),
            singleEvents=True,
            orderBy="startTime",
        )
        .execute()
    )
    events: list[CalendarEventDTO] = []
    for item in events_result.get("items", []):
        start = item.get("start", {})
        end = item.get("end", {})
        is_all_day = "date" in start
        if is_all_day:
            starts_at = datetime.fromisoformat(start["date"]).replace(tzinfo=timezone.utc)
            ends_at = datetime.fromisoformat(end["date"]).replace(tzinfo=timezone.utc)
        else:
            starts_at = datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00"))
            ends_at = datetime.fromisoformat(end["dateTime"].replace("Z", "+00:00"))
        attendees = [a.get("email") for a in item.get("attendees", []) if a.get("email")]
        events.append(
            CalendarEventDTO(
                external_id=item["id"],
                title=item.get("summary", "Untitled"),
                starts_at=starts_at,
                ends_at=ends_at,
                attendee_emails=attendees,
                is_all_day=is_all_day,
            )
        )
    return events
