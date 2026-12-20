"""Web originals share the byte-preserving retrieval path with PDF originals."""

from mi.retrieval.fetcher import download


def capture(ctx, doc):
    version, _ = download(ctx, doc)
    return version
