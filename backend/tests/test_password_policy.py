"""Password rules: the same list the sign-up page shows as a checklist."""

import pytest

from app.core.password_policy import password_problems


@pytest.mark.parametrize(
    ("password", "expected"),
    [
        ("Blue#River42", []),  # strong
        ("short1!", ["at least 8 characters"]),
        ("NoNumbers!!", ["at least one number"]),
        ("NoSpecial123", ["special character"]),
        ("12345678!", ["at least one letter"]),
        ("Password@123", ["too common"]),
        ("Welcome1!", ["too common"]),
        ("Qwerty#2024", ["too common"]),
    ],
)
def test_password_rules(password, expected):
    problems = password_problems(password)
    assert len(problems) == len(expected)
    for problem, fragment in zip(problems, expected, strict=True):
        assert fragment in problem


def test_name_or_email_in_the_password_is_rejected():
    assert password_problems("Meera@2026", "Meera Iyer", "m.iyer@gmail.com")
    assert password_problems("Iyer#5544x", "Meera Iyer", "m.iyer@gmail.com")
    assert password_problems("Sunny#7781dm", "Meera Iyer", "sunny.dm@gmail.com")
    assert password_problems("Blue#River42", "Meera Iyer", "m.iyer@gmail.com") == []


def test_signup_explains_every_problem(client):
    response = client.post(
        "/auth/signup",
        json={"full_name": "Meera Iyer", "email": "meera.x@gmail.com", "password": "meera1234"},
    )
    assert response.status_code == 422
    text = response.text
    assert "special character" in text and "name or email" in text
