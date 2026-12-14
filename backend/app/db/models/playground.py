from datetime import datetime

from sqlalchemy import DateTime, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PlaygroundState(Base):
    __tablename__ = "playground_state"
    __table_args__ = (Index("ix_playground_expires", "expires"),)
    slot: Mapped[str] = mapped_column(Text, primary_key=True)
    payload: Mapped[str] = mapped_column(Text)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
