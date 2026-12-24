# Padala: a Django SMS sender

Padala (Filipino for "something sent") is a Django web app for sending SMS messages through [TextBee](https://textbee.dev), which turns an Android phone into an SMS gateway.

Made for IT 120, Integrative Programming and Technologies.

## Objectives

- **Purpose:** send a text from a computer and see what really happened to it.
- **Users:** students, small groups and small organizations that need to text people from a browser.
- **SMS function:** check the number and message, submit them to TextBee, and show each stage from submission to delivery.

## Member and responsibilities

| Member | Responsibilities |
| --- | --- |
| Van Jaynard Fiel | Project setup, views and URLs, interface, forms and validation, TextBee integration, testing, documentation and demonstration |

## Main features

- Compose form for a mobile number and a message
- Validation that accepts `0917 123 4567`, `639171234567` and `+63 917-123-4567` as the same number
- A jeepney theme: the recipient appears on its signboard, tracking is drawn as its route, and the sky follows the time of day
- Live message preview, character counter and SMS part counter
- Delivery tracking: Submitted, Gateway phone, Carrier, Delivered
- SIM choice: send from SIM 1, SIM 2 or the phone's default SIM
- Message history with search and totals per status
- Contacts: add, edit, remove and text
- Demo mode for practice without sending a real SMS

## SMS workflow

1. The user opens Compose.
2. The user enters a recipient, or picks a saved contact.
3. The user chooses a SIM, writes a message and sees a preview.
4. Django validates both fields. Invalid input stays on the form with an explanation.
5. `services.py` submits the message to TextBee.
6. The result page shows success or failure, then checks for status updates.

**Submitted does not mean delivered.** The app says "Delivered" only when TextBee reports delivery.

## Technologies

- Python 3.11 or newer
- Django 5.2 (LTS)
- Requests, for calling the TextBee API
- python-dotenv, for reading `.env`
- HTML, CSS and JavaScript
- SQLite

All package versions are in `requirements.txt`. The Shrikhand and Hanken Grotesk fonts are bundled under the SIL Open Font License.

## Setup (Windows Command Prompt)

```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Create a secret key, then paste it into `.env` as `DJANGO_SECRET_KEY`:

```bat
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Create the database and start the app:

```bat
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000

## Configure TextBee

1. Create an account at [textbee.dev](https://textbee.dev) and verify your email.
2. Install the TextBee app on an Android phone with a working SIM, sign in, and allow the SMS permissions.
3. In the TextBee dashboard, generate an API key.
4. Put the key in `.env`, then restart the server.

| Variable | Meaning |
| --- | --- |
| `DJANGO_SECRET_KEY` | Long random string that Django uses for signing |
| `DJANGO_DEBUG` | `True` while developing |
| `DJANGO_ALLOWED_HOSTS` | Hosts allowed to serve the app |
| `SMS_PROVIDER` | `textbee` for real SMS, `demo` for simulated sending |
| `TEXTBEE_API_KEY` | Your private TextBee key |
| `TEXTBEE_DEVICE_ID` | Optional. Leave blank to use your default device |

## Security

- Credentials live only in `.env`, which `.gitignore` excludes.
- Every form uses Django's CSRF protection.
- Django templates escape message text, so HTML in a message is never run.
- Provider errors are translated. API keys and raw responses never reach the page or the log.
- Text only people who agreed to receive a test.

## Project structure

```
sms_project/
  manage.py
  requirements.txt
  .env.example
  sms_project/          settings and main URLs
  sms_app/
    models.py           Contact and SMSMessage tables
    forms.py            form fields and validation
    phone.py            phone number rules
    sms_text.py         SMS part counting
    services.py         all communication with TextBee
    views.py            page logic
    urls.py             page addresses
    tests.py            automated tests
    templates/sms_app/  HTML pages
    static/sms_app/     CSS, JavaScript, icon and fonts
```

## Testing

Run the automated tests. They fake TextBee's replies, so they send no SMS and need no API key:

```bat
python manage.py test
```

Result: 28 tests, all passed (Python 3.13, Django 5.2).

Manual results:

| Test case | Expected result | Actual result | Date |
| --- | --- | --- | --- |
| Valid number and message | Message is submitted and the status is shown | Passed. "Hello World" was sent through SIM 2 and arrived on the test phone at 11:48 AM | December 24, 2026 |
| Empty phone number | Form asks for a number | Passed. Showed "Enter the recipient's mobile number." | December 24, 2026 |
| Empty message | Form asks for a message | Passed. Showed "Write a message before sending." | December 24, 2026 |
| Invalid number (`12345`) | Form asks for a valid number | Passed. Showed "Enter a valid mobile number, like 0917 123 4567" | December 24, 2026 |
| Missing API key | Clear error that does not show the key | Passed. Showed "No TextBee API key is set." A wrong key is covered by the automated tests | December 24, 2026 |
| No internet connection | Clear connection error | Passed. Showed "Could not reach TextBee. Check your internet connection and try again." | December 24, 2026 |
| Successful TextBee reply | Submitted, not "delivered" | Passed. Showed "Sent to the carrier" and "Delivery is not confirmed yet" | December 24, 2026 |

## Known limitations

- There is no login, so run it only on your own computer.
- Sends to one recipient at a time.
- The gateway phone must be on, online and able to send SMS.
- Choosing a SIM needs a recent TextBee app. The choice follows the slot, so swapping the cards changes which number sends.
- Some carriers never report delivery, so a received text can stay at "Sent to carrier".
- TextBee's plan limits apply, along with your SIM's regular SMS charges.
