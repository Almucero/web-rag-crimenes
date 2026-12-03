"""Pruebas unitarias y de integración ligera del Observatorio INE RAG."""

from __future__ import annotations

import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.openwebui_client import _extract_sources
from app.stats_summary import get_dataset_overview
from scripts.prepare_knowledge import fmt_float, fmt_int, pearson_corr, slugify_territory

ROOT_DIR = Path(__file__).resolve().parent.parent


class TestKnowledgePreprocessing(unittest.TestCase):
    def test_formatting_helpers(self) -> None:
        self.assertEqual(fmt_int(5542932), "5.542.932")
        self.assertEqual(fmt_float(50.9, 1), "50,9")
        self.assertEqual(slugify_territory("01 Andalucía"), "01_andalucia")

    def test_pearson_correlation(self) -> None:
        self.assertAlmostEqual(pearson_corr([1.0, 2.0, 3.0], [2.0, 4.0, 6.0]), 1.0, places=5)
        self.assertAlmostEqual(pearson_corr([1.0, 2.0, 3.0], [6.0, 4.0, 2.0]), -1.0, places=5)

    def test_generated_knowledge_files_exist(self) -> None:
        docs = list((ROOT_DIR / "data" / "knowledge").glob("*.md"))
        self.assertEqual(len(docs), 22)


class TestAppEndpoints(unittest.TestCase):
    def test_dataset_overview_kpis(self) -> None:
        ov = get_dataset_overview()
        self.assertEqual(ov["datasets"]["extranjeros_rows"], 205500)
        self.assertEqual(ov["datasets"]["criminalidad_rows"], 560)
        self.assertEqual(ov["kpis"]["extranjeros_2022"], 5542932)
        self.assertAlmostEqual(ov["kpis"]["tasa_criminalidad_2023"], 50.9)
        self.assertAlmostEqual(ov["kpis"]["tasa_homicidios_2023"], 0.68)

    def test_extract_sources_helper(self) -> None:
        raw = [
            {
                "source": {"name": "fallback.md"},
                "document": ["Fragmento de prueba"],
                "metadata": [{"source": "ccaa_01_andalucia.md"}],
                "distances": [0.81234],
            }
        ]
        parsed = _extract_sources(raw)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["filename"], "ccaa_01_andalucia.md")
        self.assertEqual(parsed[0]["score"], 0.812)

    def test_fastapi_static_and_overview(self) -> None:
        client = TestClient(app)
        root_resp = client.get("/")
        self.assertEqual(root_resp.status_code, 200)
        self.assertIn("Observatorio INE", root_resp.text)

        ov_resp = client.get("/api/overview")
        self.assertEqual(ov_resp.status_code, 200)
        self.assertEqual(ov_resp.json()["kpis"]["extranjeros_2022"], 5542932)


if __name__ == "__main__":
    unittest.main()
