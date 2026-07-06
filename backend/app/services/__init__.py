"""Service layer — business logic that composes repositories into API responses.

Services own computation (deltas, windowing, formatting decisions that aren't
presentation) and return schema objects. They take an ``AsyncSession``.
"""
