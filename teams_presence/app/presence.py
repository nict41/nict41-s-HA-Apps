"""Turn what the Teams web page shows into a status.

Teams web draws your own status on the profile picture at the top right
(the "me control"). Its accessible labels name the status in words, for
example "Your profile picture with status displayed as Busy". The page
script in PAGE_SCRIPT collects those labels; parse() maps them to a status.

Everything here is pure, so it is tested without a browser.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

AVAILABILITIES = [
    "Available",
    "Busy",
    "DoNotDisturb",
    "BeRightBack",
    "Away",
    "Offline",
    "Unknown",
]

# Most specific first: "In a call" must win over a plain "Busy" that may
# appear in the same label set, and "Appear offline" over "Offline".
_PHRASES: list[tuple[str, str, str]] = [
    # (phrase in the label, status shown, availability)
    ("presenting", "Presenting", "DoNotDisturb"),
    ("focusing", "Focusing", "DoNotDisturb"),
    ("do not disturb", "Do not disturb", "DoNotDisturb"),
    ("in a call", "In a call", "Busy"),
    ("on a call", "In a call", "Busy"),
    ("in a meeting", "In a meeting", "Busy"),
    ("in a conference call", "In a meeting", "Busy"),
    ("busy", "Busy", "Busy"),
    ("be right back", "Be right back", "BeRightBack"),
    ("out of office", "Out of office", "Away"),
    ("appear away", "Away", "Away"),
    ("away", "Away", "Away"),
    ("appear offline", "Offline", "Offline"),
    ("offline", "Offline", "Offline"),
    ("available", "Available", "Available"),
]

IN_CALL_STATUSES = {"In a call", "In a meeting", "Presenting"}

SIGN_IN_HOSTS = (
    "login.microsoftonline.com",
    "login.microsoft.com",
    "login.live.com",
    "login.windows.net",
    "device.login.microsoftonline.com",
    "autologon.microsoftazuread-sso.com",
)

# Runs inside the Teams page. Returns the page address, its title and every
# accessible label under the profile-picture control. If Teams renames that
# control, it falls back to presence badges in the top bar.
PAGE_SCRIPT = r"""
(() => {
  const out = {url: location.href, title: document.title, labels: [], source: ""};
  const roots = new Set();
  for (const s of ['[data-tid="me-control-avatar-trigger"]', '[data-tid*="me-control"]',
                   '[id*="me-control"]', '[data-tid*="meControl"]']) {
    document.querySelectorAll(s).forEach(e => roots.add(e));
  }
  out.source = roots.size ? "me-control" : "";
  if (!roots.size) {
    const top = document.querySelector('[role="banner"]') || document.querySelector('header');
    if (top) {
      top.querySelectorAll('[class*="PresenceBadge"], [class*="presence"], [data-tid*="presence"]')
        .forEach(e => roots.add(e));
      if (roots.size) out.source = "banner-badge";
    }
  }
  const seen = new Set();
  roots.forEach(r => {
    [r, ...r.querySelectorAll('[aria-label], [title]')].forEach(e => {
      for (const a of ['aria-label', 'title']) {
        const v = e.getAttribute(a);
        if (v && !seen.has(v)) { seen.add(v); out.labels.push(v); }
      }
    });
  });
  return out;
})()
"""


@dataclass(frozen=True)
class Presence:
    status: str  # what Teams shows, e.g. "In a call"
    availability: str  # one of AVAILABILITIES
    signed_in: bool | None  # None: cannot tell yet (page loading)
    out_of_office: bool = False

    @property
    def in_call(self) -> bool:
        return self.status in IN_CALL_STATUSES


UNKNOWN = Presence("Unknown", "Unknown", None)


def _normalise(label: str) -> str:
    text = label.lower().replace("-", " ").replace("_", " ")
    return re.sub(r"\s+", " ", text)


def _match(texts: list[str]) -> tuple[str, str] | None:
    for phrase, status, availability in _PHRASES:
        pattern = re.compile(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])")
        if any(pattern.search(text) for text in texts):
            return status, availability
    return None


# The profile button reads e.g. "Your profile, status Available, Out of office":
# the word after "status" is the status; what follows are notes about it.
_STATUS_SEGMENT = re.compile(r"(?<![a-z])status (?:displayed as |is )?([^,.;]+)")


def parse_labels(labels: list[str]) -> tuple[str, str] | None:
    """(status, availability) from the labels, or None when none names one."""
    texts = [_normalise(label) for label in labels if label]
    for text in texts:
        segment = _STATUS_SEGMENT.search(text)
        if segment:
            found = _match([segment.group(1)])
            if found:
                return found
    return _match(texts)


def is_out_of_office(labels: list[str]) -> bool:
    """Teams adds "Out of office" next to the status when automatic replies are on."""
    return any("out of office" in _normalise(label) for label in labels if label)


def is_sign_in_page(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in SIGN_IN_HOSTS)


def is_teams_page(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in ("teams.microsoft.com", "teams.cloud.microsoft", "teams.live.com")


def parse_page(page: dict | None) -> Presence:
    """Presence from PAGE_SCRIPT's result."""
    if not page:
        return UNKNOWN
    url = page.get("url") or ""
    if is_sign_in_page(url):
        return Presence("Signed out", "Unknown", False)
    if not is_teams_page(url):
        return UNKNOWN
    found = parse_labels(page.get("labels") or [])
    if found is None:
        return UNKNOWN
    status, availability = found
    return Presence(status, availability, True, is_out_of_office(page.get("labels") or []))
