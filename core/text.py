import unicodedata


def strip_accents(text: str) -> str:
    """ "Çfarë ëndrre" -> "Cfare endrre", like Postgres unaccent does for Albanian."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))
