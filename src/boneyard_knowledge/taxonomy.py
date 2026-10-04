# File Purpose: Provide deterministic, transparent multi-label theme classification.
# Primary Functions/Classes: THEME_TAXONOMY and classify_themes.
# Inputs/Outputs: Canonical visible text in; zero or more keyword-matched theme labels out.

from __future__ import annotations

import re


THEME_TAXONOMY: dict[str, tuple[str, ...]] = {
    "software_development": (
        "python",
        "javascript",
        "typescript",
        "code",
        "api",
        "debug",
        "test",
        "github",
        "repository",
        "cli",
    ),
    "apple_platforms": (
        "ios",
        "macos",
        "swift",
        "swiftui",
        "xcode",
        "app store",
        "testflight",
        "watchos",
    ),
    "accessibility_aac_slp": (
        "accessibility",
        "accessible",
        "wcag",
        "aac",
        "speech-language",
        "speech language",
        "slp",
        "voiceover",
        "assistive",
    ),
    "data_visualization": (
        "visualization",
        "visualisation",
        "chart",
        "d3",
        "canvas",
        "dashboard",
        "graph",
        "plot",
    ),
    "linguistics_writing": (
        "linguistic",
        "language",
        "grammar",
        "syntax",
        "corpus",
        "essay",
        "article",
        "newsletter",
        "write",
    ),
    "maker_hardware": (
        "raspberry pi",
        "arduino",
        "esp32",
        "sensor",
        "mqtt",
        "hardware",
        "gpio",
        "maker",
    ),
    "llm_workflows": (
        "language model",
        "llm",
        "claude",
        "openai",
        "prompt",
        "agent",
        "mcp",
        "ollama",
    ),
    "social_content": (
        "bluesky",
        "social media",
        "post",
        "thread",
        "linkedin",
        "substack",
    ),
    "travel": (
        "travel",
        "trip",
        "flight",
        "hotel",
        "restaurant",
        "airport",
        "itinerary",
    ),
    "administration": (
        "invoice",
        "form",
        "application",
        "renewal",
        "appointment",
        "schedule",
        "deadline",
    ),
}


def classify_themes(text: str) -> list[str]:
    lowered = text.casefold()
    labels: list[str] = []
    for label, keywords in THEME_TAXONOMY.items():
        if any(re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", lowered) for keyword in keywords):
            labels.append(label)
    return labels
