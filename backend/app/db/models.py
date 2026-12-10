"""Import every model module here so Alembic autogenerate sees the full metadata.

Phase 1 defines no tables yet; domain modules register their models from Phase 2.
"""

from app.db.base import Base

__all__ = ["Base"]
