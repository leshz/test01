from django.urls import path, include

urlpatterns = [
    path('api/', include('apps.access.urls')),
    path('api/', include('apps.invoices.urls')),
    path('api/', include('apps.chat.urls')),
]
