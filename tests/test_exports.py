"""Exercise the real Streamlit download callback and inspect the in-memory ZIP."""
import csv
import json
from io import BytesIO, StringIO
from zipfile import ZipFile

import streamlit as st
from streamlit.testing.v1 import AppTest

from dispatch.scenario import FIELDS, validate


def test_export_archive(monkeypatch):
    downloads = {}

    def capture(label, data, file_name, *args, **kwargs):
        downloads[file_name] = data
        return False

    monkeypatch.setattr(st, "download_button", capture)
    app = AppTest.from_file("app.py", default_timeout=75).run()
    app.sidebar.radio[0].set_value("Results and Experiments").run()
    assert not app.exception and not app.error
    with ZipFile(BytesIO(downloads["dispatch.zip"])) as archive:
        assert archive.testzip() is None
        snapshot = json.loads(archive.read("scenario.json"))
        scenario = validate(snapshot["scenario"])
        assert scenario == app.session_state["data"]
        results = json.loads(archive.read("results.json"))
        assert snapshot["settings"] == results["settings"]

        def rows(name):
            return list(csv.DictReader(StringIO(archive.read(name + ".csv").decode())))

        for name in FIELDS:
            assert len(rows(name)) == len(scenario[name])
        assert len(rows("roads")) == app.session_state["graph"].number_of_edges()
        assert {row["method"] for row in rows("comparison")} == {"Greedy", "MILP"}
        for method in ("Greedy", "MILP"):
            assert results["methods"][method]["feasible"]
            for table in ("trips", "shipments", "inventory", "demand"):
                assert len(rows(method + "/" + table)) == len(results["methods"][method][table])
