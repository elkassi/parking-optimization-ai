"""Du fichier versionné à la ligne SQL et au run réel de la même génération."""
import os
from pathlib import Path
import shutil

from mlflow.tracking import MlflowClient
from streamlit.testing.v1 import AppTest

from gerer_donnees import EXAMPLES, TARGET, index_dataset
from parking.dataset import write_dataset
from parking.history import get_analysis, list_analyses
from parking.suivi_application import EXPERIMENT, lire_metriques


def test_gui_traces_one_generation_across_dvc_sqlite_and_mlflow(tmp_path, monkeypatch):
    monkeypatch.delenv("P13_MLFLOW_DISABLED")
    dataset = tmp_path / TARGET.name
    write_dataset(EXAMPLES, dataset)
    shutil.copyfile(str(TARGET) + ".dvc", str(dataset) + ".dvc")
    version = index_dataset(dataset, EXAMPLES)
    ui = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=120).run()
    assert not ui.exception
    initial = ui.session_state["generation"]
    assert initial.version_dvc == version and initial.run_id
    assert list_analyses() == []
    ui.button(key="save_study").click().run()
    assert not ui.exception and ui.button(key="save_study").disabled
    saved = get_analysis(ui.session_state["saved_id"])
    run = lire_metriques(initial.run_id)
    assert run["status"] == "FINISHED"
    assert saved["suivi_mlflow"] == "lie"
    assert saved["run_id"] == run["run_id"] == initial.run_id
    assert saved["version_dvc"] == run["tags"]["version_dvc"] == version
    for field in ("analyse_id", "generation_id", "plan_sha256"):
        assert saved[field] == run["tags"][field]
    layouts = ui.session_state["result"].layouts
    assert len(layouts) == 4
    for layout in layouts:
        assert run["metrics"][f"profil_{layout.profile}_total"] == layout.count
        assert run["metrics"][f"profil_{layout.profile}_pmr"] == layout.pmr
    assert any(initial.run_id in item.value for item in ui.code)
    client = MlflowClient(tracking_uri=os.environ["MLFLOW_TRACKING_URI"])
    exp = client.get_experiment_by_name(EXPERIMENT)
    assert len(client.search_runs([exp.experiment_id])) == len(list_analyses()) == 1
