"""Public SynaptGlyph/1: reversible display encoding, not cryptography."""
ALPHABET = "○●◐◑◇◆△▲▽▼□■⊕⊗⊙⊞"
VALUE = {glyph: i for i, glyph in enumerate(ALPHABET)}
MAX_BYTES = 262144

def encode(text):
    if not isinstance(text, str):
        raise TypeError("Expected text")
    raw = text.encode("utf-8", errors="strict")
    if len(raw) > MAX_BYTES:
        raise ValueError("Text exceeds display codec limit")
    return " ".join(ALPHABET[b >> 4] + ALPHABET[b & 15] for b in raw)

def decode(glyphs):
    if not isinstance(glyphs, str):
        raise TypeError("Expected glyph string")
    if glyphs == "":
        return ""
    if len(glyphs) > MAX_BYTES * 3 - 1:
        raise ValueError("Encoded text exceeds display codec limit")
    result = bytearray()
    for pair in glyphs.split(" "):
        if len(pair) != 2 or any(c not in VALUE for c in pair):
            raise ValueError("Invalid glyph pair")
        result.append((VALUE[pair[0]] << 4) | VALUE[pair[1]])
    return result.decode("utf-8", errors="strict")
