# Observatorio INE · Aplicación Web con RAG (Open WebUI + TextGen)

> **Máster de FP en Inteligencia Artificial y Big Data**  
> Aplicación web con **Retrieval-Augmented Generation (RAG)** conectado mediante API a **Open WebUI** y servido por un LLM local en **TextGen** (`text-generation-webui`), sobre datos oficiales del **Instituto Nacional de Estadística (INE)** relativos a población extranjera y tasas de criminalidad y homicidios en España.

---

## 1. Descripción del proyecto

Este proyecto resuelve el ejercicio **"Creación de un RAG"** aplicando la arquitectura y buenas prácticas trabajadas en la asignatura:

- **Limitar alucinaciones y falta de trazabilidad**: un LLM tradicional desconoce las cifras exactas por comunidad autónoma y año de las tablas del INE (o confunde unidades y periodos). Con **RAG**, cada consulta recupera los fragmentos exactos de la base documental antes de generar la respuesta, citando las fuentes `[1]`, `[2]`, etc.
- **Preprocesamiento documental (no CSV en crudo)**: el fichero original [`02005.csv`](data/raw/02005.csv) contiene **205.500 registros** (12,6 MB). Indexarlo línea a línea rompería filas y perdería encabezados. Por ello, [`scripts/prepare_knowledge.py`](scripts/prepare_knowledge.py) transforma ambos CSV (`02005.csv` y [`61101.csv`](data/raw/61101.csv)) en **22 documentos Markdown normalizados** ([`data/knowledge/`](data/knowledge/)) con metadatos explícitos, encabezados jerárquicos, tablas anuales y resúmenes ejecutivos por comunidad autónoma.
- **Stack 100 % local y desacoplado**:
  - **TextGen (`http://127.0.0.1:5000/v1`)**: sirve el modelo de lenguaje `qwen3.5-9b\qwen3.5-9b-Q4_K_M.gguf` mediante API compatible con OpenAI.
  - **Open WebUI (`http://127.0.0.1:3000`)**: gestiona la carga de documentos, el *chunking* por encabezados Markdown (`CHUNK_SIZE=1800`, `CHUNK_OVERLAP=200`), los embeddings multilingües (`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`) y la **búsqueda híbrida** (BM25 + similitud vectorial, `TOP_K=8`, `HYBRID_BM25_WEIGHT=0.65`) sobre ChromaDB.
  - **Aplicación Web (FastAPI + HTML/CSS/JS en `http://127.0.0.1:8001`)**: interfaz ligera que consume la **API de Open WebUI** (`/api/chat/completions`, `/api/v1/knowledge/{id}`, `/api/v1/retrieval/config`, `/api/models`), protege la API key en `.env` y ofrece tres modos de consulta:
    1. **Con RAG (Open WebUI)**: adjunta la Base de Conocimiento (`files: [{"type": "collection", "id": KB_ID}]`) y muestra los fragmentos y puntuaciones recuperadas.
    2. **Sin RAG (Solo LLM)**: consulta el mismo modelo en TextGen sin adjuntar documentos.
    3. **Comparar RAG vs Sin RAG**: ejecuta ambos modos lado a lado sobre la misma pregunta para evidenciar alucinaciones frente a respuestas fundamentadas.

---

## 2. Arquitectura

```mermaid
flowchart LR
    CSV["INE CSVs\n02005.csv (205.500 filas)\n61101.csv (560 filas)"] --> PREP["scripts/prepare_knowledge.py\nPreprocesamiento + Metadatos"]
    PREP --> MD["22 documentos Markdown\ndata/knowledge/*.md"]
    MD --> SYNC["scripts/sync_openwebui_kb.py"]
    SYNC --> OWUI["Open WebUI (:3000)\nMiniLM-L12-v2 + BM25 Híbrido + ChromaDB"]
    OWUI <-->|"API OpenAI-compatible\nhttp://host.docker.internal:5000/v1"| TG["TextGen (:5000)\nqwen3.5-9b-Q4_K_M.gguf"]
    WEB["Web FastAPI + UI (:8001)\nCon RAG / Sin RAG / Comparativa"] <-->|"REST API + Bearer OWUI_KEY"| OWUI
```

---

## 3. Datos utilizados (INE)

| Fichero | Contenido | Periodo | Cobertura | Filas |
| --- | --- | :---: | --- | ---: |
| [`data/raw/02005.csv`](data/raw/02005.csv) | Población extranjera por nacionalidad, CCAA y sexo | 1998–2022 | Total Nacional + 19 CCAA/Ciudades Autónomas (137 categorías) | 205.500 |
| [`data/raw/61101.csv`](data/raw/61101.csv) | Tasa de criminalidad (‰) y tasa de homicidios (por 100.000 hab.) | 2010–2023 | Total Nacional + 19 CCAA/Ciudades Autónomas | 560 |

> **Nota técnica sobre embeddings en español**: siguiendo el guion de la práctica, se configuró SentenceTransformers en modo local en Open WebUI utilizando el modelo multilingüe oficial en Hugging Face `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (con soporte nativo para español).

---

## 4. Capturas de pantalla

### Aplicación Web · Comparativa Con RAG vs Sin RAG y trazabilidad de fuentes
![Comparativa Con RAG vs Sin RAG en Observatorio INE](docs/screenshots/01_web_comparativa_rag.png)

### Inspección en vivo de la Base de Conocimiento y configuración RAG en Open WebUI
![Modal de Base de Conocimiento en Open WebUI](docs/screenshots/02_web_base_documental.png)

### Servicios locales conectados: Open WebUI (`:3000`) y TextGen API (`:5000/docs`)
![Open WebUI local](docs/screenshots/03_openwebui.png)

![API de TextGen Swagger](docs/screenshots/04_textgen_api.png)

---

## 5. Ejemplos reales de preguntas y respuestas (Con RAG vs Sin RAG)

Las siguientes pruebas fueron ejecutadas directamente contra el endpoint `POST /api/chat` en modo **Comparar** (`qwen3.5-9b\qwen3.5-9b-Q4_K_M.gguf` en TextGen a través de Open WebUI):

### Ejemplo 1 · Datos demográficos y nacionalidades (Cataluña, 2022)
**Pregunta:** *¿Cuántas personas extranjeras residían en Cataluña en 2022 y cuáles eran las 3 nacionalidades principales?*

- **Con RAG (Open WebUI · 6,85 s)** — Fuentes: `ccaa_09_cataluna.md` (score `0.755`):
  > En 2022, residían en Cataluña un total de **1.271.810** personas extranjeras [1].  
  > Las tres nacionalidades principales en esa comunidad autónoma fueron:  
  > 1. **Marruecos**: 235.278 personas [1].  
  > 2. **Rumanía**: 86.528 personas [1].  
  > 3. **Italia**: 76.826 personas [1].

- **Sin RAG (Solo TextGen · 9,05 s)** — *Alucinación*:
  > Estima aproximadamente **1,38 millones** e inventa que las tres principales eran **Rumanía (>200.000)**, **Brasil (~190.000)** y **Colombia (~150.000)**.

### Ejemplo 2 · Combinación de ambas tablas (Andalucía, 2022–2023)
**Pregunta:** *¿Cuál fue la tasa de criminalidad y de homicidios en Andalucía en 2023, y cuánta población extranjera tenía en 2022?*

- **Con RAG (Open WebUI · 7,05 s)** — Fuentes: `02_comparativa_comunidades_autonomas.md` (`0.778`), `ccaa_01_andalucia.md` (`0.743`):
  > En 2023, la tasa de criminalidad en Andalucía fue de **48,0** por 1.000 habitantes y la tasa de homicidios fue de **0,82** por 100.000 habitantes [2]. En cuanto a la población extranjera, en 2022 Andalucía contaba con **741.378** personas [2].

- **Sin RAG (Solo TextGen · 36,88 s)** — *Alucinación*:
  > Afirma que 2023 aún no estaba publicado, confunde la unidad (indica ~1.400 delitos/100k hab. y 0,13 homicidios/100k hab.) y estima ~840.000 extranjeros.

### Ejemplo 3 · Ranking territorial (Comunidades Autónomas, 2023)
**Pregunta:** *¿Qué comunidades autónomas tuvieron mayor y menor tasa de criminalidad en 2023, y qué valores registraron?*

- **Con RAG (Open WebUI · 8,71 s)** — Fuente: `02_comparativa_comunidades_autonomas.md` (`0.644`):
  > En 2023, la comunidad autónoma con la **mayor tasa de criminalidad** fue **Illes Balears** con **64,1** por 1.000 habitantes, seguida de **Cataluña** con **63,9** y **Comunidad de Madrid** con **59,3** [1].  
  > Las comunidades con la **menor tasa de criminalidad** en 2023 fueron **Extremadura** con **33,5**, **Principado de Asturias** con **33,7** y **Galicia** con **35,1** [1].

- **Sin RAG (Solo TextGen · 40,09 s)** — *Alucinación*:
  > Cita valores aproximados de ~1.050/100k para Baleares y coloca erróneamente a La Rioja como mínima (~390/100k).

### Ejemplo 4 · Pregunta fuera de cobertura documental (Control de alucinaciones)
**Pregunta:** *¿Cuál fue la tasa de criminalidad en España en 2025 y el precio medio del alquiler en Madrid?*

- **Con RAG (Open WebUI · 9,36 s)** — Fuentes: `01_resumen_nacional_espana.md`, `ccaa_13_madrid_comunidad_de.md`, `00_guia_metodologica_y_fuentes_ine.md`:
  > No es posible responder a tu pregunta con los datos proporcionados en las fuentes, ya que estas cubren únicamente el periodo de **2010 a 2023** para las tasas de criminalidad y no contienen ninguna información sobre precios de vivienda o alquileres.  
  > - **Tasa de criminalidad en 2025**: Las fuentes solo ofrecen datos hasta el año 2023 (donde la tasa nacional fue de 50,9 por 1.000 habitantes) [1]. No existe información para el año 2025.  
  > - **Precio medio del alquiler en Madrid**: Ninguna de las fuentes recuperadas incluye datos sobre precios de alquiler o vivienda [1][2][3][4][5][6][7][8].

---

## 6. Estructura del repositorio

```text
web-rag-crimenes/
├── app/
│   ├── main.py                # Servidor FastAPI y endpoints (/api/health, /api/overview, /api/chat, /api/knowledge/files)
│   ├── openwebui_client.py    # Cliente async hacia Open WebUI API
│   ├── stats_summary.py       # Métricas deterministas de resumen sobre los CSV
│   ├── config.py              # Carga de variables desde .env
│   └── static/                # Interfaz web ligera (index.html, styles.css, app.js)
├── data/
│   ├── raw/                   # CSV originales del INE (02005.csv y 61101.csv)
│   └── knowledge/             # 22 documentos Markdown preprocesados para Open WebUI
├── scripts/
│   ├── prepare_knowledge.py   # Genera los 22 Markdown con metadatos desde los CSV
│   ├── sync_openwebui_kb.py   # Configura embeddings/RAG y sube la KB a Open WebUI
│   └── run_app.ps1            # Arranque rápido en Windows
├── tests/
│   └── test_app.py            # Pruebas unitarias (preprocesamiento y FastAPI)
├── docs/screenshots/          # Capturas de pantalla para documentación
├── .env.example               # Plantilla de configuración (sin claves reales)
├── pyproject.toml             # Dependencias Python (uv)
└── requirements.txt           # Dependencias equivalentes para pip
```

---

## 7. Puesta en marcha

### Requisitos previos
1. **TextGen** ejecutándose en el puerto `5000` con API activada (`--api`) y un modelo cargado (probado con `qwen3.5-9b\qwen3.5-9b-Q4_K_M.gguf`).
2. **Open WebUI** ejecutándose en Docker (`http://127.0.0.1:3000`) y conectado a TextGen en `http://host.docker.internal:5000/v1` con la cabecera `{"Host": "127.0.0.1:5000"}`.
3. Python 3.11+ (recomendado `uv`).

### Pasos de instalación y ejecución

```powershell
# 1. Configurar variables de entorno
Copy-Item .env.example .env
# Edita .env e introduce tu OPENWEBUI_API_KEY

# 2. (Opcional) Regenerar documentos Markdown desde los CSV
python scripts/prepare_knowledge.py

# 3. Crear/sincronizar la Base de Conocimiento y embeddings en Open WebUI
python scripts/sync_openwebui_kb.py

# 4. Instalar dependencias y arrancar la web
uv sync --python 3.12
.\scripts\run_app.ps1
```

Accede a la aplicación en **`http://127.0.0.1:8001`**.

### Ejecutar pruebas unitarias

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## 8. Equipo (3 alumnos)

- **Álvaro Jiménez Muñoz**
- **Alexánder Sánchez Jara**
- `nombre_compañero`
