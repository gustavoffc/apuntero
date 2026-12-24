# Apuntero: diseño

**Qué es.** Un buscador local para los apuntes de la facultad. Escribís un tema y te muestra el archivo y la página exacta, con la página a la vista y las palabras marcadas.

**Para quién.** Un estudiante con años de PDF, Word y PowerPoint repartidos en carpetas, que tiene que rendir un final.

## Objetivos

- Buscar en PDF, DOCX, PPTX, TXT y MD, sin importar tildes ni mayúsculas.
- Llevar a la página (PDF), diapositiva (PPTX) o sección (DOCX), no solo al archivo.
- Filtrar por materia y por **solo exámenes** (parciales, finales y recuperatorios), para practicar con lo que ya se tomó.
- Encontrar también por significado, no solo por palabra exacta.
- Reindexar solo lo que cambió. Un archivo repetido aparece una sola vez.

## No objetivos

- No escribe respuestas ni resume: muestra la fuente.
- No modifica, mueve ni borra ningún archivo.
- No sube nada a internet.
- No lee escaneos sin texto (haría falta OCR). Sí informa cuántas páginas quedaron afuera.

## Enfoques considerados

| Enfoque | A favor | En contra |
|---|---|---|
| Solo palabras (SQLite FTS5) | Instantáneo, sin modelo | "Planificar procesos" no encuentra "scheduling" |
| Solo significado (embeddings) | Entiende sinónimos | Falla con siglas y nombres exactos, como SRTF |
| **Los dos combinados** (elegido) | Cada uno cubre lo que al otro se le escapa | Descarga un modelo una vez y tarda más en indexar |

El significado es opcional: sin el modelo, la búsqueda por palabras funciona igual.

## Cómo se hace

- Python 3.12, FastAPI, SQLite con FTS5 y una página sin frameworks.
- `pypdfium2` para leer y dibujar PDF. PyMuPDF se descartó por su licencia AGPL.
- DOCX y PPTX se leen con la biblioteca estándar: son ZIP con XML.
- El servidor escucha solo en `127.0.0.1`.
- El índice se guarda en la carpeta de datos del usuario, nunca junto a los apuntes.
