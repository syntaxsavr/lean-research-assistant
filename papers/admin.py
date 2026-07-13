from django.contrib import admin

from .models import ChatMessage, MemoryEntry, MetricRecord, Paper, Reference, Tag

admin.site.register([Paper, Tag, Reference, MemoryEntry, ChatMessage, MetricRecord])
