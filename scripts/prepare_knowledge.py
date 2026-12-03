"""Preprocesa los CSV del INE (02005.csv y 61101.csv) en documentos Markdown
estructurados y normalizados para su indexación en Open WebUI RAG.

Sigue las buenas prácticas de preprocesamiento documental:
- Reconstruye estructura legible (encabezados Markdown, listas, tablas).
- Incorpora metadatos explícitos en cada documento.
- Evita fragmentar filas sueltas de un CSV de 205.500 registros.
"""

from __future__ import annotations

import csv
import math
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"
KNOWLEDGE_DIR = ROOT_DIR / "data" / "knowledge"

CSV_EXTRANJEROS = RAW_DIR / "02005.csv"
CSV_CRIMINALIDAD = RAW_DIR / "61101.csv"

AGGREGATE_GROUPS = {
    "TOTAL EXTRANJEROS",
    "EUROPA",
    "UNIÓN EUROPEA",
    "UE(28)",
    "UE(27)",
    "UE(27_2020)",
    "UE(25)",
    "UE(15)",
    "EUROPA NO UE(27_2020)",
    "ÁFRICA",
    "AMÉRICA",
    "AMÉRICA DEL NORTE",
    "AMÉRICA CENTRAL Y CARIBE",
    "AMÉRICA DEL SUR",
    "ASIA",
    "OCEANÍA",
    "APÁTRIDAS",
}


def fmt_int(value: int) -> str:
    """Formatea un entero con separador de miles español."""
    return f"{value:,}".replace(",", ".")


def fmt_float(value: float, decimals: int = 2) -> str:
    """Formatea un decimal con coma española."""
    return f"{value:.{decimals}f}".replace(".", ",")


def slugify_territory(territory: str) -> str:
    """Genera un nombre de fichero limpio y estable para una CCAA."""
    normalized = unicodedata.normalize("NFKD", territory).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")
    return slug


def load_crime_data(path: Path) -> dict[tuple[str, str], dict[int, float]]:
    """Carga 61101.csv indexado por (territorio, tipo_tasa) -> {año: valor}."""
    data: dict[tuple[str, str], dict[int, float]] = defaultdict(dict)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            territory = row["Comunidades y Ciudades Autónomas"].strip() or "Total Nacional"
            rate_type = row["Tipo de tasa"].strip()
            year = int(row["Periodo"])
            val = float(row["Total"].replace(",", ".").strip())
            data[(territory, rate_type)][year] = val
    return data


def load_foreign_data(
    path: Path,
) -> tuple[
    dict[tuple[str, str], dict[int, int]],
    dict[tuple[str, str, int], int],
    list[str],
    list[str],
]:
    """Carga 02005.csv en estructuras compactas para totales y nacionalidades."""
    totals_by_sex: dict[tuple[str, str], dict[int, int]] = defaultdict(dict)
    both_sexes_by_nat: dict[tuple[str, str, int], int] = {}
    territories: set[str] = set()
    nationalities: set[str] = set()

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            nat = row["Nacionalidad"].strip()
            territory = row["Comunidades y Ciudades Autónomas"].strip() or "Total Nacional"
            sex = row["Sexo"].strip()
            year = int(row["Periodo"])
            value = int(row["Total"].replace(".", "").strip())

            territories.add(territory)
            nationalities.add(nat)

            if nat == "TOTAL EXTRANJEROS":
                totals_by_sex[(territory, sex)][year] = value
            if sex == "Ambos sexos":
                both_sexes_by_nat[(territory, nat, year)] = value

    ordered_territories = ["Total Nacional"] + sorted(t for t in territories if t != "Total Nacional")
    return totals_by_sex, both_sexes_by_nat, ordered_territories, sorted(nationalities)


def pearson_corr(xs: list[float], ys: list[float]) -> float:
    """Calcula la correlación lineal de Pearson entre dos series."""
    n = len(xs)
    if n < 2:
        return 0.0
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    return num / (den_x * den_y) if den_x and den_y else 0.0


def build_methodology_doc(territories: list[str], nationalities: list[str]) -> str:
    """Genera la guía metodológica y catálogo de metadatos de las fuentes INE."""
    ccaa_list = "\n".join(f"- `{t}`" for t in territories if t != "Total Nacional")
    country_count = len([n for n in nationalities if n not in AGGREGATE_GROUPS])
    return f"""# Guía Metodológica y Metadatos del Corpus Estadístico INE

- **Documento origen**: `00_guia_metodologica_y_fuentes_ine.md`
- **Categoría**: Metodología, esquema y alcance de fuentes oficiales
- **Organismo fuente**: Instituto Nacional de Estadística (INE, España)
- **Tablas integradas**: `02005.csv` (Población extranjera) y `61101.csv` (Tasas de criminalidad y homicidios)

## 1. Descripción de los ficheros fuente

### Tabla INE `02005.csv` — Población extranjera
- **Cobertura temporal**: años **1998 a 2022** (25 periodos anuales).
- **Cobertura territorial**: `Total Nacional` y las **19 Comunidades y Ciudades Autónomas** de España.
- **Dimensiones**: `Nacionalidad` ({len(nationalities)} categorías totales: {country_count} países individuales y {len(AGGREGATE_GROUPS)} agrupaciones geográficas/totales), `Sexo` (`Ambos sexos`, `Hombres`, `Mujeres`), `Periodo` y `Total` (número absoluto de personas extranjeras empadronadas).
- **Registros originales procesados**: 205.500 filas sin valores nulos.

### Tabla INE `61101.csv` — Tasas de criminalidad y homicidios
- **Cobertura temporal**: años **2010 a 2023** (14 periodos anuales).
- **Cobertura territorial**: `Total Nacional` y las **19 Comunidades y Ciudades Autónomas** de España.
- **Indicadores incluidos**:
  - **Tasa de criminalidad**: infracciones penales registradas por cada 1.000 habitantes.
  - **Tasa de homicidios**: homicidios registrados por cada 100.000 habitantes.
- **Registros originales procesados**: 560 filas sin valores nulos.

## 2. Periodo común y límites del corpus (control de alucinaciones)
- El **periodo común** en el que coinciden ambos conjuntos de datos es **2010–2022**.
- **Datos NO presentes en estas fuentes** (el asistente debe indicar explícitamente que no constan en la base documental si se le preguntan):
  - Datos de **población extranjera posteriores a 2022** (no hay cifras de 2023, 2024 ni 2025 en `02005.csv`).
  - Datos de **criminalidad u homicidios posteriores a 2023** (no hay cifras de 2024 ni 2025 en `61101.csv`) ni anteriores a 2010.
  - Población total española, tasa de paro, renta per cápita, PIB, precios, presupuestos o nacionalidad de las personas detenidas/condenadas.
  - Desglose por provincias o municipios (la granularidad máxima es Comunidad o Ciudad Autónoma).

## 3. Ámbitos territoriales incluidos
- `Total Nacional` (conjunto de España)
{ccaa_list}
"""


def build_national_doc(
    crime: dict[tuple[str, str], dict[int, float]],
    totals_by_sex: dict[tuple[str, str], dict[int, int]],
    both_by_nat: dict[tuple[str, str, int], int],
    nationalities: list[str],
) -> str:
    """Genera el dossier nacional completo (España)."""
    lines = [
        "# Resumen Estadístico Nacional (España · Total Nacional)",
        "",
        "- **Documento origen**: `01_resumen_nacional_espana.md`",
        "- **Ámbito**: `Total Nacional` (España)",
        "- **Fuentes**: INE `02005.csv` (1998–2022) e INE `61101.csv` (2010–2023)",
        "",
        "## 1. Evolución de la tasa de criminalidad y homicidios en España (2010–2023)",
        "",
        "| Año | Tasa de criminalidad (por 1.000 hab.) | Tasa de homicidios (por 100.000 hab.) |",
        "| :---: | :---: | :---: |",
    ]
    crim_nat = crime[("Total Nacional", "Tasa de criminalidad")]
    hom_nat = crime[("Total Nacional", "Tasa de homicidios")]
    for year in range(2010, 2024):
        lines.append(f"| {year} | {fmt_float(crim_nat[year], 1)} | {fmt_float(hom_nat[year], 2)} |")

    min_crim_y = min(crim_nat, key=crim_nat.get)
    max_crim_y = max(crim_nat, key=crim_nat.get)
    min_hom_y = min(hom_nat, key=hom_nat.get)
    max_hom_y = max(hom_nat, key=hom_nat.get)
    lines.extend([
        "",
        f"- **Tasa de criminalidad nacional**: pasó de **{fmt_float(crim_nat[2010], 1)}** en 2010 a **{fmt_float(crim_nat[2023], 1)}** en 2023. El mínimo de la serie se registró en **{min_crim_y}** (**{fmt_float(crim_nat[min_crim_y], 1)}**, coincidiendo con 2020) y el máximo en **{max_crim_y}** (**{fmt_float(crim_nat[max_crim_y], 1)}**).",
        f"- **Tasa de homicidios nacional**: bajó de **{fmt_float(hom_nat[2010], 2)}** en 2010 a **{fmt_float(hom_nat[2023], 2)}** en 2023 (mínimo de **{fmt_float(hom_nat[min_hom_y], 2)}** en {min_hom_y} y máximo de **{fmt_float(hom_nat[max_hom_y], 2)}** en {max_hom_y}).",
        "",
        "## 2. Evolución de la población extranjera total en España (1998–2022)",
        "",
        "| Año | Ambos sexos | Hombres | Mujeres |",
        "| :---: | ---: | ---: | ---: |",
    ])
    for year in range(1998, 2023):
        ambos = totals_by_sex[("Total Nacional", "Ambos sexos")][year]
        hom = totals_by_sex[("Total Nacional", "Hombres")][year]
        muj = totals_by_sex[("Total Nacional", "Mujeres")][year]
        lines.append(f"| {year} | {fmt_int(ambos)} | {fmt_int(hom)} | {fmt_int(muj)} |")

    tot_ambos = totals_by_sex[("Total Nacional", "Ambos sexos")]
    max_ext_y = max(tot_ambos, key=tot_ambos.get)
    lines.extend([
        "",
        f"- En 1998 residían **{fmt_int(tot_ambos[1998])}** personas extranjeras en España; en 2022 la cifra alcanzó **{fmt_int(tot_ambos[2022])}** (**{fmt_int(totals_by_sex[('Total Nacional', 'Hombres')][2022])}** hombres y **{fmt_int(totals_by_sex[('Total Nacional', 'Mujeres')][2022])}** mujeres). El máximo histórico de esta serie se dio en **{max_ext_y}** con **{fmt_int(tot_ambos[max_ext_y])}** personas.",
        "",
        "## 3. Desglose por bloques geográficos en España (2010, 2015, 2020 y 2022)",
        "",
        "| Agrupación geográfica | 2010 | 2015 | 2020 | 2022 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    ordered_groups = [
        "TOTAL EXTRANJEROS", "EUROPA", "UNIÓN EUROPEA", "UE(27_2020)", "EUROPA NO UE(27_2020)",
        "ÁFRICA", "AMÉRICA", "AMÉRICA DEL SUR", "AMÉRICA CENTRAL Y CARIBE", "AMÉRICA DEL NORTE",
        "ASIA", "OCEANÍA", "APÁTRIDAS",
    ]
    for grp in ordered_groups:
        vals = [fmt_int(both_by_nat.get(("Total Nacional", grp, y), 0)) for y in (2010, 2015, 2020, 2022)]
        lines.append(f"| {grp} | {vals[0]} | {vals[1]} | {vals[2]} | {vals[3]} |")

    lines.extend([
        "",
        "## 4. Catálogo completo de nacionalidades individuales en España (Total Nacional)",
        "",
        "| Nacionalidad | 2010 | 2015 | 2020 | 2021 | 2022 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    countries = sorted(
        [n for n in nationalities if n not in AGGREGATE_GROUPS],
        key=lambda n: -both_by_nat.get(("Total Nacional", n, 2022), 0),
    )
    for nat in countries:
        vals = [fmt_int(both_by_nat.get(("Total Nacional", nat, y), 0)) for y in (2010, 2015, 2020, 2021, 2022)]
        lines.append(f"| {nat} | {vals[0]} | {vals[1]} | {vals[2]} | {vals[3]} | {vals[4]} |")

    return "\n".join(lines) + "\n"


def build_comparative_doc(
    territories: list[str],
    crime: dict[tuple[str, str], dict[int, float]],
    totals_by_sex: dict[tuple[str, str], dict[int, int]],
) -> str:
    """Genera rankings transversales y comparativa entre las 19 CCAA."""
    ccaa_only = [t for t in territories if t != "Total Nacional"]
    crim23 = sorted(ccaa_only, key=lambda t: -crime[(t, "Tasa de criminalidad")][2023])
    hom23 = sorted(ccaa_only, key=lambda t: -crime[(t, "Tasa de homicidios")][2023])
    ext22 = sorted(ccaa_only, key=lambda t: -totals_by_sex[(t, "Ambos sexos")][2022])

    xs_ext = [float(totals_by_sex[(t, "Ambos sexos")][2022]) for t in ccaa_only]
    ys_crim = [crime[(t, "Tasa de criminalidad")][2022] for t in ccaa_only]
    ys_hom = [crime[(t, "Tasa de homicidios")][2022] for t in ccaa_only]
    r_crim = pearson_corr(xs_ext, ys_crim)
    r_hom = pearson_corr(xs_ext, ys_hom)

    lines = [
        "# Comparativa y Rankings por Comunidades y Ciudades Autónomas",
        "",
        "- **Documento origen**: `02_comparativa_comunidades_autonomas.md`",
        "- **Categoría**: Rankings territoriales y análisis transversal",
        "- **Fuentes**: INE `02005.csv` y `61101.csv`",
        "",
        "## 1. Ranking de tasa de criminalidad por CCAA (2023 vs 2022 y 2010)",
        "",
        "| Posición (2023) | Comunidad / Ciudad Autónoma | 2023 | 2022 | 2020 (COVID) | 2010 |",
        "| :---: | --- | :---: | :---: | :---: | :---: |",
    ]
    for idx, t in enumerate(crim23, 1):
        c = crime[(t, "Tasa de criminalidad")]
        lines.append(
            f"| {idx} | {t} | {fmt_float(c[2023], 1)} | {fmt_float(c[2022], 1)} | {fmt_float(c[2020], 1)} | {fmt_float(c[2010], 1)} |"
        )

    lines.extend([
        "",
        f"- **Mayor tasa de criminalidad en 2023**: **{crim23[0]}** ({fmt_float(crime[(crim23[0], 'Tasa de criminalidad')][2023], 1)}), seguida de **{crim23[1]}** ({fmt_float(crime[(crim23[1], 'Tasa de criminalidad')][2023], 1)}) y **{crim23[2]}** ({fmt_float(crime[(crim23[2], 'Tasa de criminalidad')][2023], 1)}).",
        f"- **Menor tasa de criminalidad en 2023**: **{crim23[-1]}** ({fmt_float(crime[(crim23[-1], 'Tasa de criminalidad')][2023], 1)}), **{crim23[-2]}** ({fmt_float(crime[(crim23[-2], 'Tasa de criminalidad')][2023], 1)}) y **{crim23[-3]}** ({fmt_float(crime[(crim23[-3], 'Tasa de criminalidad')][2023], 1)}).",
        "",
        "## 2. Ranking de tasa de homicidios por CCAA (2023 vs 2022 y 2010)",
        "",
        "| Posición (2023) | Comunidad / Ciudad Autónoma | 2023 | 2022 | 2019 | 2010 |",
        "| :---: | --- | :---: | :---: | :---: | :---: |",
    ])
    for idx, t in enumerate(hom23, 1):
        h = crime[(t, "Tasa de homicidios")]
        lines.append(
            f"| {idx} | {t} | {fmt_float(h[2023], 2)} | {fmt_float(h[2022], 2)} | {fmt_float(h[2019], 2)} | {fmt_float(h[2010], 2)} |"
        )

    lines.extend([
        "",
        "## 3. Ranking de población extranjera y tabla conjunta 2022 (último año común)",
        "",
        "| Posición (Extr. 2022) | Comunidad / Ciudad Autónoma | Población extranjera 2022 | Población extranjera 2010 | Tasa criminalidad 2022 | Tasa homicidios 2022 |",
        "| :---: | --- | ---: | ---: | :---: | :---: |",
    ])
    for idx, t in enumerate(ext22, 1):
        ext_22 = totals_by_sex[(t, "Ambos sexos")][2022]
        ext_10 = totals_by_sex[(t, "Ambos sexos")][2010]
        c_22 = crime[(t, "Tasa de criminalidad")][2022]
        h_22 = crime[(t, "Tasa de homicidios")][2022]
        lines.append(
            f"| {idx} | {t} | {fmt_int(ext_22)} | {fmt_int(ext_10)} | {fmt_float(c_22, 1)} | {fmt_float(h_22, 2)} |"
        )

    lines.extend([
        "",
        "## 4. Nota estadística sobre la comparación conjunta en 2022",
        f"- Al comparar las 19 Comunidades y Ciudades Autónomas en el último año común (**2022**), la correlación lineal simple (Pearson) entre el volumen absoluto de población extranjera y la tasa de criminalidad es **r = {fmt_float(r_crim, 3)}**, y con la tasa de homicidios es **r = {fmt_float(r_hom, 3)}**.",
        "- En términos metodológicos, las comunidades más pobladas y turísticas (Cataluña, Madrid, Comunitat Valenciana, Andalucía, Illes Balears) concentran tanto grandes volúmenes absolutos de población como mayores flujos turísticos y urbanos, mientras que correlación estadística nunca implica causalidad directa y el archivo `02005.csv` expresa cifras absolutas (no porcentajes sobre población total).",
    ])
    return "\n".join(lines) + "\n"


def build_territory_doc(
    territory: str,
    crime: dict[tuple[str, str], dict[int, float]],
    totals_by_sex: dict[tuple[str, str], dict[int, int]],
    both_by_nat: dict[tuple[str, str, int], int],
    nationalities: list[str],
) -> tuple[str, str]:
    """Genera la ficha completa de una Comunidad o Ciudad Autónoma."""
    slug = slugify_territory(territory)
    filename = f"ccaa_{slug}.md"

    crim = crime[(territory, "Tasa de criminalidad")]
    hom = crime[(territory, "Tasa de homicidios")]
    ambos = totals_by_sex[(territory, "Ambos sexos")]
    hombres = totals_by_sex[(territory, "Hombres")]
    mujeres = totals_by_sex[(territory, "Mujeres")]

    min_crim_y = min(crim, key=crim.get)
    max_crim_y = max(crim, key=crim.get)
    max_hom_y = max(hom, key=hom.get)
    max_ext_y = max(ambos, key=ambos.get)

    countries = sorted(
        [n for n in nationalities if n not in AGGREGATE_GROUPS],
        key=lambda n: -both_by_nat.get((territory, n, 2022), 0),
    )[:15]

    lines = [
        f"# Dossier Territorial: {territory}",
        "",
        f"- **Documento origen**: `{filename}`",
        f"- **Territorio**: `{territory}`",
        "- **Categoría**: Ficha autonómica de criminalidad, homicidios y población extranjera",
        "- **Fuentes**: INE `02005.csv` (1998–2022) e INE `61101.csv` (2010–2023)",
        "",
        f"## 1. Resumen ejecutivo de criminalidad, homicidios y población extranjera en {territory}",
        f"- **Tasa de criminalidad (2023)**: **{fmt_float(crim[2023], 1)}** por 1.000 hab. (en 2010 fue {fmt_float(crim[2010], 1)}; mínimo de {fmt_float(crim[min_crim_y], 1)} en {min_crim_y} y máximo de {fmt_float(crim[max_crim_y], 1)} en {max_crim_y}).",
        f"- **Tasa de homicidios (2023)**: **{fmt_float(hom[2023], 2)}** por 100.000 hab. (en 2010 fue {fmt_float(hom[2010], 2)}; máximo de la serie {fmt_float(hom[max_hom_y], 2)} en {max_hom_y}).",
        f"- **Población extranjera total en {territory} (2022)**: **{fmt_int(ambos[2022])}** personas (**{fmt_int(hombres[2022])}** hombres y **{fmt_int(mujeres[2022])}** mujeres), frente a {fmt_int(ambos[2010])} en 2010 y {fmt_int(ambos[1998])} en 1998 (máximo en {max_ext_y}: {fmt_int(ambos[max_ext_y])}).",
        "",
        f"## 2. Serie conjunta de criminalidad, homicidios y población extranjera en {territory} (2010–2023)",
        "",
        "| Año | Tasa criminalidad (x1.000) | Tasa homicidios (x100.000) | Población extranjera (Ambos sexos) | Hombres ext. | Mujeres ext. |",
        "| :---: | :---: | :---: | ---: | ---: | ---: |",
    ]
    for year in range(2010, 2024):
        ext_a = fmt_int(ambos[year]) if year in ambos else "No consta (serie hasta 2022)"
        ext_h = fmt_int(hombres[year]) if year in hombres else "—"
        ext_m = fmt_int(mujeres[year]) if year in mujeres else "—"
        lines.append(
            f"| {year} | {fmt_float(crim[year], 1)} | {fmt_float(hom[year], 2)} | {ext_a} | {ext_h} | {ext_m} |"
        )

    lines.extend([
        "",
        f"## 3. Evolución histórica previa de población extranjera en {territory} (1998–2009)",
        "",
        "| Año | Ambos sexos | Hombres | Mujeres |",
        "| :---: | ---: | ---: | ---: |",
    ])
    for year in range(1998, 2010):
        lines.append(f"| {year} | {fmt_int(ambos[year])} | {fmt_int(hombres[year])} | {fmt_int(mujeres[year])} |")

    lines.extend([
        "",
        f"## 4. Principales nacionalidades extranjeras en {territory} (Top 15 en 2022)",
        "",
        "| Posición | Nacionalidad | 2022 | 2020 | 2015 | 2010 |",
        "| :---: | --- | ---: | ---: | ---: | ---: |",
    ])
    for idx, nat in enumerate(countries, 1):
        vals = [fmt_int(both_by_nat.get((territory, nat, y), 0)) for y in (2022, 2020, 2015, 2010)]
        lines.append(f"| {idx} | {nat} | {vals[0]} | {vals[1]} | {vals[2]} | {vals[3]} |")

    lines.extend([
        "",
        f"## 5. Distribución por continente/región de origen y total en {territory} (2022)",
        "",
        f"- **TOTAL EXTRANJEROS en {territory} (2022, Ambos sexos)**: **{fmt_int(ambos[2022])}** personas ({fmt_int(hombres[2022])} hombres y {fmt_int(mujeres[2022])} mujeres)",
    ])
    for grp in ("EUROPA", "UNIÓN EUROPEA", "ÁFRICA", "AMÉRICA", "AMÉRICA DEL SUR", "ASIA", "OCEANÍA"):
        val = both_by_nat.get((territory, grp, 2022), 0)
        lines.append(f"- **{grp}**: {fmt_int(val)} personas")

    return filename, "\n".join(lines) + "\n"


def main() -> None:
    """Genera todos los documentos Markdown del corpus RAG en data/knowledge/."""
    KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    for existing in KNOWLEDGE_DIR.glob("*.md"):
        existing.unlink()

    crime = load_crime_data(CSV_CRIMINALIDAD)
    totals_by_sex, both_by_nat, territories, nationalities = load_foreign_data(CSV_EXTRANJEROS)

    outputs: list[tuple[str, str]] = [
        ("00_guia_metodologica_y_fuentes_ine.md", build_methodology_doc(territories, nationalities)),
        ("01_resumen_nacional_espana.md", build_national_doc(crime, totals_by_sex, both_by_nat, nationalities)),
        ("02_comparativa_comunidades_autonomas.md", build_comparative_doc(territories, crime, totals_by_sex)),
    ]

    for territory in territories:
        if territory == "Total Nacional":
            continue
        outputs.append(build_territory_doc(territory, crime, totals_by_sex, both_by_nat, nationalities))

    total_bytes = 0
    for name, content in outputs:
        target = KNOWLEDGE_DIR / name
        target.write_text(content, encoding="utf-8")
        total_bytes += target.stat().st_size

    print(f"Generados {len(outputs)} documentos en {KNOWLEDGE_DIR} ({total_bytes / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
