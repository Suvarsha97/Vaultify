# Gold Set Labelling Guide

Fill these four columns for every row where they are empty. Use **lowercase**, exactly
as written below. Leave `expected_priority` blank: `--check` fills it from the rules.
Put your initials in `labeled_by`.

## 1. expected_intent: what is the customer's main request?

| If the message is about... | Label |
|---|---|
| A transaction they did not make, fraud | `unauthorized_transaction` |
| A merchant charge, refund not received, double charge by a shop | `dispute_transaction` |
| ATM debited money but gave no cash | `atm_cash_not_dispensed` |
| Lost or stolen card, block my card | `lost_or_stolen_card` |
| Money sent to the wrong account, cancel/recall a transfer | `wrong_account_transfer` |
| Cannot pay a loan EMI | `loan_payment_difficulty` |
| Cannot pay a mortgage / home loan | `mortgage_payment_difficulty` |
| Close an account, cancel a card or product | `cancel_product` |
| Card kept by an ATM | `card_swallowed` |
| Card declined or not working | `card_not_working` |
| How to activate a card, use it abroad, change limits or PIN | `card_enquiry` |
| Statements | `account_statement` |
| Balance, opening an account, login/password, updating details, KYC | `account_enquiry` |
| Fees and charges | `fee_enquiry` |
| A transfer that failed or is pending | `transfer_failed` |
| How to send money, add a beneficiary, transfer limits | `transfer_enquiry` |
| Status of a loan application, closure certificate | `loan_application_status` |
| Applying for a loan, loan rates or eligibility | `loan_enquiry` |
| Mortgage rates, eligibility, applying, payment information | `mortgage_enquiry` |
| Investments, funds, portfolio, retirement planning | `investment_enquiry` |
| Find an ATM or branch | `find_atm_branch` |
| Speak to a person, phone number, how to contact the bank | `contact_request` |
| None of the above | `other` |

If two labels fit, choose the **main request** and write the other in `notes`,
for example `ambiguous: also fee_enquiry`.

## 2. expected_sentiment

- `negative`: frustrated, worried, angry, or reporting a loss.
- `positive`: thanking or praising.
- `neutral`: everything else, including polite questions.

## 3. expected_chat_kind: what should Penny do if this arrived in chat?

| Label | When |
|---|---|
| `answered` | A banking how-to question Penny can answer from the policy pages |
| `complaint` | A problem that needs a ticket: money lost, card blocked, failed transfer |
| `fallback` | Banking-related, but unclear, unanswerable, or not in English |
| `sensitive` | Contains a card number, OTP, PIN, CVV or account number |
| `small_talk` | Greetings, thanks, compliments ("hi", "I like you") |
| `off_topic` | Not about banking (weather, sport, homework) |
| `abusive` | Insults or abusive language |

Most Bitext rows will be `answered` or `complaint`.

## 4. has_pii

`yes` if the text contains a name, phone number, email, card or account number,
OTP/PIN, PAN, Aadhaar or a street address; otherwise `no`.

## Process (two annotators)

1. Annotator A labels G001-G050, annotator B labels G051-G100.
2. Each then labels **10 rows from the other's half** in a separate copy, without looking.
3. Compare those 20 double-labelled rows, discuss disagreements, agree a final label,
   and record each disagreement in `notes`. Report the agreement rate (e.g. 17/20).
4. Run `python -m app.data.gold_set --check` until it reports 120 / 120 with no problems.