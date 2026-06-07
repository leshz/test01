from django.db import models


class Invoice(models.Model):
    id = models.BigAutoField(primary_key=True)
    invoice_date = models.DateField(null=True, blank=True)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, null=True, blank=True)
    filename = models.CharField(max_length=255)
    file_hash = models.CharField(max_length=64, unique=True, db_index=True)
    s3_key = models.CharField(max_length=512)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["file_hash"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"Invoice({self.filename}, {self.file_hash[:8]})"
