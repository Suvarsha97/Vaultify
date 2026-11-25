"""Simulated customer banking profiles: catalog, persona, generator and backfill.

ensure_profile(db, customer)   create the profile once (never again), return it
"""

from app.services.profiles.generator import ensure_profile

__all__ = ["ensure_profile"]
