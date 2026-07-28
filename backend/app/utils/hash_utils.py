import hashlib


def make_content_hash(content: str) -> str:
    if content is None:
        content = ""
    return hashlib.md5(content.encode("utf-8", errors="ignore")).hexdigest()