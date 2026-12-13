"""File-based model registry.

Layout:
  <root>/<version>/model.joblib    pipeline + explainer background + model name + stage
  <root>/<version>/metadata.json   metrics, thresholds, dataset hash, library versions
  <root>/active.json               {"enrolment": "<version>", "semester_1": "<version>"}

Model metadata is also mirrored into MongoDB (model_versions collection) by the API layer
so it can be listed and audited; the files are the source of truth for the artefacts.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import joblib


VERSION_RE = re.compile(r"^[a-z0-9_]+-\d{8}T\d{6}Z$")


class Registry:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def new_version_id(stage: str) -> str:
        return f"{stage}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"

    def _dir(self, version: str) -> Path:
        """Resolve a version directory; rejects anything that is not a version id."""
        if not VERSION_RE.match(version or ""):
            raise FileNotFoundError(version)
        return self.root / version

    def save(self, version: str, bundle: dict, metadata: dict) -> Path:
        path = self._dir(version)
        path.mkdir(parents=True, exist_ok=False)
        joblib.dump(bundle, path / "model.joblib", compress=3)
        (path / "metadata.json").write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
        return path

    def load_bundle(self, version: str) -> dict:
        return joblib.load(self._dir(version) / "model.joblib")

    def load_metadata(self, version: str) -> dict:
        return json.loads((self._dir(version) / "metadata.json").read_text(encoding="utf-8"))

    def list_versions(self) -> list[dict]:
        out = []
        for p in sorted(self.root.iterdir()):
            if p.is_dir() and (p / "metadata.json").exists():
                out.append(self.load_metadata(p.name))
        return out

    def _active_file(self) -> Path:
        return self.root / "active.json"

    def active(self) -> dict[str, str]:
        f = self._active_file()
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def activate(self, version: str) -> None:
        meta = self.load_metadata(version)  # raises if the version does not exist
        current = self.active()
        current[meta["stage"]] = version
        self._active_file().write_text(json.dumps(current, indent=2), encoding="utf-8")
