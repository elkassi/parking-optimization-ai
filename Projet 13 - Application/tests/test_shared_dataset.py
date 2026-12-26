from configparser import ConfigParser
from hashlib import md5
from pathlib import Path
import re

import yaml

from parking.dataset import write_dataset


APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent


def test_team_remote_is_a_pinned_read_only_source():
    config = ConfigParser()
    config.read(ROOT / ".dvc/config", encoding="utf-8")
    assert config.get("core", "remote") == "equipe"
    remote = config['\'remote "equipe"\'']
    assert remote.getboolean("verify")
    assert re.fullmatch(
        r"https://raw\.githubusercontent\.com/elkassi/parking-optimization-ai/[0-9a-f]{40}/dvc-public",
        remote["url"],
    )


def test_public_copy_matches_the_three_synthetic_sources(tmp_path):
    pointer = yaml.safe_load((APP / "donnees/garage.json.dvc").read_text(encoding="utf-8"))
    output, = pointer["outs"]
    target = tmp_path / "garage.json"
    write_dataset(APP / "exemples", target)
    expected = target.read_bytes()
    digest = md5(expected, usedforsecurity=False).hexdigest()
    assert (output["path"], output["size"], output["md5"]) == ("garage.json", len(expected), digest)
    store = ROOT / "dvc-public/files"
    obj = store / "md5" / digest[:2] / digest[2:]
    assert obj.read_bytes() == expected
    assert [p for p in store.rglob("*") if p.is_file()] == [obj]
