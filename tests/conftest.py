import pytest
from skyfield.api import EarthSatellite

from mission_control.common import ts


def _with_checksum(body: str) -> str:
    total = sum(int(c) if c.isdigit() else (1 if c == "-" else 0) for c in body)
    return body + str(total % 10)


# Illustrative ISS-like elements (epoch 2014-01-20). Tests only run near this epoch, so they never need the network.
LINE1 = _with_checksum("1 25544U 98067A   14020.93268519  .00009878  00000-0  18200-3 0  508")
LINE2 = _with_checksum("2 25544  51.6498 109.4756 0003572  55.9686 274.8005 15.4981535086847")

TEST_EPOCH_START = "2014-01-21T00:00:00Z"


@pytest.fixture(scope="session")
def iss():
    return EarthSatellite(LINE1, LINE2, "ISS (TEST)", ts)
