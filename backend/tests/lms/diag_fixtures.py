"""Synthetic diagnostic content for tests (DIAGNOSTIC_ONBOARDING_DESIGN C.8). Real diagnostic items never enter this
public repo: every question here is a placeholder stem built in code.

- `make_topics(db, profile, per_part)`: live topics of the profile (`<part>.t<n>`), `diag_items` as given.
- `make_diagnostic_set(db, exam, actor, topics, form=1)`: one published block per part present in `topics`
  (`placement = diagnostic`, untimed, free navigation, `allowed_attempts = 1`), `diag_items` single-choice questions
  per topic with `section` = the topic's part and `topic_id` set."""
from __future__ import annotations

from typing import Optional

from app.lms.taxonomy.models import TaxonomyTopic
from tests.lms.factories import make_assessment, make_assessment_version, make_bank, make_question


def make_topics(db, profile, per_part: dict, *, diag_items: Optional[dict] = None, weight: Optional[dict] = None):
    """`per_part`: {part key: number of topics}; returns the topics in list order."""
    out, pos = [], 0
    for part, n in per_part.items():
        for i in range(1, n + 1):
            pos += 1
            key = f"{part}.t{i}"
            t = TaxonomyTopic(profile_key=profile.key, part_key=part, key=key,
                              title={"ru": f"Тема {key}", "ky": f"Тема {key} (ky)", "en": f"Topic {key}"},
                              aliases=[f"Синоним {key}"], position=pos,
                              diag_items=(diag_items or {}).get(key, 2), weight=(weight or {}).get(key, {}))
            db.add(t)
            out.append(t)
    db.commit()
    return out


def make_diagnostic_set(db, exam, actor, topics, *, form: int = 1, publish: bool = True, skip_parts=(),
                        items_of: Optional[dict] = None):
    """One block per part of `topics` (minus `skip_parts`); `items_of` overrides the items of a topic key. Returns
    {part: assessment}."""
    bank = make_bank(db, exam, actor, title=f"Diagnostic form {form}")
    by_part: dict = {}
    for t in topics:
        by_part.setdefault(t.part_key, []).append(t)
    blocks = {}
    for part, part_topics in by_part.items():
        if part in skip_parts:
            continue
        questions = []
        for t in part_topics:
            for n in range((items_of or {}).get(t.key, t.diag_items)):
                questions.append(make_question(db, bank, actor, language=exam.default_language, section=part,
                                               topic=t.key, topic_id=t.id, stem=f"Placeholder {t.key} #{n + 1}"))
        a = make_assessment(db, exam, actor, title={"ru": f"Диагностика: {part}"}, placement="diagnostic",
                            diagnostic_part=part, diagnostic_form=form, allowed_attempts=1, preset="none",
                            languages=[exam.default_language], sections=[{"key": part}], items=questions)
        if publish:
            make_assessment_version(db, a, actor)
        blocks[part] = a
    return blocks


__all__ = ["make_topics", "make_diagnostic_set"]
