"""Unit tests for password hashing and JWT access tokens."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from api.app.core.config import settings
from api.app.core.security import (
    Role,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


@pytest.fixture(scope="module")
def hashed() -> str:
    # Argon2 is deliberately slow, so hash once for the module.
    return hash_password("correct horse battery staple")


class TestPasswordHashing:
    def test_hash_is_argon2_and_not_the_plain_text(self, hashed):
        assert hashed.startswith("$argon2")
        assert "correct horse" not in hashed

    def test_verify_correct_password(self, hashed):
        assert verify_password("correct horse battery staple", hashed) is True

    @pytest.mark.parametrize(
        "attempt",
        ["", "correct horse battery stapl", "Correct horse battery staple", "correct horse battery staple "],
    )
    def test_verify_wrong_password(self, hashed, attempt):
        assert verify_password(attempt, hashed) is False

    def test_same_password_gets_a_fresh_salt(self, hashed):
        again = hash_password("correct horse battery staple")
        assert again != hashed
        assert verify_password("correct horse battery staple", again)

    def test_unicode_password(self):
        assert verify_password("pässwörd-密码-🔑", hash_password("pässwörd-密码-🔑"))


class TestRole:
    def test_values(self):
        assert {r.value for r in Role} == {"admin", "hr_manager", "payroll_officer", "recruiter", "employee"}

    def test_is_a_string(self):
        assert Role.ADMIN == "admin"


class TestCreateAccessToken:
    def test_round_trip(self):
        payload = decode_access_token(create_access_token(42, Role.HR_MANAGER))
        assert payload["sub"] == "42"  # JWT subjects must be strings
        assert payload["role"] == "hr_manager"

    def test_string_subject(self):
        assert decode_access_token(create_access_token("7", Role.EMPLOYEE))["sub"] == "7"

    def test_default_expiry_comes_from_settings(self):
        payload = decode_access_token(create_access_token(1, Role.ADMIN))
        assert payload["exp"] - payload["iat"] == settings.access_token_expire_minutes * 60

    def test_issued_now(self):
        before = int(datetime.now(UTC).timestamp())
        payload = decode_access_token(create_access_token(1, Role.ADMIN))
        after = int(datetime.now(UTC).timestamp())
        assert before <= payload["iat"] <= after

    def test_custom_expiry(self):
        payload = decode_access_token(create_access_token(1, Role.ADMIN, expires_delta=timedelta(minutes=5)))
        assert payload["exp"] - payload["iat"] == 300

    def test_extra_claims_are_included(self):
        payload = decode_access_token(create_access_token(1, Role.ADMIN, extra_claims={"name": "Priya Shah"}))
        assert payload["name"] == "Priya Shah"
        assert payload["sub"] == "1"

    def test_signed_with_configured_algorithm(self):
        token = create_access_token(1, Role.ADMIN)
        assert jwt.get_unverified_header(token)["alg"] == settings.jwt_algorithm


class TestDecodeAccessToken:
    def test_expired_token_is_rejected(self):
        token = create_access_token(1, Role.ADMIN, expires_delta=timedelta(seconds=-1))
        with pytest.raises(jwt.ExpiredSignatureError):
            decode_access_token(token)

    def test_token_signed_with_another_key_is_rejected(self):
        token = jwt.encode(
            {"sub": "1", "role": "admin", "exp": datetime.now(UTC) + timedelta(minutes=5)},
            "some-other-secret-key-that-is-long-enough-for-hs256",
            algorithm="HS256",
        )
        with pytest.raises(jwt.InvalidSignatureError):
            decode_access_token(token)

    def test_tampered_payload_is_rejected(self):
        header, _payload, signature = create_access_token(1, Role.EMPLOYEE).split(".")
        forged_payload = jwt.utils.base64url_encode(b'{"sub":"1","role":"admin","exp":9999999999}').decode()
        with pytest.raises(jwt.InvalidSignatureError):
            decode_access_token(f"{header}.{forged_payload}.{signature}")

    def test_unsigned_token_is_rejected(self):
        token = jwt.encode({"sub": "1", "role": "admin"}, None, algorithm="none")
        with pytest.raises(jwt.InvalidAlgorithmError):
            decode_access_token(token)

    @pytest.mark.parametrize("token", ["", "not-a-token", "a.b.c"])
    def test_garbage_is_rejected(self, token):
        with pytest.raises(jwt.DecodeError):
            decode_access_token(token)

    def test_every_failure_is_a_pyjwt_error(self):
        # get_current_user catches jwt.PyJWTError, so every failure above must be one.
        for token in ("", create_access_token(1, Role.ADMIN, expires_delta=timedelta(seconds=-1))):
            with pytest.raises(jwt.PyJWTError):
                decode_access_token(token)
