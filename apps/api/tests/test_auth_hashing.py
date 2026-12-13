"""Argon2id for new hashes, bcrypt still verifies, login upgrades."""

import bcrypt
from argon2 import PasswordHasher

from app.auth import hash_password, password_needs_rehash, verify_password
from app.models import User


def bcrypt_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def test_new_hash_is_argon2id():
    hashed = hash_password("correct horse battery staple")
    assert hashed.startswith("$argon2id$")
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong", hashed)


def test_legacy_bcrypt_hash_still_verifies_and_needs_rehash():
    legacy = bcrypt_hash("demo")
    assert verify_password("demo", legacy)
    assert not verify_password("wrong", legacy)
    assert password_needs_rehash(legacy)


def test_current_argon2_hash_does_not_need_rehash():
    assert not password_needs_rehash(hash_password("x"))


def test_weaker_argon2_hash_needs_rehash():
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("x")
    assert password_needs_rehash(weak)


def test_malformed_hash_is_rejected_not_crashed():
    assert not verify_password("x", "not-a-hash")
    assert not verify_password("x", "$argon2id$broken")


def test_successful_login_upgrades_a_bcrypt_hash(client, db, pilot):
    user = db.get(User, pilot["users"]["auditor"])
    user.hashed_password = bcrypt_hash("demo")
    db.flush()

    response = client.post(
        "/api/v1/auth/dev-login",
        json={"email": user.email, "password": "demo"},
    )
    assert response.status_code == 200, response.text
    db.refresh(user)
    assert user.hashed_password.startswith("$argon2id$")
    assert verify_password("demo", user.hashed_password)


def test_failed_login_does_not_touch_the_hash(client, db, pilot):
    user = db.get(User, pilot["users"]["auditor"])
    user.hashed_password = bcrypt_hash("demo")
    db.flush()
    before = user.hashed_password

    response = client.post(
        "/api/v1/auth/dev-login",
        json={"email": user.email, "password": "wrong"},
    )
    assert response.status_code == 401
    db.refresh(user)
    assert user.hashed_password == before
