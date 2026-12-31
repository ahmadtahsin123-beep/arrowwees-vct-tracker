from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .config import CONFIG_DIR


def normalise(value: str | None) -> str:
    text = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode("ascii")
    text = text.lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


@dataclass(frozen=True)
class Classification:
    approved: bool
    region: str
    taxonomy: str
    reason: str


_STAGE_LABEL_RE = re.compile(
    r"^(knockouts?|groups?|group [a-z0-9]+|round \d+|playoffs?|regular season|"
    r"qualifiers?|regional qualifier|regional finals?|stage \d+|bracket|"
    r"upper bracket|lower bracket|finals?|swiss|group stage)$",
    re.IGNORECASE,
)


class CompetitionFilter:
    """Classify VALORANT competitions from GRID Central Data.

    By default every VALORANT series that GRID returns is accepted (all tiers,
    qualifiers, Game Changers, Challengers and major VCT events) because GRID
    Open Access already limits what is available. The rules add a type
    (taxonomy) and a region for display and grouping. Admins can still block
    events with the blocklist, or set include_all_valorant=false in
    config/competitions.json to return to the old major-VCT-only mode.
    """

    def __init__(self, data: dict[str, Any] | None = None, path: Path | None = None):
        if data is None:
            path = path or (CONFIG_DIR / "competitions.json")
            with path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        self.data = data
        self.include_all_valorant = bool(data.get("include_all_valorant", False))
        self.title_patterns = tuple(data.get("title_match", ["VALORANT"]))
        self.include_patterns = tuple(re.compile(p, re.IGNORECASE) for p in data.get("include_patterns", []))
        self.phase_patterns = tuple(re.compile(p, re.IGNORECASE) for p in data.get("phase_patterns", []))
        self.exclude_patterns = tuple(re.compile(p, re.IGNORECASE) for p in data.get("exclude_patterns", []))
        self.region_words = {
            region: tuple(normalise(word) for word in words)
            for region, words in (data.get("regions") or {}).items()
        }

    def classify(
        self,
        tournament_name: str,
        title_name: str | None = "VALORANT",
        *,
        extra_allow: Iterable[str] = (),
        extra_block: Iterable[str] = (),
        region_hint: str | None = None,
    ) -> Classification:
        name_raw = tournament_name or ""
        name = normalise(name_raw)
        title = normalise(title_name)
        allows = {normalise(x) for x in extra_allow if normalise(x)}
        blocks = {normalise(x) for x in extra_block if normalise(x)}
        config_allow = {normalise(x) for x in self.data.get("allowlist_events", [])}
        config_block = {normalise(x) for x in self.data.get("blocklist_events", [])}
        all_allow = allows | config_allow
        all_block = blocks | config_block

        if title_name and not any(normalise(p) in title for p in self.title_patterns):
            return Classification(False, "", "", f"Not a VALORANT series (title: {title_name})")

        if any(token in name for token in all_block):
            return Classification(False, "", "", "Explicitly blocked tournament")
        if name in all_allow:
            region = self._region(name, region_hint, name)
            return Classification(True, region, self._taxonomy(name), "Explicitly allowed tournament")

        if not self.include_all_valorant:
            for pattern in self.exclude_patterns:
                if pattern.search(name):
                    return Classification(False, "", "", f"Excluded pattern: {pattern.pattern}")
            official = any(p.search(name) for p in self.include_patterns)
            phase = any(p.search(name) for p in self.phase_patterns)
            if not (official and phase):
                return Classification(False, "", "", "Not an official major VCT competition")

        region = self._region(name, region_hint, name)
        reason = "All VALORANT competitions" if self.include_all_valorant else "Approved VCT competition"
        return Classification(True, region, self._taxonomy(name), reason)

    MAJOR_TAXONOMIES = frozenset({"Kickoff", "Stage 1", "Stage 2", "Cup 1", "Cup 2", "Masters", "Champions", "VCT"})

    def is_major(self, taxonomy: str, tournament_name: str = "") -> bool:
        """True for events shown in the public live feed and reminders.

        Lower-tier events (Challengers, Game Changers, qualifiers, Premier,
        Collegiate, Other) are still stored and searchable in history, but do
        not post cards or reminders to the live channel.
        """
        return str(taxonomy or "") in self.MAJOR_TAXONOMIES

    def _region(self, name: str, hint: str | None, tournament_name: str) -> str:
        if hint:
            for region, words in self.region_words.items():
                if normalise(hint) in words or normalise(hint) == normalise(region):
                    return region
        for region, words in self.region_words.items():
            for word in words:
                if not word:
                    continue
                if re.search(rf"(^| ){re.escape(word)}($| )", name):
                    # "cn" alone is meaningful for VCT CN; avoid matching inside words.
                    if region == "International" and word in {"global", "world"}:
                        continue
                    return region
        if re.search(r"\b(masters|champions)\b", name):
            return "International"
        return "Unknown"

    def _taxonomy(self, name: str) -> str:
        # Qualifiers and other tiers are checked before VCT phases so that
        # "VCT Pacific Kickoff Qualifier" is shown as a Qualifier, not Kickoff.
        if re.search(r"\bqualifiers?\b|\blcq\b|\bopens?\b|\bopen qualifier\b", name):
            return "Qualifier"
        if re.search(r"\bchallengers?\b", name):
            return "Challengers"
        if re.search(r"\bgame changers\b", name):
            return "Game Changers"
        if re.search(r"\bpremier\b", name):
            return "Premier"
        if re.search(r"\bcollegiate\b|\bhigh school\b", name):
            return "Collegiate"
        # "Valorant Champions Tour ... Kickoff" contains "Champions" as the
        # circuit name, not as the Champions event. Check specific phases first.
        if re.search(r"\bkickoff\b", name):
            return "Kickoff"
        if re.search(r"\bcup\s*1\b", name):
            return "Cup 1"
        if re.search(r"\bcup\s*2\b", name):
            return "Cup 2"
        if re.search(r"\bstage\s*1\b", name):
            return "Stage 1"
        if re.search(r"\bstage\s*2\b", name):
            return "Stage 2"
        if re.search(r"\bmasters\b", name):
            return "Masters"
        if re.search(r"\bchampions\b(?!\s+tour)", name):
            return "Champions"
        if re.search(r"\bvct\b", name):
            return "VCT"
        return "Other"


def clean_event_name(name: str | None, shortened: str | None = None) -> str:
    full = (name or "").strip()
    short = (shortened or "").strip()
    # GRID stage tournaments use generic short names like "Knockouts" and
    # append the stage in parentheses to the full name. Do not use those as
    # the event name.
    stage_short = bool(short and _STAGE_LABEL_RE.match(short))
    short_in_parens = bool(short and full and f"({short}".lower() in full.lower())
    raw = full if (full and (stage_short or short_in_parens)) else (short or full or "VALORANT Event")
    raw = re.sub(r"\s*\([^)]*\)\s*$", "", raw).strip()
    raw = re.sub(r"(?i)^VALORANT Champions Tour\s*\d{4}\s*[:\-–—]?\s*", "", raw)
    return raw.strip() or "VALORANT Event"
