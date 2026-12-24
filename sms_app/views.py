from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import services
from .forms import ComposeForm, ContactForm
from .models import Contact, SMSMessage
from .sms_text import count_parts

Status = SMSMessage.Status

# The history tabs. Each one groups statuses that mean the same to a user.
HISTORY_TABS = {
    'all': ('All', Status.values),
    'waiting': ('In progress', [Status.PENDING, Status.DISPATCHED, Status.UNKNOWN]),
    'sent': ('Sent', [Status.SENT]),
    'delivered': ('Delivered', [Status.DELIVERED]),
    'failed': ('Failed', [Status.FAILED]),
}


def compose(request):
    if request.method == 'POST':
        form = ComposeForm(request.POST)
        if form.is_valid():
            sim_slot = form.cleaned_data['sim_slot']
            request.session['sim_slot'] = sim_slot  # remembered for the next text
            sms = _send_and_record(
                form.cleaned_data['recipient'], form.cleaned_data['message'], sim_slot
            )
            # Redirecting means a page refresh cannot send the text twice.
            return redirect('message_detail', pk=sms.pk)
    else:
        form = ComposeForm(initial=_prefill(request))

    return render(request, 'sms_app/compose.html', {
        'form': form,
        'contacts': Contact.objects.all(),
        'is_demo': services.is_demo(),
        'is_configured': services.is_configured(),
    })


def _prefill(request):
    """Fill the form from a contact (?to=ID) or an earlier message (?copy=ID)."""
    contact_id = request.GET.get('to', '')
    message_id = request.GET.get('copy', '')
    last_sim = request.session.get('sim_slot')
    if contact_id.isdecimal():
        contact = get_object_or_404(Contact, pk=contact_id)
        return {'recipient': contact.phone, 'sim_slot': last_sim}
    if message_id.isdecimal():
        sms = get_object_or_404(SMSMessage, pk=message_id)
        return {'recipient': sms.recipient, 'message': sms.body, 'sim_slot': sms.sim_slot}
    return {'sim_slot': last_sim}


def _send_and_record(recipient, body, sim_slot):
    sms = SMSMessage(
        recipient=recipient,
        body=body,
        parts=count_parts(body),
        sim_slot=sim_slot,
        is_demo=services.is_demo(),
    )
    try:
        sms.batch_id = services.send_sms(recipient, body, sim_slot)
    except services.SMSError as error:
        sms.status = Status.UNKNOWN if error.maybe_sent else Status.FAILED
        sms.error = str(error)
    sms.save()
    return sms


def message_detail(request, pk):
    sms = get_object_or_404(SMSMessage, pk=pk)
    contact = Contact.objects.filter(phone=sms.recipient).first()
    return render(request, 'sms_app/message_detail.html', {
        'sms': sms,
        'contact': contact,
        'steps': _journey(sms),
    })


def _journey(sms):
    """The stages a text passes through, marked done up to its current status."""
    stages = [
        (Status.PENDING, 'Submitted', 'TextBee accepted it'),
        (Status.DISPATCHED, 'Gateway phone', 'Your Android phone has it'),
        (Status.SENT, 'Carrier', 'The network accepted it'),
        (Status.DELIVERED, 'Delivered', 'The recipient’s phone has it'),
    ]
    order = [status for status, _, _ in stages]
    reached = order.index(sms.status) if sms.status in order else -1
    return [
        {'title': title, 'note': note, 'done': i <= reached, 'current': i == reached}
        for i, (_, title, note) in enumerate(stages)
    ]


@require_POST
def refresh_status(request, pk):
    """Ask the provider for the latest status. Used by the button and by app.js."""
    sms = get_object_or_404(SMSMessage, pk=pk)
    problem = ''
    if sms.can_refresh:
        try:
            status, error = services.fetch_status(sms.batch_id)
            if status:
                sms.status, sms.error = status, error
                sms.save()
        except services.SMSError as error:
            problem = str(error)

    if request.headers.get('Accept') == 'application/json':
        return JsonResponse({'status': sms.status, 'problem': problem})

    if problem:
        messages.error(request, f'Status not updated. {problem}')
    else:
        messages.success(request, f'Latest status: {sms.get_status_display()}.')
    return redirect('message_detail', pk=pk)


@require_POST
def delete_message(request, pk):
    get_object_or_404(SMSMessage, pk=pk).delete()
    messages.success(request, 'Message removed from history.')
    return redirect('history')


def history(request):
    query = request.GET.get('q', '').strip()
    active = request.GET.get('show', 'all')
    if active not in HISTORY_TABS:
        active = 'all'

    names = dict(Contact.objects.values_list('phone', 'name'))
    found = SMSMessage.objects.all()
    if query:
        matching = [phone for phone, name in names.items() if query.lower() in name.lower()]
        found = found.filter(
            Q(recipient__icontains=query) | Q(body__icontains=query) | Q(recipient__in=matching)
        )

    counts = dict(
        found.order_by().values_list('status').annotate(total=Count('pk'))
    )
    tabs = [
        {'key': key, 'label': label, 'count': sum(counts.get(s, 0) for s in statuses)}
        for key, (label, statuses) in HISTORY_TABS.items()
    ]

    page = Paginator(
        found.filter(status__in=HISTORY_TABS[active][1]), 10
    ).get_page(request.GET.get('page'))
    for sms in page:
        sms.contact_name = names.get(sms.recipient, '')

    return render(request, 'sms_app/history.html', {
        'page': page, 'tabs': tabs, 'active': active, 'query': query,
    })


def contacts(request):
    form = ContactForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        contact = form.save()
        messages.success(request, f'{contact.name} saved.')
        return redirect('contacts')
    return render(request, 'sms_app/contacts.html', {
        'form': form, 'contacts': Contact.objects.all(),
    })


def edit_contact(request, pk):
    contact = get_object_or_404(Contact, pk=pk)
    form = ContactForm(request.POST or None, instance=contact)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'{contact.name} saved.')
        return redirect('contacts')
    return render(request, 'sms_app/contact_edit.html', {'form': form, 'contact': contact})


@require_POST
def delete_contact(request, pk):
    contact = get_object_or_404(Contact, pk=pk)
    contact.delete()
    messages.success(request, f'{contact.name} removed.')
    return redirect('contacts')
