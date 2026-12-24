"""Phone number cleaning and validation."""

import re

from django.core.exceptions import ValidationError

SEPARATORS = re.compile(r'[\s().-]')
PH_MOBILE = re.compile(r'(?:\+?63|0)?(9[0-9]{9})')
INTERNATIONAL = re.compile(r'\+[1-9][0-9]{7,14}')


def normalize_phone(value):
    """Return a number as +639XXXXXXXXX (or +country format), or raise.

    0917 123 4567, 639171234567 and +63 917-123-4567 all become
    +639171234567, so one person is never stored under two spellings.
    """
    number = SEPARATORS.sub('', value or '')

    match = PH_MOBILE.fullmatch(number)
    if match:
        return f'+63{match.group(1)}'

    # Any other +63 number is a landline or has the wrong number of digits.
    if INTERNATIONAL.fullmatch(number) and not number.startswith('+63'):
        return number

    raise ValidationError(
        'Enter a valid mobile number, like 0917 123 4567 or +63 917 123 4567.',
        code='invalid_phone',
    )
