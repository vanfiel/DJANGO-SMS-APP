from django.db import models


class Contact(models.Model):
    name = models.CharField(max_length=60)
    phone = models.CharField(
        max_length=16,
        unique=True,
        error_messages={'unique': 'You already saved a contact with this number.'},
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.name} ({self.phone})'


class SMSMessage(models.Model):
    """One attempt to send a text, whether or not it worked."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Submitted'
        DISPATCHED = 'dispatched', 'On the gateway phone'
        SENT = 'sent', 'Sent to carrier'
        DELIVERED = 'delivered', 'Delivered'
        FAILED = 'failed', 'Failed'
        UNKNOWN = 'unknown', 'Unconfirmed'

    class Sim(models.IntegerChoices):
        # TextBee counts SIM slots from zero.
        SIM_1 = 0, 'SIM 1'
        SIM_2 = 1, 'SIM 2'

    # Statuses that can still change, so it is worth asking the provider again.
    # SENT is included because the carrier may report delivery later.
    OPEN_STATUSES = [Status.PENDING, Status.DISPATCHED, Status.SENT, Status.UNKNOWN]

    recipient = models.CharField(max_length=16)
    body = models.TextField()
    parts = models.PositiveSmallIntegerField(default=1)
    # Blank means the phone picks its own default SIM.
    sim_slot = models.PositiveSmallIntegerField(
        'SIM', choices=Sim.choices, null=True, blank=True
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING
    )
    batch_id = models.CharField(max_length=80, blank=True)
    error = models.CharField(max_length=300, blank=True)
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'SMS message'

    def __str__(self):
        return f'{self.recipient}: {self.get_status_display()}'

    @property
    def can_refresh(self):
        return bool(self.batch_id) and self.status in self.OPEN_STATUSES
