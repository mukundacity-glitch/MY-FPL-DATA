from pathlib import Path
from hashlib import sha256

def source_text(name):
    data = Path(__file__).with_name("numeric.txt").read_bytes()
    if name != "player" or sha256(data).hexdigest() != "776ab3095dc61f5bd61662c92fdbf5cec497100a1cc3782039982d0edc9e5849":
        raise ValueError("Unexpected mathematical source")
    return data.decode("utf8")
