from app.core.security import hash_password, verify_password


def test_password_is_hashed_not_stored_as_text():
    hashed = hash_password("Vaultify@123")
    assert hashed != "Vaultify@123"
    assert hashed.startswith("$2")  # bcrypt format


def test_verify_accepts_right_and_rejects_wrong_password():
    hashed = hash_password("Vaultify@123")
    assert verify_password("Vaultify@123", hashed)
    assert not verify_password("wrong-password", hashed)
