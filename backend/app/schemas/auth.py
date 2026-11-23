"""Request and response shapes for sign-up and login."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.config import get_settings
from app.core.password_policy import password_problems


def check_email_domain(value: str) -> str:
    """Only addresses on an allowed domain (gmail.com by default) may sign up or sign in."""
    domains = get_settings().email_domains
    if value.rsplit("@", 1)[-1].lower() not in domains:
        allowed = " or ".join(f"@{d}" for d in domains)
        raise ValueError(f"Invalid email: please use an address ending in {allowed}")
    return value


class SignUpRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    # bcrypt only uses the first 72 bytes of a password, so we cap the length.
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def email_on_allowed_domain(cls, value: str) -> str:
        return check_email_domain(value)

    @model_validator(mode="after")
    def password_is_strong(self) -> "SignUpRequest":
        """The same rules as the checklist on the sign-up page (see core/password_policy.py)."""
        problems = password_problems(self.password, self.full_name, self.email)
        if problems:
            raise ValueError("Password is not strong enough: " + "; ".join(problems))
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def email_on_allowed_domain(cls, value: str) -> str:
        return check_email_domain(value)


class VerificationStarted(BaseModel):
    """Sign-up step 1 done: a code was emailed. No login token yet."""

    email: str
    message: str
    resend_after_seconds: int


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")


class ResendCodeRequest(BaseModel):
    email: EmailStr


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def email_on_allowed_domain(cls, value: str) -> str:
        return check_email_domain(value)


class ResetTokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class ResetPasswordRequest(ResetTokenRequest):
    password: str = Field(min_length=8, max_length=72)


class MessageResponse(BaseModel):
    message: str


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
