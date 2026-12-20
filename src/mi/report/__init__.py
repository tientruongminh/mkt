"""Report writer: turns the run's evidence and its history into web-v2 reports (report.json + index.json).

    pack (deterministic evidence + history) -> analysts (one per company, in parallel)
    -> editor (whole report) -> critic (checks every claim) -> validation (code) -> quiz and cards -> export

Every number shown must come from a numbered source or from a calculation written next to it.
Anything the sources do not say is labelled as inference. Without a model the same files are built
from the data alone, so the site never goes blank.
"""
