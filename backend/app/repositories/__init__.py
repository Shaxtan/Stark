"""Repository layer — data access over SQLAlchemy.

Repositories own SQL/ORM queries and return primitives or ORM rows. They take an
``AsyncSession`` and contain no HTTP or business logic; services compose them.
"""
