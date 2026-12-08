"""The one player's settings (Session A3; docs/rules/UI_CONTRACT.md §1, audit 02 §5.2). Pure: no DB access.

The server derives what the player shows from the attempt and its assessment, so the client never infers exam rules
from a placement or a preset. Modes:

- `exam`: an ORT preset (`ort_main`, `ort_subject`). Fixed (AGENTS.md rule 9): the deadline timer, section header,
  flag, question map, review page, hotkeys, no feedback; a contract test pins it.
- `practice`: a practice set (`is_practice`): «Проверить» under the question, no flag.
- `diagnostic`: a diagnostic block (`placement = diagnostic`): no timer, the block header, no flag, no question map, no
  review page; the block ends in the block-end sheet (`end = diagnostic_next`).
- `test`: everything else (tests, module reviews, lesson checks over the inline limit): the timer only when set.

Only chrome: timers, section order and forward-only stay enforced by the engine (`deadline_at`, `close_section`)."""
from __future__ import annotations

from typing import Any, Optional

from app.lms.assessments.rules import ORT_PRESETS
from app.lms.attempts.schemas import PlayerSettingsOut


def player_mode(assessment: Any, is_practice: bool) -> str:
    if (getattr(assessment, "preset", None) or "none") in ORT_PRESETS:
        return "exam"
    if (getattr(assessment, "placement", None) or "tests") == "diagnostic":
        return "diagnostic"
    if is_practice:
        return "practice"
    return "test"


def player_settings(assessment: Any, *, is_practice: bool, deadline_at: Optional[Any], navigation: str,
                    display_mode: str) -> PlayerSettingsOut:
    mode = player_mode(assessment, is_practice)
    timer = "deadline" if deadline_at is not None else "none"
    if mode == "diagnostic":
        return PlayerSettingsOut(mode=mode, timer="none", navigation=navigation, display=display_mode, header="block",
                                 flag=False, question_map=False, review_page=False, feedback="none",
                                 end="diagnostic_next", hotkeys=True)
    if mode == "practice":
        return PlayerSettingsOut(mode=mode, timer=timer, navigation=navigation, display=display_mode, header="section",
                                 flag=False, question_map=True, review_page=True, feedback="on_check", end="result",
                                 hotkeys=True)
    return PlayerSettingsOut(mode=mode, timer=timer, navigation=navigation, display=display_mode, header="section",
                             flag=True, question_map=True, review_page=True, feedback="none", end="result",
                             hotkeys=True)


__all__ = ["player_mode", "player_settings"]
