"""Work out how many SMS parts a message uses.

Plain text (the GSM-7 alphabet) fits 160 characters in one SMS. A single emoji
or other special character switches the whole message to Unicode, which fits
only 70. Longer messages are split, and each part loses a little space to the
data that joins them again.

static/sms_app/app.js repeats this rule for the live counter.
"""

from math import ceil

MAX_LENGTH = 480

GSM_BASIC = set(
    '@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !"#¤%&\'()*+,-./0123456789:;<=>?'
    '¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà'
)
GSM_EXTENDED = set('^{}\\[~]|€')  # each of these takes two spaces


def count_parts(text):
    if not text:
        return 0
    if all(char in GSM_BASIC or char in GSM_EXTENDED for char in text):
        units = len(text) + sum(char in GSM_EXTENDED for char in text)
        single, joined = 160, 153
    else:
        units = len(text.encode('utf-16-le')) // 2
        single, joined = 70, 67
    return 1 if units <= single else ceil(units / joined)
