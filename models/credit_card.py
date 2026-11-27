from sqlalchemy import String, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base


class CreditCard(Base):

    __tablename__ = "credit_cards"

    card_id: Mapped[int] = mapped_column(primary_key=True)

    issuer_id: Mapped[int] = mapped_column(
        ForeignKey("issuers.issuer_id"),
        nullable=False
    )

    card_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    card_network: Mapped[str | None] = mapped_column(String(50))

    card_category: Mapped[str | None] = mapped_column(String(50))

    joining_fee: Mapped[float | None] = mapped_column(Numeric(10, 2))

    annual_fee: Mapped[float | None] = mapped_column(Numeric(10, 2))

    official_url: Mapped[str | None] = mapped_column(String(500))

    status: Mapped[str] = mapped_column(
        String(30),
        default="ACTIVE"
    )