"""D5 (step 3c, docs/phases/LANDING_DESIGN.md §6; migration 0045_landing_counts): a first-party count of landing page
visits and sign-ups. One row per UTC day, kind and language; nothing else is stored: no address, no user id, no
cookie, no user agent. `landing_view` rows come from the landing's beacon (`POST /public/visit`), `signup` rows from
account creation (password registration and social sign-up)."""
from __future__ import annotations

from datetime import date

from sqlalchemy import CheckConstraint, Date, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base

KINDS = ("landing_view", "signup")
LANGS = ("en", "ky", "ru")


class LandingCount(Base):
    __tablename__ = "landing_counts"

    day: Mapped[date] = mapped_column(Date, primary_key=True)  # the UTC day
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    lang: Mapped[str] = mapped_column(String(2), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        CheckConstraint("kind IN ('landing_view','signup')", name="kind_valid"),
        CheckConstraint("lang IN ('en','ky','ru')", name="lang_valid"),
        CheckConstraint("count >= 0", name="count_valid"),
    )
