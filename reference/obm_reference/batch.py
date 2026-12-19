"""One migration batch from validation to reconciliation."""

from __future__ import annotations

from dataclasses import dataclass

from .journals import Journal, build_journals
from .model import Dataset
from .posting import Books, post_all
from .reconciliation import Reconciliation, reconcile
from .validation import Validation, validate


class BatchError(Exception):
    pass


@dataclass
class Batch:
    data: Dataset
    validation: Validation | None = None
    journals: dict[str, Journal] | None = None

    def validate(self) -> Validation:
        self.validation = validate(self.data)
        return self.validation

    def create_journals(self) -> dict[str, Journal]:
        """All or nothing, once. Validation is repeated so a changed row cannot slip through."""
        if self.journals is not None:
            raise BatchError("journals were already created for this batch")
        if not self.validate().passed:
            raise BatchError("batch did not pass: " + ", ".join(self.validation.gates))
        self.journals = build_journals(self.data, self.validation)
        return self.journals


@dataclass
class RunResult:
    batch: Batch
    books: Books | None = None
    reconciliation: Reconciliation | None = None


def run(data: Dataset) -> RunResult:
    """Validate, create the journals, post them as a finance user would, reconcile."""
    batch = Batch(data)
    if not batch.validate().passed:
        return RunResult(batch)
    journals = batch.create_journals()
    books = post_all(journals, data)
    return RunResult(batch, books, reconcile(data, batch.validation, journals, books))
