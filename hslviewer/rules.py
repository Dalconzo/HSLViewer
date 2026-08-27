from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Literal, Pattern


@dataclass(frozen=True, init=False)
class CategoryRule:
    """A deterministic, ordered line-classification rule.

    Applications can pass their own ordered sequence of ``CategoryRule``
    instances to :func:`hslviewer.blocks.classify_line` and
    :func:`hslviewer.blocks.classify_lines`.
    """

    name: str
    pattern: Pattern[str] = field(repr=False)
    fg: str
    font_kind: Literal["bold", "italic"] | None
    italic: bool
    tag: str

    def __init__(
        self,
        name: str,
        pattern: str,
        fg: str,
        font_kind: Literal["bold", "italic"] | None = None,
        italic: bool = False,
    ) -> None:
        if not name.strip():
            raise ValueError("category rule name cannot be blank")
        if not pattern:
            raise ValueError("category rule pattern cannot be blank")
        object.__setattr__(self, "name", name)
        object.__setattr__(
            self,
            "pattern",
            re.compile(pattern, re.IGNORECASE | re.MULTILINE),
        )
        object.__setattr__(self, "fg", fg)
        object.__setattr__(self, "font_kind", font_kind)
        object.__setattr__(self, "italic", italic)
        object.__setattr__(
            self,
            "tag",
            "tag_" + re.sub(r"[^a-zA-Z0-9_]+", "_", name),
        )


# Broad patterns
PIPETTING_PATTERN = r"\b(?:Aspirate|Dispense|Tip\s*Pick\s*Up|Tip\s*Eject)\b"
GRIPPER_PATTERN = r"\bCO-RE\s*Grip\b"
HSL_PATTERN = r"\bHSLHamHeaterShakerLib\b"
USER_TRACE = r"USER : Trace"
CRITICAL = r"\b(Abort|ERROR|Error|WARNING|Warning)\b"
SYSTEM_OTHER = (
    r"^\s*(SYSTEM\s*:|Microlab.? STAR\s*:\s*Initialize|Move Auto Load|Firmware Command|"
    r"Transport|Initialize|Driver|Method\s+start|Method\s+end)"
)


# Default colors (mirroring the existing DARK theme values to avoid coupling)
_COLOR_DANGER = "#ff6b6b"
_COLOR_MUTED = "#8b949e"


CATEGORY_RULES = [
    CategoryRule("Critical", CRITICAL, fg=_COLOR_DANGER, font_kind="bold"),
    CategoryRule("USER Trace", USER_TRACE, fg="#7ee787"),
    CategoryRule("Pipetting", PIPETTING_PATTERN, fg="#58a6ff"),
    CategoryRule("CO-RE Gripper", GRIPPER_PATTERN, fg="#ffb86c"),
    CategoryRule("Heater/Shaker (HSL)", HSL_PATTERN, fg="#c678dd"),
    CategoryRule("System/Other", SYSTEM_OTHER, fg=_COLOR_MUTED, font_kind="italic"),
]
