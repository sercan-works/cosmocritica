"""The Penta (group of 3–5): six channels between the G, Throat and Sacral centres."""

UPPER_CHANNELS: tuple[tuple[int, int], ...] = ((1, 8), (7, 31), (13, 33))  # G ↔ Throat
LOWER_CHANNELS: tuple[tuple[int, int], ...] = ((2, 14), (5, 15), (29, 46))  # G ↔ Sacral
CHANNELS: tuple[tuple[int, int], ...] = UPPER_CHANNELS + LOWER_CHANNELS
GATES: tuple[int, ...] = tuple(sorted(g for pair in CHANNELS for g in pair))

MIN_MEMBERS = 3
MAX_MEMBERS = 5
