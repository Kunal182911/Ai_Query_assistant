from django.db import models


class AIConversation(models.Model):
    """Stores the conversation context with the AI model."""
    session_id = models.CharField(max_length=255, unique=True)
    messages_json = models.TextField(blank=True, default='[]')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f"Session {self.session_id} ({self.created_at})"