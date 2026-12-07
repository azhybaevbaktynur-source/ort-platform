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


def diagnostic_rows(topics, *, items_of: Optional[dict] = None, section_of: Optional[dict] = None,
                    image_row: Optional[str] = "figures/fig_one.png", stem_tag: str = "") -> list[dict]:
    """D2: the studio's quiz JSONL rows for `topics` (the 15 bundle columns + `diag_topic_id`, `slot`, `q_num`), in
    part order as given. Placeholder content only (C.8): math_1 rows are comparisons, reading rows share a passage per
    two rows, the first math_2 row carries `image_row`. `section_of` moves a topic's rows to another part."""
    rows, n, passage_no, reading_in_passage = [], 0, 0, 0
    first_m2 = True
    for t in topics:
        section = (section_of or {}).get(t.key, t.part_key)
        for i in range((items_of or {}).get(t.key, t.diag_items)):
            n += 1
            row = {k: "" for k in ("section", "topic", "difficulty", "stem", "column_a", "column_b", "option_a",
                                   "option_b", "option_c", "option_d", "option_e", "correct_option", "passage_text",
                                   "image_url", "explanation")}
            row.update(section=section, topic=t.title["ru"], difficulty="medium", explanation=f"Placeholder {n}",
                       diag_topic_id=t.key, slot=f"{t.key}#{i + 1}", q_num=str(n), origin="synthetic")
            if section == "math_1":
                row.update(column_a=f"$A_{{{n}}}$", column_b=f"$B_{{{n}}}$", correct_option="C")
            else:
                row.update(stem=f"Placeholder stem {t.key} #{i + 1}{stem_tag}", option_a="один", option_b="два",
                           option_c="три", option_d="четыре", correct_option="B")
            if section == "reading":
                if reading_in_passage == 0:
                    passage_no += 1
                reading_in_passage = (reading_in_passage + 1) % 2
                row["passage_text"] = f"Placeholder passage {passage_no}.\nSecond line."
            if section == "math_2" and first_m2 and image_row:
                row["image_url"] = image_row
                first_m2 = False
            rows.append(row)
    return rows


def png_bytes(color=(10, 120, 200)) -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (40, 20), color).save(buf, format="PNG")
    return buf.getvalue()


def make_diagnostic_zip(rows: list[dict], *, language: str = "ru", form: int = 1, source_id: str = "diag_test_f1",
                        assessments: Optional[dict] = None, titles: Optional[dict] = None,
                        figures: Optional[dict] = None, extra_manifest: Optional[dict] = None) -> bytes:
    """D2: a `kind: diagnostic` bundle zip: manifest.json + questions.jsonl + figures/<name>.png (as the studio ships
    it). `figures` defaults to the one PNG the first math_2 row names."""
    import io
    import json
    import zipfile

    manifest = {"format": "ort-question-bundle", "format_version": 1, "kind": "diagnostic", "form": form,
                "source_id": source_id, "language": language, "questions_file": "questions.jsonl",
                "images_dir": "figures"}
    if assessments is not None:
        manifest["assessments"] = assessments
    if titles is not None:
        manifest["titles"] = titles
    manifest.update(extra_manifest or {})
    figs = figures if figures is not None else (
        {"fig_one.png": png_bytes()} if any(r.get("image_url") for r in rows) else {})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("form/manifest.json", json.dumps(manifest, ensure_ascii=False))
        z.writestr("form/questions.jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        for name, data in figs.items():
            z.writestr(f"form/figures/{name}", data)
    return buf.getvalue()


__all__ = ["make_topics", "make_diagnostic_set", "diagnostic_rows", "make_diagnostic_zip", "png_bytes"]
