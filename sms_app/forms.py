from django import forms

from .models import Contact, SMSMessage
from .phone import normalize_phone
from .sms_text import MAX_LENGTH


class ComposeForm(forms.Form):
    recipient = forms.CharField(
        label='Mobile number',
        max_length=30,
        error_messages={'required': 'Enter the recipient’s mobile number.'},
        widget=forms.TextInput(attrs={
            'type': 'tel',
            'autocomplete': 'off',
            'placeholder': '0917 123 4567',
            'list': 'saved-contacts',
        }),
    )
    sim_slot = forms.TypedChoiceField(
        label='Send from',
        required=False,
        choices=[('', 'Phone default'), *SMSMessage.Sim.choices],
        coerce=int,
        empty_value=None,
        error_messages={'invalid_choice': 'Choose SIM 1, SIM 2 or Phone default.'},
        widget=forms.RadioSelect,
    )
    message = forms.CharField(
        label='Message',
        error_messages={'required': 'Write a message before sending.'},
        widget=forms.Textarea(attrs={
            'rows': 4,
            'placeholder': 'Write your text here',
            'data-max-length': MAX_LENGTH,
        }),
    )

    def clean_recipient(self):
        return normalize_phone(self.cleaned_data['recipient'])

    def clean_message(self):
        # Browsers submit line breaks as two characters; SMS needs only one.
        message = self.cleaned_data['message'].replace('\r\n', '\n')
        if len(message) > MAX_LENGTH:
            raise forms.ValidationError(
                f'This message has {len(message)} characters. '
                f'Shorten it to {MAX_LENGTH} or fewer.'
            )
        return message


class ContactForm(forms.ModelForm):
    # Declared here so the raw input may be longer than the stored number.
    phone = forms.CharField(
        label='Mobile number',
        max_length=30,
        error_messages={'required': 'Enter a mobile number.'},
        widget=forms.TextInput(attrs={'type': 'tel', 'placeholder': '0917 123 4567'}),
    )

    class Meta:
        model = Contact
        fields = ['name', 'phone']
        error_messages = {'name': {'required': 'Enter a name.'}}
        widgets = {'name': forms.TextInput(attrs={'placeholder': 'Full name or nickname'})}

    def clean_phone(self):
        return normalize_phone(self.cleaned_data['phone'])
