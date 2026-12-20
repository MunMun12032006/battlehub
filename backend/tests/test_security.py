import pytest

from business_logic.exceptions import AuthenticationError
from security import create_access_token, decode_access_token, hash_password, verify_password


def test_password_is_hashed_and_verifiable():
    hashed = hash_password("Passw0rdOk")
    assert hashed != "Passw0rdOk"
    assert verify_password("Passw0rdOk", hashed)
    assert not verify_password("salah123", hashed)


def test_token_roundtrip():
    assert decode_access_token(create_access_token(7)) == 7


@pytest.mark.parametrize("bad", ["garbage.token.value", "", "abc"])
def test_invalid_token_rejected(bad):
    with pytest.raises(AuthenticationError):
        decode_access_token(bad)


def test_tampered_token_rejected():
    with pytest.raises(AuthenticationError):
        decode_access_token(create_access_token(7) + "x")