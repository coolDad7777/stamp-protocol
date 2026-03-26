"""Tests for geofence hash encoding, decoding, validation, and neighbor logic."""
import re
import pytest

from app.core.crypto import GeohashCrypto


# ---------------------------------------------------------------------------
# Encode
# ---------------------------------------------------------------------------

class TestGeohashEncode:
    def test_default_precision_is_7(self):
        result = GeohashCrypto.encode(40.7128, -74.0060)
        assert len(result) == 7

    def test_custom_precision(self):
        for p in (1, 3, 5, 9):
            assert len(GeohashCrypto.encode(40.7128, -74.0060, precision=p)) == p

    def test_only_valid_characters(self):
        result = GeohashCrypto.encode(40.7128, -74.0060)
        assert re.match(r'^[0-9b-hjkmnp-z]+$', result)

    def test_known_nyc_prefix(self):
        # New York City should start with "dr5r"
        assert GeohashCrypto.encode(40.7128, -74.0060).startswith("dr5r")

    def test_known_london_prefix(self):
        # London precision-7 geohash should start with "gcpvj"
        assert GeohashCrypto.encode(51.5074, -0.1278).startswith("gcpvj")

    def test_origin_in_valid_range(self):
        h = GeohashCrypto.encode(0.0, 0.0)
        assert GeohashCrypto.is_valid(h)

    def test_north_pole(self):
        result = GeohashCrypto.encode(90.0, 0.0)
        assert len(result) == 7

    def test_south_pole(self):
        result = GeohashCrypto.encode(-90.0, 0.0)
        assert len(result) == 7

    def test_antimeridian_east_west_differ(self):
        east = GeohashCrypto.encode(0.0, 179.9)
        west = GeohashCrypto.encode(0.0, -179.9)
        assert east != west

    def test_nearby_points_may_share_prefix(self):
        h1 = GeohashCrypto.encode(40.7128, -74.0060)
        h2 = GeohashCrypto.encode(40.7130, -74.0062)
        # Points ~20 m apart should share at least 5 characters
        assert h1[:5] == h2[:5]


# ---------------------------------------------------------------------------
# Decode
# ---------------------------------------------------------------------------

class TestGeohashDecode:
    def test_round_trip_nyc(self):
        lat, lng = 40.7128, -74.0060
        h = GeohashCrypto.encode(lat, lng)
        dlat, dlng = GeohashCrypto.decode(h)
        # Precision-7 cell is ~76 m lat × ~152 m lng → ≤ 0.001 ° error
        assert abs(dlat - lat) < 0.001
        assert abs(dlng - lng) < 0.001

    def test_round_trip_london(self):
        lat, lng = 51.5074, -0.1278
        h = GeohashCrypto.encode(lat, lng)
        dlat, dlng = GeohashCrypto.decode(h)
        assert abs(dlat - lat) < 0.001
        assert abs(dlng - lng) < 0.001

    def test_round_trip_southern_hemisphere(self):
        lat, lng = -33.8688, 151.2093  # Sydney
        h = GeohashCrypto.encode(lat, lng)
        dlat, dlng = GeohashCrypto.decode(h)
        assert abs(dlat - lat) < 0.001
        assert abs(dlng - lng) < 0.001

    def test_decode_near_origin(self):
        # Round-trip encode/decode a point near the origin
        lat, lng = 0.001, 0.001
        dlat, dlng = GeohashCrypto.decode(GeohashCrypto.encode(lat, lng))
        assert abs(dlat - lat) < 0.001
        assert abs(dlng - lng) < 0.001

    def test_decoded_lat_in_range(self):
        dlat, _ = GeohashCrypto.decode(GeohashCrypto.encode(40.7128, -74.0060))
        assert -90.0 <= dlat <= 90.0

    def test_decoded_lng_in_range(self):
        _, dlng = GeohashCrypto.decode(GeohashCrypto.encode(40.7128, -74.0060))
        assert -180.0 <= dlng <= 180.0


# ---------------------------------------------------------------------------
# is_valid
# ---------------------------------------------------------------------------

class TestGeohashIsValid:
    def test_valid_geohash(self):
        assert GeohashCrypto.is_valid("dr5regw") is True

    def test_encoded_value_is_valid(self):
        h = GeohashCrypto.encode(40.7128, -74.0060)
        assert GeohashCrypto.is_valid(h) is True

    def test_too_short(self):
        assert GeohashCrypto.is_valid("dr5re") is False

    def test_too_long(self):
        assert GeohashCrypto.is_valid("dr5regwx") is False

    def test_empty_string(self):
        assert GeohashCrypto.is_valid("") is False

    def test_invalid_char_a(self):
        # 'a' is excluded from the geohash alphabet
        assert GeohashCrypto.is_valid("aaaaaaa") is False

    def test_invalid_char_i(self):
        assert GeohashCrypto.is_valid("0000i00") is False

    def test_invalid_char_l(self):
        assert GeohashCrypto.is_valid("0000l00") is False

    def test_invalid_char_o(self):
        assert GeohashCrypto.is_valid("0000o00") is False

    def test_uppercase_rejected(self):
        assert GeohashCrypto.is_valid("DR5REGW") is False

    def test_custom_precision(self):
        h5 = GeohashCrypto.encode(40.7128, -74.0060, precision=5)
        assert GeohashCrypto.is_valid(h5, precision=5) is True
        assert GeohashCrypto.is_valid(h5, precision=7) is False


# ---------------------------------------------------------------------------
# neighbors
# ---------------------------------------------------------------------------

class TestGeohashNeighbors:
    _HASH = "dr5regw"  # midtown Manhattan

    def test_returns_eight_directions(self):
        n = GeohashCrypto.neighbors(self._HASH)
        assert set(n.keys()) == {'n', 'ne', 'e', 'se', 's', 'sw', 'w', 'nw'}

    def test_all_neighbors_valid(self):
        for direction, h in GeohashCrypto.neighbors(self._HASH).items():
            assert GeohashCrypto.is_valid(h), f"{direction} neighbor {h!r} is not valid"

    def test_all_neighbors_distinct(self):
        hashes = list(GeohashCrypto.neighbors(self._HASH).values())
        assert len(set(hashes)) == 8

    def test_neighbor_different_from_self(self):
        for h in GeohashCrypto.neighbors(self._HASH).values():
            assert h != self._HASH

    def test_north_south_inverse(self):
        north = GeohashCrypto.neighbors(self._HASH)['n']
        assert GeohashCrypto.neighbors(north)['s'] == self._HASH

    def test_east_west_inverse(self):
        east = GeohashCrypto.neighbors(self._HASH)['e']
        assert GeohashCrypto.neighbors(east)['w'] == self._HASH

    def test_ne_equals_north_then_east(self):
        n = GeohashCrypto.neighbors(self._HASH)
        ne_via_n = GeohashCrypto.neighbors(n['n'])['e']
        assert ne_via_n == n['ne']

    def test_se_equals_south_then_east(self):
        n = GeohashCrypto.neighbors(self._HASH)
        se_via_s = GeohashCrypto.neighbors(n['s'])['e']
        assert se_via_s == n['se']

    def test_neighbors_of_london(self):
        lon = GeohashCrypto.encode(51.5074, -0.1278)
        nbrs = GeohashCrypto.neighbors(lon)
        for direction, h in nbrs.items():
            assert GeohashCrypto.is_valid(h), f"{direction} neighbor {h!r} invalid"


# ---------------------------------------------------------------------------
# Pydantic model validators (self-contained, no FastAPI dependency)
# ---------------------------------------------------------------------------

from pydantic import BaseModel, Field, validator
from pydantic import ValidationError as PydanticValidationError


class _GeohashModel(BaseModel):
    """Minimal stand-in for the geohash field used in CheckIn/CheckOut requests."""
    geohash: str = Field(..., min_length=7, max_length=7)

    @validator('geohash')
    def geohash_format(cls, v: str) -> str:
        if not GeohashCrypto.is_valid(v):
            raise ValueError('geohash contains invalid characters or wrong length')
        return v


class TestGeohashFieldValidator:
    def test_valid_geohash_accepted(self):
        m = _GeohashModel(geohash="dr5regw")
        assert m.geohash == "dr5regw"

    def test_another_valid_geohash(self):
        m = _GeohashModel(geohash="gcpvj0d")
        assert m.geohash == "gcpvj0d"

    def test_invalid_char_a_rejected(self):
        with pytest.raises(PydanticValidationError, match="invalid"):
            _GeohashModel(geohash="aaaaaaa")

    def test_invalid_char_i_rejected(self):
        with pytest.raises(PydanticValidationError, match="invalid"):
            _GeohashModel(geohash="0000i00")

    def test_invalid_char_o_rejected(self):
        with pytest.raises(PydanticValidationError, match="invalid"):
            _GeohashModel(geohash="ooooooo")

    def test_invalid_char_uppercase_rejected(self):
        with pytest.raises(PydanticValidationError, match="invalid"):
            _GeohashModel(geohash="DR5REGW")

    def test_too_short_rejected(self):
        with pytest.raises(PydanticValidationError):
            _GeohashModel(geohash="dr5re")

    def test_too_long_rejected(self):
        with pytest.raises(PydanticValidationError):
            _GeohashModel(geohash="dr5regwx")

    def test_encoded_value_always_passes(self):
        for lat, lng in [(40.7128, -74.006), (51.5074, -0.1278), (-33.8688, 151.2093)]:
            h = GeohashCrypto.encode(lat, lng)
            m = _GeohashModel(geohash=h)
            assert m.geohash == h


# ---------------------------------------------------------------------------
# Nearby meetings geohash filtering logic (unit-level, no DB)
# ---------------------------------------------------------------------------

class TestNearbyMeetingsGeohashFilter:
    """Verify the candidate-hash intersection logic used by get_nearby_meetings."""

    def test_primary_hash_matches(self):
        user_hash = "dr5regw"
        location_primary = "dr5regw"
        acceptable = {location_primary}
        candidates = {user_hash} | set(GeohashCrypto.neighbors(user_hash).values())
        assert candidates.intersection(acceptable)

    def test_neighbor_hash_matches(self):
        user_hash = "dr5regw"
        north_neighbor = GeohashCrypto.neighbors(user_hash)['n']
        acceptable = {north_neighbor}
        candidates = {user_hash} | set(GeohashCrypto.neighbors(user_hash).values())
        assert candidates.intersection(acceptable)

    def test_distant_hash_does_not_match(self):
        user_hash = "dr5regw"  # Manhattan
        distant_hash = "9q8yy9m"  # San Francisco
        acceptable = {distant_hash}
        candidates = {user_hash} | set(GeohashCrypto.neighbors(user_hash).values())
        assert not candidates.intersection(acceptable)

    def test_invalid_geohash_rejected(self):
        """Simulate the 422 guard added to the endpoint."""
        assert not GeohashCrypto.is_valid("INVALID!")
        assert not GeohashCrypto.is_valid("aaaaaaa")
