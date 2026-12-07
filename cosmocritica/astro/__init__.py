"""Pure-Python astronomical layer (no Django imports — enforced by import-linter).

Every module above this one (Human Design today, Western/Vedic astrology later)
asks an :class:`~cosmocritica.astro.provider.EphemerisProvider` for tropical,
geocentric, apparent ecliptic longitudes and never talks to an ephemeris library
directly. That keeps the backing library (Skyfield today) swappable.
"""
