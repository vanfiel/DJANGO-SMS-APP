from django.contrib import admin

from .models import Contact, SMSMessage


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ['name', 'phone', 'created_at']
    search_fields = ['name', 'phone']


@admin.register(SMSMessage)
class SMSMessageAdmin(admin.ModelAdmin):
    list_display = ['recipient', 'status', 'parts', 'is_demo', 'created_at']
    list_filter = ['status', 'is_demo']
    search_fields = ['recipient', 'body']
