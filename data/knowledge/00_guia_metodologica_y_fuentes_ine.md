# Guía Metodológica y Metadatos del Corpus Estadístico INE

- **Documento origen**: `00_guia_metodologica_y_fuentes_ine.md`
- **Categoría**: Metodología, esquema y alcance de fuentes oficiales
- **Organismo fuente**: Instituto Nacional de Estadística (INE, España)
- **Tablas integradas**: `02005.csv` (Población extranjera) y `61101.csv` (Tasas de criminalidad y homicidios)

## 1. Descripción de los ficheros fuente

### Tabla INE `02005.csv` — Población extranjera
- **Cobertura temporal**: años **1998 a 2022** (25 periodos anuales).
- **Cobertura territorial**: `Total Nacional` y las **19 Comunidades y Ciudades Autónomas** de España.
- **Dimensiones**: `Nacionalidad` (137 categorías totales: 120 países individuales y 17 agrupaciones geográficas/totales), `Sexo` (`Ambos sexos`, `Hombres`, `Mujeres`), `Periodo` y `Total` (número absoluto de personas extranjeras empadronadas).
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
- `01 Andalucía`
- `02 Aragón`
- `03 Asturias, Principado de`
- `04 Balears, Illes`
- `05 Canarias`
- `06 Cantabria`
- `07 Castilla y León`
- `08 Castilla - La Mancha`
- `09 Cataluña`
- `10 Comunitat Valenciana`
- `11 Extremadura`
- `12 Galicia`
- `13 Madrid, Comunidad de`
- `14 Murcia, Región de`
- `15 Navarra, Comunidad Foral de`
- `16 País Vasco`
- `17 Rioja, La`
- `18 Ceuta`
- `19 Melilla`
