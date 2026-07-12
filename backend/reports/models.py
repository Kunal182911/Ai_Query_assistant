from django.db import models


class ReportTemplate(models.Model):
    """Stores report template configurations."""
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default='')
    config_json = models.TextField(blank=True, default='{}')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class ScheduledReport(models.Model):
    """Stores report scheduling configuration."""
    name = models.CharField(max_length=255)
    report_type = models.CharField(max_length=50, default='chart')
    config_json = models.TextField(blank=True, default='{}')
    cron_expression = models.CharField(max_length=100, blank=True, default='')
    recipients_json = models.TextField(blank=True, default='[]')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name