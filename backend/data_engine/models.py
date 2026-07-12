from django.db import models


class DataSource(models.Model):
    """Tracks external database connections configured by the user."""
    name = models.CharField(max_length=255)
    db_type = models.CharField(max_length=50, default='postgresql')
    host = models.CharField(max_length=255, blank=True, default='')
    port = models.IntegerField(default=5432)
    database_name = models.CharField(max_length=255, blank=True, default='')
    username = models.CharField(max_length=255, blank=True, default='')
    password_encrypted = models.TextField(blank=True, default='')
    connection_string = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name