from django.db import models


class Dataset(models.Model):
    name = models.CharField(max_length=255)
    uploaded_file = models.FileField(upload_to="datasets/")
    table_name = models.CharField(max_length=100)
    schema_snapshot = models.JSONField(default=dict)
    cleaning_report = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class QueryLog(models.Model):
    question = models.TextField()
    question_hash = models.CharField(max_length=64, db_index=True)
    sql_generated = models.TextField(blank=True)
    result_json = models.TextField(blank=True)
    chart_path = models.CharField(max_length=500, blank=True, null=True)
    chart_type = models.CharField(max_length=50, blank=True)
    insight_text = models.TextField(blank=True)
    recommendations = models.JSONField(default=list)
    forecast_data = models.JSONField(default=dict, blank=True, null=True)
    error_message = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=20, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.question[:80]


class Report(models.Model):
    query_log = models.ForeignKey(QueryLog, on_delete=models.CASCADE)
    pdf_file = models.FileField(upload_to="reports/")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Report #{self.pk} for QueryLog #{self.query_log_id}"