"""Keep packaged application settings outside the read-only app bundle."""
from dataclasses import dataclass
from pathlib import Path
import os
import sys


@dataclass(frozen=True)
class AppPaths:
    data_dir: Path
    config_dir: Path
    packaged: bool

    @classmethod
    def choose(cls, data_dir, project_root, *, packaged=None):
        packaged = bool(getattr(sys, "frozen", False)) if packaged is None else packaged
        data_dir = Path(data_dir)
        return cls(data_dir, data_dir if packaged else Path(project_root), packaged)

    @property
    def connections(self):
        return self.config_dir / ".env"

    @property
    def repositories(self):
        return self.config_dir / "repositories.json"

    def initialize(self):
        if not self.packaged:
            return
        self.config_dir.mkdir(parents=True, exist_ok=True)
        template = Path(__file__).parent / "resources" / "connections.example"
        # Never replace an existing configuration, even an empty one.
        try:
            fd = os.open(self.connections, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            return
        try:
            with os.fdopen(fd, "w") as stream:
                stream.write(template.read_text())
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            self.connections.unlink(missing_ok=True)
            raise
