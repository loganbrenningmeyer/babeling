from sqlalchemy import LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from api.database.db import Base


class EditorialCover(Base):
    """Published WebP artwork shared by documents. The ID hashes the served bytes."""

    __tablename__ = "editorial_covers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)

    @staticmethod
    def url(cover_id: str) -> str:
        return f"/api/catalog/editorial-covers/{cover_id}"
