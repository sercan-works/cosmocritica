"""Line fixing (exaltation ▲ / detriment ▼) per gate line.

Shape: ``FIXING[(gate, line)] = (exalted_body | None, detriment_body | None)``.
Bodies use :class:`cosmocritica.astro.bodies.Body` values.

Intentionally empty until the 384-line table is imported from a verified source:
we do not hand-type astrological reference data from memory. The engine and the
knowledge base already support it; marks simply don't render while it's empty.
"""

FIXING: dict[tuple[int, int], tuple[str | None, str | None]] = {}
