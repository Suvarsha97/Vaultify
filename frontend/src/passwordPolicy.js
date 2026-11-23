// The same password rules as backend/app/core/password_policy.py (the API checks them again).

const COMMON_WORDS = new Set(
  `password passw0rd pass admin administrator welcome letmein qwerty qwertyuiop asdf
  asdfgh zxcvbn iloveyou love monkey dragon sunshine princess football cricket baseball
  shadow master superman batman trustno login abc abcd abcdef abcdefg test guest user
  secret changeme default india bharat hello freedom whatever starwars computer`.split(/\s+/),
);
const COMMON_PASSWORDS = new Set(
  `12345678 123456789 1234567890 11111111 00000000 87654321 12341234 11223344
  1q2w3e4r 1qaz2wsx qwerty123 abc12345 a1b2c3d4 password1 password123 iloveyou1`.split(/\s+/),
);

function personalParts(fullName, email) {
  const local = (email.split("@")[0] || "").toLowerCase();
  return [...fullName.toLowerCase().split(/[^a-z]+/), ...local.split(/[^a-z]+/)].filter(
    (word) => word.length >= 3,
  );
}

/** Each rule with whether the password meets it, for the live checklist. */
export function passwordChecks(password, fullName = "", email = "") {
  const lowered = password.toLowerCase();
  const lettersOnly = lowered.replace(/[^a-z]/g, "");
  return [
    { label: "At least 8 characters", ok: password.length >= 8 },
    { label: "At least one letter", ok: /[A-Za-z]/.test(password) },
    { label: "At least one number", ok: /\d/.test(password) },
    { label: "At least one special character (e.g. @ # $ !)", ok: /[^A-Za-z0-9]/.test(password) },
    {
      label: "Does not contain your name or email",
      ok: password.length > 0 && !personalParts(fullName, email).some((p) => lowered.includes(p)),
    },
    {
      label: "Not a commonly used password",
      ok: password.length > 0 && !COMMON_PASSWORDS.has(lowered) && !COMMON_WORDS.has(lettersOnly),
    },
  ];
}