"""Contract tests for supported processing file extensions."""

from minirag.models.enums import ProcessingEnum


def test_processing_extensions_are_stable():
    assert {member.name: member.value for member in ProcessingEnum} == {
        "TXT": ".txt",
        "PDF": ".pdf",
    }
