"""Everything that talks to the SMS provider.

Views call send_sms() and fetch_status(). They never see the API key, and they
only receive errors that are safe to show on screen.
"""

import logging
import time
import uuid

import requests
from django.conf import settings

from .models import SMSMessage

logger = logging.getLogger(__name__)
Status = SMSMessage.Status

PLACEHOLDER_KEY = 'your-textbee-api-key'


class SMSError(Exception):
    """A sending problem, worded for the person using the app."""

    def __init__(self, message, maybe_sent=False, code=None):
        super().__init__(message)
        self.code = code  # HTTP status from the provider, if it answered
        # True when the provider may have accepted the text before we lost touch.
        self.maybe_sent = maybe_sent


def is_demo():
    return settings.SMS_PROVIDER == 'demo'


def is_configured():
    key = settings.TEXTBEE_API_KEY
    return is_demo() or bool(key and key != PLACEHOLDER_KEY)


def send_sms(recipient, message, sim_slot=None):
    """Submit one text and return the provider's batch ID.

    A normal return means "accepted by the provider", not "delivered".
    The ID can be blank if the provider accepted the text without one.
    sim_slot is 0 for SIM 1, 1 for SIM 2, or None for the phone's default SIM.
    """
    if is_demo():
        return f'demo-{int(time.time())}-{uuid.uuid4().hex[:8]}'

    payload = {'recipients': [recipient], 'message': message}
    if settings.TEXTBEE_DEVICE_ID:
        payload['deviceId'] = settings.TEXTBEE_DEVICE_ID
    if sim_slot is not None:
        payload['simSlotIndex'] = sim_slot

    try:
        data = _request('POST', '/gateway/send-sms', json=payload).get('data')
    except SMSError as error:
        if error.code == 400 and sim_slot is not None:
            raise SMSError(
                f'TextBee rejected this message. Check that SIM {sim_slot + 1} is in the phone '
                'and that the TextBee app is up to date, or send from Phone default.'
            ) from None
        raise
    if not isinstance(data, dict) or data.get('success') is False:
        raise SMSError('TextBee did not accept this message. Check your TextBee dashboard.')
    return str(data.get('smsBatchId') or '')


def fetch_status(batch_id):
    """Return (status, error) for a submitted text, or (None, '') if not listed yet."""
    if batch_id.startswith('demo-'):
        return _demo_status(batch_id), ''

    rows = _request('GET', '/gateway/messages', params={'smsBatchId': batch_id}).get('data')
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return None, ''

    row = rows[0]
    status = row.get('status')
    if status == 'cancelled':
        return Status.FAILED, 'The message was cancelled in TextBee.'
    if status not in Status.values:
        return Status.UNKNOWN, ''
    if status == Status.FAILED:
        reason = row.get('errorMessage') or 'The gateway phone could not send this text.'
        return status, str(reason)[:300]
    return status, ''


def _request(method, path, **kwargs):
    if not is_configured():
        raise SMSError('No TextBee API key is set. Add TEXTBEE_API_KEY to your .env file, then restart the server.')
    if not settings.TEXTBEE_API_KEY.isascii():
        raise SMSError('The TextBee API key contains invalid characters. Copy it again into .env.')

    try:
        response = requests.request(
            method,
            settings.TEXTBEE_BASE_URL + path,
            headers={'x-api-key': settings.TEXTBEE_API_KEY},
            timeout=settings.SMS_TIMEOUT_SECONDS,
            **kwargs,
        )
    except requests.ConnectTimeout:
        raise SMSError('Could not reach TextBee. Check your internet connection and try again.') from None
    except requests.Timeout:
        raise SMSError(
            'TextBee took too long to answer, so the text may or may not have been sent. '
            'Check the gateway phone before sending again.',
            maybe_sent=True,
        ) from None
    except requests.ConnectionError:
        raise SMSError('Could not reach TextBee. Check your internet connection and try again.') from None
    except requests.RequestException:
        raise SMSError('The request to TextBee could not be completed.') from None

    if not response.ok:
        # Log only the code. The full response stays out of the page and the log.
        logger.warning('TextBee answered %s for %s %s', response.status_code, method, path)
        raise SMSError(_explain(response.status_code), code=response.status_code)

    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise SMSError('TextBee sent a reply this app could not read. Check the gateway phone before sending again.', maybe_sent=True)
    return body


def _explain(code):
    if code in (401, 403):
        return 'TextBee rejected the API key. Create a new key in your dashboard and update .env.'
    if code == 429:
        return 'You reached your TextBee sending limit. Nothing was sent. Try again later.'
    if code >= 500:
        return 'TextBee is having problems right now. Try again in a few minutes.'
    return (
        'TextBee rejected this message. Check that your email is verified, '
        'your phone is enabled in TextBee, and the number is correct.'
    )


def _demo_status(batch_id):
    """Walk a simulated text through each stage, four seconds apart."""
    age = time.time() - int(batch_id.split('-')[1])
    stages = [Status.PENDING, Status.DISPATCHED, Status.SENT, Status.DELIVERED]
    return stages[min(int(age // 4), 3)]
