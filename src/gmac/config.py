from __future__ import annotations

import os
import tomllib
from pathlib import Path

import tomli_w
from platformdirs import user_config_dir
from pydantic import BaseModel, Field, ValidationError

from .models import Source


def config_path() -> Path:
    override = os.environ.get("GMAC_CONFIG")
    return Path(override) if override else Path(user_config_dir("gmac")) / "config.toml"


def _key(s: Source) -> tuple[str, str, str]:
    return (s.provider, (s.host or "").lower(), s.name.lower())


class ConfigError(ValueError):
    """config.toml exists but cannot be used."""


class Config(BaseModel):
    sources: list[Source] = Field(default_factory=list)
    roots: list[str] = Field(default_factory=lambda: ["~/src"])  # where to look for local clones

    @classmethod
    def load(cls, path: Path | None = None) -> Config:
        path = path or config_path()
        if not path.exists():
            return cls()
        try:
            return cls.model_validate(tomllib.loads(path.read_text()))
        except (tomllib.TOMLDecodeError, ValidationError, UnicodeDecodeError) as e:
            raise ConfigError(f"cannot read {path}: {e}") from e

    def save(self, path: Path | None = None) -> Path:
        path = path or config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(tomli_w.dumps(self.model_dump(mode="json", exclude_none=True)))
        return path

    def add(self, source: Source) -> None:
        if not any(_key(s) == _key(source) for s in self.sources):
            self.sources.append(source)

    def remove(self, name: str, provider: str | None = None) -> bool:
        before = len(self.sources)
        self.sources = [
            s
            for s in self.sources
            if not (s.name.lower() == name.lower() and provider in (None, s.provider))
        ]
        return len(self.sources) != before
