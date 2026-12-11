from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base


class Issuer(Base):

    __tablename__ = "issuers"

    issuer_id: Mapped[int] = mapped_column(primary_key=True)

    bank_name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False
    )

    website_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )