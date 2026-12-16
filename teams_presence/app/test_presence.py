import pytest

from presence import Presence, parse_call, parse_labels, parse_page, is_sign_in_page


@pytest.mark.parametrize(
    "labels, expected",
    [
        (["Your profile picture with status displayed as Available."], ("Available", "Available")),
        (["Your profile, status Busy"], ("Busy", "Busy")),
        (["Busy", "In a call"], ("In a call", "Busy")),
        (["Profile picture", "In a meeting"], ("In a meeting", "Busy")),
        (["Presenting"], ("Presenting", "DoNotDisturb")),
        (["do-not-disturb"], ("Do not disturb", "DoNotDisturb")),
        (["Do not disturb"], ("Do not disturb", "DoNotDisturb")),
        (["Be right back"], ("Be right back", "BeRightBack")),
        (["Appear away"], ("Away", "Away")),
        (["away"], ("Away", "Away")),
        (["Appear offline"], ("Offline", "Offline")),
        (["Out of office"], ("Out of office", "Away")),
        (["out-of-office"], ("Out of office", "Away")),
        (["Focusing"], ("Focusing", "DoNotDisturb")),
    ],
)
def test_parse_labels(labels, expected):
    assert parse_labels(labels) == expected


def test_status_segment_wins_over_notes():
    # Real Teams labels (Dec 2026): Available with automatic replies on.
    labels = ["Your profile, status Available, Out of office ", "Profile picture of A Person.", "available"]
    assert parse_labels(labels) == ("Available", "Available")
    p = parse_page({"url": "https://teams.microsoft.com/v2/", "labels": labels})
    assert p.status == "Available" and p.out_of_office
    labels = ["Your profile, status Busy, Out of office", "busy"]
    assert parse_labels(labels) == ("Busy", "Busy")
    labels = ["Your profile, status In a call", "busy"]
    assert parse_labels(labels) == ("In a call", "Busy")
    p = parse_page({"url": "https://teams.microsoft.com/v2/", "labels": ["Your profile, status Away", "away"]})
    assert not p.out_of_office


def test_parse_labels_whole_words_only():
    # "Unavailable" must not read as "Available"; a name must not read as a status.
    assert parse_labels(["Unavailable"]) is None
    assert parse_labels(["Profile picture of Jo Awayson"]) is None
    assert parse_labels([]) is None


def test_sign_in_page():
    assert is_sign_in_page("https://login.microsoftonline.com/common/oauth2/v2.0/authorize?x=1")
    assert not is_sign_in_page("https://teams.microsoft.com/v2/")
    assert not is_sign_in_page("https://evil.example/login.microsoftonline.com")


def test_parse_page():
    signed_out = parse_page({"url": "https://login.microsoftonline.com/x", "labels": []})
    assert signed_out == Presence("Signed out", "Unknown", False)
    assert not signed_out.in_call

    busy = parse_page({"url": "https://teams.microsoft.com/v2/", "labels": ["In a call"]})
    assert busy == Presence("In a call", "Busy", True)
    assert busy.in_call

    loading = parse_page({"url": "https://teams.microsoft.com/v2/", "labels": []})
    assert loading.signed_in is None

    assert parse_page(None).status == "Unknown"
    assert parse_page({"url": "about:blank", "labels": ["Available"]}).signed_in is None


@pytest.mark.parametrize(
    "strings, expected",
    [
        (["Incoming call from Jo Smith", "Accept with video", "Accept with audio", "Decline call"], (True, "Jo Smith")),
        (["Incoming video call from: Sam Lee"], (True, "Sam Lee")),
        (["Jo Smith is calling you", "Accept", "Decline"], (True, "Jo Smith")),
        (["Incoming call", "Jo Smith", "Accept", "Decline"], (True, "Jo Smith")),
        (["Incoming call", "Accept", "Decline"], (True, "")),
        # Shape of a real Teams toast for an unsaved number (fictional number).
        (
            ["Microsoft Teams", "More options", "Dismiss notification", "External unfamiliar",
             "+44 7700 900123", "+447700900123", "Accept with audio", "Decline call"],
            (True, "+44 7700 900123"),
        ),
        (["Microsoft Teams", "More options", "Jo Smith", "Accept", "Decline"], (True, "Jo Smith")),
    ],
)
def test_parse_call(strings, expected):
    assert parse_call({"found": True, "strings": strings}) == expected


def test_parse_call_not_ringing():
    assert parse_call(None) == (False, "")
    assert parse_call({"found": False, "strings": ["Incoming call from Jo"]}) == (False, "")


def test_ringing_needs_signed_in_teams_page():
    call = {"found": True, "strings": ["Incoming call from Jo Smith"]}
    p = parse_page({"url": "https://teams.cloud.microsoft/", "labels": ["Your profile, status Available"], "call": call})
    assert p.ringing and p.caller == "Jo Smith" and p.status == "Available"
    assert not parse_page({"url": "https://login.microsoftonline.com/x", "labels": [], "call": call}).ringing
