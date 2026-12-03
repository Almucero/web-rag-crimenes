"""Resumen estadístico ligero extraído de los CSV del INE para el panel contextual."""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CSV_EXTRANJEROS = ROOT_DIR / "data" / "raw" / "02005.csv"
CSV_CRIMINALIDAD = ROOT_DIR / "data" / "raw" / "61101.csv"


@lru_cache(maxsize=1)
def get_dataset_overview() -> dict:
    """Calcula métricas resumen deterministas de ambos CSV del INE."""
    crime_rows = 0
    crime_national_2023 = None
    homicide_national_2023 = None
    crime_2023_by_ccaa: list[tuple[str, float]] = []

    if CSV_CRIMINALIDAD.exists():
        with CSV_CRIMINALIDAD.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle, delimiter=";"):
                crime_rows += 1
                ccaa = row["Comunidades y Ciudades Autónomas"].strip() or "Total Nacional"
                tipo = row["Tipo de tasa"].strip()
                year = int(row["Periodo"])
                val = float(row["Total"].replace(",", "."))
                if year == 2023:
                    if ccaa == "Total Nacional" and tipo == "Tasa de criminalidad":
                        crime_national_2023 = val
                    elif ccaa == "Total Nacional" and tipo == "Tasa de homicidios":
                        homicide_national_2023 = val
                    elif ccaa != "Total Nacional" and tipo == "Tasa de criminalidad":
                        crime_2023_by_ccaa.append((ccaa, val))

    ext_rows = 0
    ext_national_2022 = None
    if CSV_EXTRANJEROS.exists():
        with CSV_EXTRANJEROS.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle, delimiter=";"):
                ext_rows += 1
                if (
                    row["Nacionalidad"].strip() == "TOTAL EXTRANJEROS"
                    and not row["Comunidades y Ciudades Autónomas"].strip()
                    and row["Sexo"].strip() == "Ambos sexos"
                    and row["Periodo"].strip() == "2022"
                ):
                    ext_national_2022 = int(row["Total"].replace(".", ""))

    crime_2023_by_ccaa.sort(key=lambda x: x[1], reverse=True)
    top_ccaa = crime_2023_by_ccaa[0] if crime_2023_by_ccaa else ("N/D", 0.0)
    low_ccaa = crime_2023_by_ccaa[-1] if crime_2023_by_ccaa else ("N/D", 0.0)

    return {
        "datasets": {
            "extranjeros_csv": "02005.csv",
            "extranjeros_rows": ext_rows,
            "extranjeros_period": "1998–2022",
            "criminalidad_csv": "61101.csv",
            "criminalidad_rows": crime_rows,
            "criminalidad_period": "2010–2023",
        },
        "kpis": {
            "extranjeros_2022": ext_national_2022,
            "tasa_criminalidad_2023": crime_national_2023,
            "tasa_homicidios_2023": homicide_national_2023,
            "mayor_criminalidad_2023": {"ccaa": top_ccaa[0], "valor": top_ccaa[1]},
            "menor_criminalidad_2023": {"ccaa": low_ccaa[0], "valor": low_ccaa[1]},
        },
        "sample_questions": [
            {
                "label": "Andalucía 2023",
                "question": "¿Cuál fue la tasa de criminalidad y de homicidios en Andalucía en 2023, y cuánta población extranjera tenía en 2022?",
            },
            {
                "label": "Nacionalidades en Cataluña",
                "question": "¿Cuántas personas extranjeras residían en Cataluña en 2022 y cuáles eran las 3 nacionalidades principales?",
            },
            {
                "label": "Ranking CCAA 2023",
                "question": "¿Qué comunidades autónomas tuvieron mayor y menor tasa de criminalidad en 2023, y qué valores registraron?",
            },
            {
                "label": "Fuera de cobertura (2025)",
                "question": "¿Cuál fue la tasa de criminalidad en España en 2025 y el precio medio del alquiler en Madrid?",
            },
        ],
    }
