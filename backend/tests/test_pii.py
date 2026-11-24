"""PII redaction tests (v5 task D1-17): cards, OTPs, accounts, emails, phones and more."""

import pytest

from app.services.pii import contains_secret, redact


@pytest.mark.parametrize(
    ("text", "secret", "placeholder"),
    [
        ("Card 4111 1111 1111 1111 was charged", "4111 1111 1111 1111", "<CREDIT_CARD>"),
        ("My OTP is 482913, please help", "482913", "<SECRET_CODE>"),
        ("My ATM pin is 4321", "4321", "<SECRET_CODE>"),
        ("My account number is 123456789012", "123456789012", "<ACCOUNT_NUMBER>"),
        ("Email me at ananya.rao@example.com", "ananya.rao@example.com", "<EMAIL_ADDRESS>"),
        ("Call me on 98765 43210", "98765 43210", "<PHONE_NUMBER>"),
        ("Call +91 98765-43210 today", "98765-43210", "<PHONE_NUMBER>"),
        ("My PAN is ABCDE1234F", "ABCDE1234F", "<PAN_NUMBER>"),
        ("My aadhaar is 2345 6789 0123", "2345 6789 0123", "<AADHAAR_NUMBER>"),
        ("My name is Shruti Nair", "Shruti Nair", "<PERSON>"),
    ],
)
def test_sensitive_data_is_replaced(text, secret, placeholder):
    result = redact(text)
    assert secret not in result.text
    assert placeholder in result.text
    assert result.total >= 1


def test_customer_name_from_account_is_always_hidden():
    result = redact("hi, this is shruti and my card is blocked", known_names=["Shruti Nair"])
    assert "shruti" not in result.text.lower()
    assert result.entity_counts == {"PERSON": 1}


def test_several_items_are_counted_by_type():
    result = redact("My OTP is 123456 and card 4111 1111 1111 1111", known_names=["Shruti Nair"])
    assert result.entity_counts == {"SECRET_CODE": 1, "CREDIT_CARD": 1}


@pytest.mark.parametrize(
    "text",
    [
        "My debit card is not working at ATMs and POS since yesterday.",
        "Rs 10,000 was debited but no cash came out.",
        "My UPI payment failed and the EMI is due.",
        "Vaultify charged me twice for the annual fee.",
        "I applied for a loan in 2026.",
    ],
)
def test_normal_banking_text_is_left_alone(text):
    result = redact(text)
    assert result.text == text
    assert result.total == 0


def test_counts_never_contain_the_secret_values():
    result = redact("My OTP is 482913")
    assert "482913" not in str(result.entity_counts)


def test_empty_text_is_safe():
    assert redact("").text == ""
    assert redact("   ").total == 0


def test_contains_secret_flags_otp_and_cards_but_not_small_talk():
    assert contains_secret("my otp is 123456")
    assert contains_secret("card 4111 1111 1111 1111")
    assert not contains_secret("hi penny, how are you?")


def test_secret_codes_in_hindi_and_hinglish_are_redacted():
    for message in ["मेरा OTP 482913 है", "mera pin 1234 hai", "मेरा पिन 4321 है"]:
        result = redact(message)
        assert "<SECRET_CODE>" in result.text, message
        assert not any(code in result.text for code in ("482913", "1234", "4321"))


def test_amounts_without_a_code_word_are_not_treated_as_secrets():
    assert "SECRET_CODE" not in redact("I paid 4500 rupees for the order").entity_counts


def test_hinglish_words_are_not_mistaken_for_names():
    for message in [
        "mera card kaam nahi kar raha",
        "home loan jaldi band karna hai",
        "ATM se paise nahi nikle par account se kat gaye",
    ]:
        assert redact(message).text == message, message


def test_real_names_in_hinglish_are_still_hidden():
    result = redact("Rahul Sharma ne mujhe paise bheje")
    assert "Rahul" not in result.text and "<PERSON>" in result.text


def test_names_given_in_an_introduction_are_hidden():
    for message, name in [("mera naam snowie hai", "snowie"), ("My name is Asha", "Asha")]:
        result = redact(message)
        assert name not in result.text and "<PERSON>" in result.text, message
