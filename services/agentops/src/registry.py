from hashlib import sha256
from pathlib import Path


def versions(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for directory in ("prompts", "rubrics"):
        digest = sha256()
        for path in sorted((root / directory).glob("*@*.md")):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
        result[directory] = digest.hexdigest()[:16]
    return result
