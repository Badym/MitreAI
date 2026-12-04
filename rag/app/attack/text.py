import re

CITATION = re.compile(r"\s*\(Citation:[^)]*\)")
MARKDOWN_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
SPACES = re.compile(r"[ \t]+")
BLANK_LINES = re.compile(r"\n\s*\n+")


def clean_text(text: str | None) -> str:
    """Usuwa znaczniki cytowań i linki Markdown, zostawia akapity.

    "[Sandworm Team](https://attack.mitre.org/groups/G0034) used X. (Citation: Y)"
    -> "Sandworm Team used X."
    """
    if not text:
        return ""
    text = CITATION.sub("", text)
    text = MARKDOWN_LINK.sub(r"\1", text)
    text = SPACES.sub(" ", text)
    text = BLANK_LINES.sub("\n\n", text)
    return "\n".join(line.strip() for line in text.strip().splitlines())
