"""Request and response shapes for sign-up and login."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class SignUpRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    # bcrypt only uses the first 72 bytes of a password, so we cap the length.
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def password_has_letter_and_digit(cls, value: str) -> str:
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must contain at least one letter and one number")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until the token expires
    role: str  # customer, agent, lead or admin
    display_name: str


class MeResponse(BaseModel):
    kind: str  # customer or agent
    user_id: str
    role: str
    display_name: str
    email: str
