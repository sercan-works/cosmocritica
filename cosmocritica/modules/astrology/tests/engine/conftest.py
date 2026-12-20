from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from cosmocritica.modules.astrology.engine.data.signs import SIGNS
from cosmocritica.modules.astrology.engine.rectification import Grid

GRID_START = datetime(2024, 1, 1, tzinfo=UTC)


@pytest.fixture
def make_grid():
    """Synthetic rectification grid (no ephemeris): slices every ``step`` minutes.

    ``asc`` gives the Ascendant per slice; ``counts`` instead gives how many slices each
    sign rises for, in zodiac order. The default is 30 slices per sign.
    """

    def factory(asc=None, *, counts=None, step=4.0) -> Grid:
        if counts is not None:
            asc = np.concatenate([np.full(c, 30.0 * i + 15.0) for i, c in enumerate(counts)])
        elif asc is None:
            asc = np.linspace(0.0, 360.0, 30 * len(SIGNS), endpoint=False)
        asc = np.asarray(asc, dtype=float)
        times = tuple(GRID_START + timedelta(minutes=step * i) for i in range(len(asc)))
        return Grid(times_utc=times, asc=asc, mc=(asc + 270.0) % 360.0)

    return factory
