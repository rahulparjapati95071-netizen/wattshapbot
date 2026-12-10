"""Model and prompt artifact registry with baseline gating and rollback support."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import pickle
from typing import Any


DEFAULT_REGISTRY_DIR = Path(__file__).resolve().parents[1] / "data" / "model_registry"


@dataclass(frozen=True)
class ModelArtifactRecord:
    model_name: str
    version: str
    artifact_path: str
    baseline_score: float
    eval_score: float
    approved_by_human: bool
    is_active: bool
    created_at: str
    metadata: dict[str, Any] = field(default_factory=dict)


class ModelRegistry:
    """Versioned model registry supporting baseline-beating checks and instant rollback."""

    def __init__(self, registry_dir: Path | str = DEFAULT_REGISTRY_DIR) -> None:
        self.registry_dir = Path(registry_dir)
        self.manifest_path = self.registry_dir / "manifest.json"

    def _load_manifest(self) -> dict[str, Any]:
        if not self.manifest_path.is_file():
            return {"active": {}, "records": []}
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {"active": {}, "records": []}
        except Exception:
            return {"active": {}, "records": []}

    def _save_manifest(self, data: dict[str, Any]) -> None:
        self.registry_dir.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def register_model(
        self,
        *,
        model_name: str,
        version: str,
        model_obj: Any,
        baseline_score: float,
        eval_score: float,
        approved_by_human: bool = False,
        metadata: dict[str, Any] | None = None,
    ) -> ModelArtifactRecord:
        self.registry_dir.mkdir(parents=True, exist_ok=True)
        artifact_file = self.registry_dir / f"{model_name}_{version}.pkl"
        with artifact_file.open("wb") as fh:
            pickle.dump(model_obj, fh)

        can_activate = bool(approved_by_human and eval_score > baseline_score)
        manifest = self._load_manifest()
        records: list[dict[str, Any]] = manifest.setdefault("records", [])
        if can_activate:
            for r in records:
                if r.get("model_name") == model_name:
                    r["is_active"] = False
            manifest.setdefault("active", {})[model_name] = version

        rec = ModelArtifactRecord(
            model_name=model_name,
            version=version,
            artifact_path=str(artifact_file),
            baseline_score=round(baseline_score, 4),
            eval_score=round(eval_score, 4),
            approved_by_human=approved_by_human,
            is_active=can_activate,
            created_at=datetime.now(timezone.utc).isoformat(),
            metadata=metadata or {},
        )
        records.append(asdict(rec))
        self._save_manifest(manifest)
        return rec

    def rollback_model(self, *, model_name: str, target_version: str) -> bool:
        manifest = self._load_manifest()
        found = False
        for rec in manifest.get("records", []):
            if rec.get("model_name") == model_name:
                is_target = rec.get("version") == target_version
                rec["is_active"] = is_target
                if is_target:
                    found = True
        if found:
            manifest.setdefault("active", {})[model_name] = target_version
            self._save_manifest(manifest)
        return found

    def get_active_version(self, model_name: str) -> str | None:
        manifest = self._load_manifest()
        return manifest.get("active", {}).get(model_name)

    def load_active_model(self, model_name: str) -> Any | None:
        manifest = self._load_manifest()
        active_ver = manifest.get("active", {}).get(model_name)
        if not active_ver:
            return None
        for rec in reversed(manifest.get("records", [])):
            if rec.get("model_name") == model_name and rec.get("version") == active_ver:
                p = Path(rec["artifact_path"])
                if p.is_file():
                    with p.open("rb") as fh:
                        return pickle.load(fh)
        return None
