from django.urls import path

from . import views

urlpatterns = [
    path('', views.compose, name='compose'),
    path('history/', views.history, name='history'),
    path('messages/<int:pk>/', views.message_detail, name='message_detail'),
    path('messages/<int:pk>/refresh/', views.refresh_status, name='refresh_status'),
    path('messages/<int:pk>/delete/', views.delete_message, name='delete_message'),
    path('contacts/', views.contacts, name='contacts'),
    path('contacts/<int:pk>/edit/', views.edit_contact, name='edit_contact'),
    path('contacts/<int:pk>/delete/', views.delete_contact, name='delete_contact'),
]
