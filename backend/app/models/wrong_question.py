"""错题本表模型。"""

from datetime import datetime
from sqlalchemy import String, Integer, DateTime, ForeignKey, Boolean, UniqueConstraint, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class WrongQuestion(Base):
    __tablename__ = "wrong_questions"
    __table_args__ = (
        UniqueConstraint("user_id", "question_id", name="uq_user_question"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    wrong_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_wrong_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)  # 用户备注

    # 关系
    question = relationship("Question", back_populates="wrong_questions")

    def __repr__(self) -> str:
        return f"<WrongQuestion(id={self.id}, active={self.is_active}, count={self.wrong_count})>"
