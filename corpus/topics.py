"""Keyword topic tags. Tags describe documents; nothing is filtered by topic yet."""

from __future__ import annotations

import re

TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "trade": (
        "trade", "trading", "export", "exports", "import", "imports", "tariff", "tariffs",
        "wto", "free trade", "customs", "trade deficit", "trade surplus", "supply chain",
    ),
    "energy": (
        "energy", "oil", "crude", "natural gas", "lng", "pipeline", "petroleum", "opec",
        "refinery", "electricity", "nuclear power", "coal", "renewable", "gasoline",
    ),
    "agriculture_food": (
        "agriculture", "agricultural", "food security", "grain", "wheat", "soybean",
        "soybeans", "farmers", "harvest", "fertilizer", "food prices",
    ),
    "economy": (
        "economy", "economic", "gdp", "growth", "inflation", "investment", "currency",
        "budget", "unemployment", "industry", "manufacturing", "recession",
    ),
    "finance": (
        "bank", "banks", "banking", "financial", "dollar", "yuan", "renminbi", "ruble",
        "rial", "interest rate", "bond", "bonds", "swift", "reserves", "debt",
    ),
    "sanctions": (
        "sanction", "sanctions", "embargo", "export controls", "blacklist", "restrictive measures",
        "unilateral coercive",
    ),
    "diplomacy": (
        "diplomatic", "diplomacy", "ambassador", "bilateral", "negotiation", "negotiations",
        "summit", "foreign minister", "talks", "cooperation", "partnership", "treaty",
    ),
    "security_military": (
        "military", "armed forces", "missile", "missiles", "troops", "defense", "defence",
        "war", "terrorism", "terrorist", "weapons", "security council", "nato",
    ),
    "nuclear_nonproliferation": (
        "nuclear weapons", "non-proliferation", "nonproliferation", "uranium", "enrichment",
        "iaea", "jcpoa", "npt", "denuclearization",
    ),
    "technology": (
        "technology", "technologies", "semiconductor", "semiconductors", "chips",
        "artificial intelligence", "5g", "cyber", "digital", "innovation",
    ),
    "climate_environment": (
        "climate", "climate change", "emissions", "carbon", "environment", "environmental",
        "paris agreement", "pollution",
    ),
    "human_rights": (
        "human rights", "democracy", "freedom of", "humanitarian", "refugees", "civilians",
    ),
}

_PATTERNS = {
    topic: re.compile(r"\b(" + "|".join(re.escape(k) for k in words) + r")\b", re.I)
    for topic, words in TOPIC_KEYWORDS.items()
}


def tag_topics(text: str, min_hits: int = 2) -> list[str]:
    """Topics with at least ``min_hits`` keyword matches, in vocabulary order."""
    return [topic for topic, pattern in _PATTERNS.items() if len(pattern.findall(text)) >= min_hits]
