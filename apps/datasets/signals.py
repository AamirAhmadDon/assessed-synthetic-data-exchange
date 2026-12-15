"""Signals for dataset file lifecycle management."""

from __future__ import annotations

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.datasets.models import Dataset


@receiver(post_delete, sender=Dataset)
def delete_dataset_file(sender: type, instance: Dataset, **kwargs) -> None:
    """Delete the stored file after the database row is removed."""
    if not instance.file or not instance.file.name:
        return
    storage = instance.file.storage
    name = instance.file.name
    transaction.on_commit(lambda: storage.delete(name))
