import hashlib
import shutil
import tempfile
import urllib.request
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from cosmocritica.core.ephemeris import DE440S_SHA256, DE440S_URLS, kernel_path


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class Command(BaseCommand):
    help = "Download NASA JPL's DE440s planetary ephemeris (1849–2150) and verify its SHA-256."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Re-download even if present.")

    def handle(self, *args, force: bool = False, **options):
        target = kernel_path()
        if target.exists() and not force:
            actual = sha256_of(target)
            if actual == DE440S_SHA256:
                self.stdout.write(self.style.SUCCESS(f"Ephemeris already present and verified: {target}"))
                return
            raise CommandError(f"{target} exists but its SHA-256 is {actual}; rerun with --force.")

        target.parent.mkdir(parents=True, exist_ok=True)
        last_error: Exception | None = None
        for url in DE440S_URLS:
            self.stdout.write(f"Downloading {url} …")
            try:
                with tempfile.NamedTemporaryFile(dir=target.parent, delete=False, suffix=".part") as tmp:
                    with urllib.request.urlopen(url, timeout=60) as response:
                        shutil.copyfileobj(response, tmp, length=1 << 20)
                    tmp_path = Path(tmp.name)
            except OSError as exc:
                last_error = exc
                self.stderr.write(f"  failed: {exc}")
                continue
            actual = sha256_of(tmp_path)
            if actual != DE440S_SHA256:
                tmp_path.unlink(missing_ok=True)
                raise CommandError(f"Checksum mismatch for {url}: {actual}")
            tmp_path.replace(target)
            self.stdout.write(self.style.SUCCESS(f"Saved and verified {target}"))
            return
        raise CommandError(f"Could not download the ephemeris: {last_error}")
