"""Contrat facultatif avec la branche MLflow. Aucune écriture SQLite ici."""

from dataclasses import dataclass, replace
import logging
from uuid import uuid4

from .models import Analysis


@dataclass(frozen=True)
class Generation:
    generation_id: str
    plan_sha256: str
    version_dvc: str | None
    run_id: str | None = None
    suivi_mlflow: str = "en_attente"

    @classmethod
    def new(cls, digest: str, version: str | None):
        return cls(uuid4().hex, digest, version)


def track(analysis: Analysis, generation: Generation, analysis_id: str | None = None) -> Generation:
    """Créer un run ou lui rattacher l'étude. Le fournisseur déduplique par generation_id."""
    def failure(status: str):
        return replace(generation, suivi_mlflow="liaison_incomplete" if generation.run_id else status)

    try:
        from .suivi_application import suivre_etude

        # Liste blanche : ni octets CAO, ni géométries, ni noms de fichiers ou de calques privés.
        payload = {
            "generation_id": generation.generation_id,
            "analyse_id": analysis_id,
            "run_id": generation.run_id,
            "plan_sha256": generation.plan_sha256,
            "version_dvc": generation.version_dvc,
            "parametres": analysis.settings.model_dump(mode="json", exclude={"layer_overrides"}),
            "temps_secondes": analysis.elapsed,
            "variantes": [
                {"profil": v.profile, "id": v.id, "indicateurs": analysis.indicators(v)}
                for v in analysis.layouts
            ],
        }
        run_id = suivre_etude(payload)
        if run_id is None:
            return failure("desactive")
        if not isinstance(run_id, str) or not run_id.strip():
            return failure("erreur")
        if generation.run_id and run_id != generation.run_id:
            return failure("erreur")
        return replace(generation, run_id=run_id, suivi_mlflow="lie" if analysis_id else "genere")
    except ModuleNotFoundError:
        return failure("indisponible")
    except Exception as exc:
        # Un échec du fournisseur ne doit pas annuler une sauvegarde ni exposer son URI.
        logging.getLogger(__name__).warning("Suivi MLflow interrompu (%s)", type(exc).__name__)
        return failure("erreur")
