"""Summarize readable and reviewable pages."""

def check(evidence):
    pages = evidence["pages"]
    return {
        "readable_pages": sum(any(c.isalnum() for c in page["text"]) for page in pages),
        "native_with_text": sum(not page["ocr"] and any(c.isalnum() for c in page["text"])
                                for page in pages),
        "ocr_pages": [page["page_no"] for page in pages if page["ocr"]],
        "review_pages": [page["page_no"] for page in pages if page["warnings"]],
    }
