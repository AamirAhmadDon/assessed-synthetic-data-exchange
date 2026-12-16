"""File lifecycle signals for generated datasets."""

from __future__ import annotations

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.synthesis.models import SyntheticDataset


@receiver(post_delete, sender=SyntheticDataset)
def delete_synthetic_dataset_file(
    sender: type, instance: SyntheticDataset, **kwargs
) -> None:
    """Delete the private generated file after the database row is removed."""
    if not instance.file or not instance.file.name:
        return
    storage = instance.file.storage
    name = instance.file.name
    transaction.on_commit(lambda: storage.delete(name))
