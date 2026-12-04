"""Skąd bierzemy dane ATT&CK for ICS i jak sprawdzamy, że to dokładnie ten plik.

Zawsze używamy pliku z numerem wersji (np. ics-attack-20.1.json), nigdy ics-attack.json bez
numeru: ten zmienia się przy każdym wydaniu, a razem z nim ID technik. Nową wersję dodaje się
tutaj razem z sumą SHA-256, a potem ustawia RAG_ATTACK_VERSION.

Uruchomienie: uv run python -m app.attack.source [wersja]
"""

import hashlib
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import DataError

BASE_URL = "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/ics-attack"


@dataclass(frozen=True)
class AttackRelease:
    version: str
    sha256: str

    @property
    def filename(self) -> str:
        return f"ics-attack-{self.version}.json"

    @property
    def url(self) -> str:
        return f"{BASE_URL}/{self.filename}"


ATTACK_RELEASES: dict[str, AttackRelease] = {
    "20.1": AttackRelease(
        version="20.1",
        sha256="3f6448369f9135ade84ff6437479441530d0b262f910dca991879a7146b524ff",
    ),
}


def get_release(version: str) -> AttackRelease:
    release = ATTACK_RELEASES.get(version)
    if release is None:
        known = ", ".join(sorted(ATTACK_RELEASES))
        raise DataError(f"Nieobsługiwana wersja ATT&CK: {version}. Znane wersje: {known}")
    return release


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bundle_path(data_dir: Path, version: str) -> Path:
    return data_dir / get_release(version).filename


def verify_bundle(path: Path, version: str) -> None:
    release = get_release(version)
    if not path.is_file():
        raise DataError(
            f"Brak pliku {path}. Pobierz go: uv run python -m app.attack.source {version}"
        )
    actual = sha256_of(path)
    if actual != release.sha256:
        raise DataError(
            f"Plik {path} ma inną sumę SHA-256 niż wydanie {version} "
            f"(jest {actual}, powinno być {release.sha256})"
        )


def download_bundle(data_dir: Path, version: str) -> Path:
    release = get_release(version)
    target = data_dir / release.filename
    if target.is_file() and sha256_of(target) == release.sha256:
        return target

    data_dir.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    with urllib.request.urlopen(release.url, timeout=60) as response, partial.open("wb") as out:
        while chunk := response.read(1 << 20):
            out.write(chunk)

    actual = sha256_of(partial)
    if actual != release.sha256:
        partial.unlink()
        raise DataError(f"Pobrany plik ma złą sumę SHA-256: {actual}")
    partial.replace(target)
    return target


if __name__ == "__main__":
    from app.core.config import get_settings

    settings = get_settings()
    chosen = sys.argv[1] if len(sys.argv) > 1 else settings.attack_version
    print(download_bundle(settings.data_dir, chosen))
