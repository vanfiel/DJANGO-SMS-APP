"""Automated tests. No real SMS is sent: the provider's replies are faked."""

from unittest.mock import Mock, patch

import requests
from django.core.exceptions import ValidationError
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from . import services
from .models import Contact, SMSMessage
from .phone import normalize_phone
from .sms_text import count_parts

API_KEY = 'test-key-not-real'


def reply(status=200, body=None):
    response = Mock(status_code=status, ok=status < 400)
    response.json.return_value = body
    return response


ACCEPTED = {'data': {'success': True, 'smsBatchId': 'batch-1', 'recipientCount': 1}}


class PhoneTests(SimpleTestCase):
    def test_philippine_formats_become_one_format(self):
        for value in ['09171234567', '0917 123 4567', '639171234567',
                      '+63 917-123-4567', '9171234567']:
            with self.subTest(value):
                self.assertEqual(normalize_phone(value), '+639171234567')

    def test_other_countries_are_accepted_with_plus(self):
        self.assertEqual(normalize_phone('+1 201 555 0123'), '+12015550123')

    def test_bad_numbers_are_rejected(self):
        for value in ['', 'abc', '12345', '0917123456', '091712345678',
                      '+6391712345', '0917123456a', '٠٩١٧١٢٣٤٥٦٧']:
            with self.subTest(value), self.assertRaises(ValidationError):
                normalize_phone(value)


class PartsTests(SimpleTestCase):
    def test_plain_text(self):
        self.assertEqual(count_parts('a' * 160), 1)
        self.assertEqual(count_parts('a' * 161), 2)
        self.assertEqual(count_parts('a' * 307), 3)

    def test_emoji_shrinks_the_limit(self):
        self.assertEqual(count_parts('😀' * 35), 1)
        self.assertEqual(count_parts('😀' * 36), 2)

    def test_extended_characters_count_twice(self):
        self.assertEqual(count_parts('€' * 81), 2)


@override_settings(SMS_PROVIDER='textbee', TEXTBEE_API_KEY=API_KEY, TEXTBEE_DEVICE_ID='')
class SendingTests(TestCase):
    def send(self, recipient='09171234567', message='Hello'):
        return self.client.post(
            reverse('compose'), {'recipient': recipient, 'message': message}, follow=True
        )

    def test_valid_message_is_submitted_but_not_called_delivered(self):
        with patch('sms_app.services.requests.request', return_value=reply(200, ACCEPTED)) as call:
            page = self.send()
        self.assertEqual(call.call_args.kwargs['json'],
                         {'recipients': ['+639171234567'], 'message': 'Hello'})
        self.assertEqual(call.call_args.kwargs['headers'], {'x-api-key': API_KEY})
        self.assertEqual(SMSMessage.objects.get().status, 'pending')
        self.assertContains(page, 'Message submitted')
        self.assertContains(page, 'Delivery is not confirmed yet')
        self.assertNotContains(page, 'Message delivered')

    def test_invalid_input_never_reaches_the_provider(self):
        cases = [
            ('', 'Hello', 'Enter the recipient’s mobile number.'),
            ('09171234567', '', 'Write a message before sending.'),
            ('09171234567', '   ', 'Write a message before sending.'),
            ('12345', 'Hello', 'Enter a valid mobile number'),
            ('09171234567', 'a' * 481, 'Shorten it to 480 or fewer.'),
        ]
        with patch('sms_app.services.requests.request') as call:
            for recipient, message, expected in cases:
                with self.subTest(expected):
                    self.assertContains(self.send(recipient, message), expected)
        call.assert_not_called()
        self.assertFalse(SMSMessage.objects.exists())

    def test_chosen_sim_is_sent_recorded_and_remembered(self):
        for choice, expected, label in [('0', 0, 'SIM 1'), ('1', 1, 'SIM 2')]:
            with self.subTest(label), \
                    patch('sms_app.services.requests.request', return_value=reply(200, ACCEPTED)) as call:
                page = self.client.post(reverse('compose'), {
                    'recipient': '09171234567', 'message': 'Hello', 'sim_slot': choice}, follow=True)
                self.assertEqual(call.call_args.kwargs['json']['simSlotIndex'], expected)
                self.assertEqual(SMSMessage.objects.first().sim_slot, expected)
                self.assertContains(page, f'<dd>{label}</dd>')
                form = self.client.get(reverse('compose')).context['form']
                self.assertEqual(form.initial['sim_slot'], expected)

    def test_phone_default_sends_no_sim(self):
        with patch('sms_app.services.requests.request', return_value=reply(200, ACCEPTED)) as call:
            page = self.send()
        self.assertNotIn('simSlotIndex', call.call_args.kwargs['json'])
        self.assertContains(page, 'Phone default SIM')

    def test_unknown_sim_is_refused(self):
        with patch('sms_app.services.requests.request') as call:
            page = self.client.post(reverse('compose'), {
                'recipient': '09171234567', 'message': 'Hello', 'sim_slot': '5'})
        call.assert_not_called()
        self.assertContains(page, 'Choose SIM 1, SIM 2 or Phone default.')

    def test_rejected_sim_is_explained(self):
        with self.assertLogs('sms_app.services', 'WARNING'), \
                patch('sms_app.services.requests.request', return_value=reply(400, {})):
            page = self.client.post(reverse('compose'), {
                'recipient': '09171234567', 'message': 'Hello', 'sim_slot': '1'}, follow=True)
        self.assertContains(page, 'Check that SIM 2 is in the phone')

    def test_missing_credentials(self):
        for key in ['', services.PLACEHOLDER_KEY]:
            with self.subTest(key), override_settings(TEXTBEE_API_KEY=key), \
                    patch('sms_app.services.requests.request') as call:
                self.assertContains(self.send(), 'No TextBee API key is set')
                call.assert_not_called()

    def test_provider_errors_are_explained_without_leaking_details(self):
        cases = {401: 'rejected the API key', 400: 'rejected this message',
                 429: 'sending limit', 503: 'having problems'}
        for code, expected in cases.items():
            with self.subTest(code), self.assertLogs('sms_app.services', 'WARNING') as log, \
                    patch('sms_app.services.requests.request',
                          return_value=reply(code, {'error': 'internal-detail'})):
                page = self.send()
                self.assertContains(page, expected)
                self.assertNotContains(page, API_KEY)
                self.assertNotContains(page, 'internal-detail')
                self.assertNotIn(API_KEY, ''.join(log.output))
                self.assertEqual(SMSMessage.objects.first().status, 'failed')

    def test_no_internet(self):
        with patch('sms_app.services.requests.request', side_effect=requests.ConnectionError):
            self.assertContains(self.send(), 'Check your internet connection')
        self.assertEqual(SMSMessage.objects.get().status, 'failed')

    def test_timeout_is_unconfirmed_not_failed(self):
        with patch('sms_app.services.requests.request', side_effect=requests.ReadTimeout):
            self.assertContains(self.send(), 'may or may not have been sent')
        self.assertEqual(SMSMessage.objects.get().status, 'unknown')

    def test_unreadable_reply(self):
        response = reply(200)
        response.json.side_effect = ValueError
        with patch('sms_app.services.requests.request', return_value=response):
            self.assertContains(self.send(), 'could not read')

    def test_message_text_is_escaped(self):
        with patch('sms_app.services.requests.request', return_value=reply(200, ACCEPTED)):
            page = self.send(message='<script>alert(1)</script>')
        self.assertNotContains(page, '<script>alert(1)')

    def test_csrf_token_is_required(self):
        response = Client(enforce_csrf_checks=True).post(
            reverse('compose'), {'recipient': '09171234567', 'message': 'Hello'})
        self.assertEqual(response.status_code, 403)

    def test_demo_mode_never_contacts_the_provider(self):
        with override_settings(SMS_PROVIDER='demo'), \
                patch('sms_app.services.requests.request') as call:
            page = self.send()
        call.assert_not_called()
        self.assertContains(page, 'Simulated in demo mode')


@override_settings(SMS_PROVIDER='textbee', TEXTBEE_API_KEY=API_KEY)
class StatusTests(TestCase):
    def setUp(self):
        self.sms = SMSMessage.objects.create(
            recipient='+639171234567', body='Hello', batch_id='batch-1')

    def refresh(self, body):
        with patch('sms_app.services.requests.request', return_value=reply(200, body)):
            page = self.client.post(reverse('refresh_status', args=[self.sms.pk]), follow=True)
        self.sms.refresh_from_db()
        return page

    def test_delivered_only_when_provider_says_so(self):
        self.refresh({'data': [{'status': 'sent'}]})
        self.assertEqual(self.sms.status, 'sent')
        self.assertContains(self.refresh({'data': [{'status': 'delivered'}]}), 'Message delivered')

    def test_failure_reason_is_shown(self):
        page = self.refresh({'data': [{'status': 'failed', 'errorMessage': 'No load'}]})
        self.assertContains(page, 'No load')

    def test_message_not_listed_yet_keeps_its_status(self):
        self.refresh({'data': []})
        self.assertEqual(self.sms.status, 'pending')

    def test_refresh_and_delete_need_post(self):
        for name in ['refresh_status', 'delete_message']:
            self.assertEqual(self.client.get(reverse(name, args=[self.sms.pk])).status_code, 405)


class HistoryAndContactTests(TestCase):
    def setUp(self):
        self.ana = Contact.objects.create(name='Ana', phone='+639171234567')
        SMSMessage.objects.create(recipient=self.ana.phone, body='Meeting at 3', status='delivered')
        SMSMessage.objects.create(recipient='+639180000000', body='Lunch?', status='failed')

    def test_search_by_contact_name_and_filter(self):
        page = self.client.get(reverse('history'), {'q': 'ana'})
        self.assertContains(page, 'Meeting at 3')
        self.assertNotContains(page, 'Lunch?')
        page = self.client.get(reverse('history'), {'show': 'failed'})
        self.assertContains(page, 'Lunch?')
        self.assertNotContains(page, 'Meeting at 3')

    def test_same_number_in_another_format_is_a_duplicate(self):
        page = self.client.post(reverse('contacts'), {'name': 'Ana 2', 'phone': '0917 123 4567'})
        self.assertContains(page, 'already saved')
        self.assertEqual(Contact.objects.count(), 1)

    def test_add_edit_delete(self):
        self.client.post(reverse('contacts'), {'name': 'Ben', 'phone': '09190000000'})
        ben = Contact.objects.get(name='Ben')
        self.client.post(reverse('edit_contact', args=[ben.pk]), {'name': 'Benjie', 'phone': ben.phone})
        ben.refresh_from_db()
        self.assertEqual(ben.name, 'Benjie')
        self.client.post(reverse('delete_contact', args=[ben.pk]))
        self.assertFalse(Contact.objects.filter(pk=ben.pk).exists())

    def test_compose_can_be_prefilled(self):
        self.assertContains(self.client.get(reverse('compose'), {'to': self.ana.pk}), 'value="+639171234567"')
        self.assertContains(self.client.get(reverse('compose'), {'copy': SMSMessage.objects.first().pk}), 'Lunch?')
