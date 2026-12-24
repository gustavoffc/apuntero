# Apuntero

**Buscá en todos tus apuntes y llegá a la página exacta.** Escribís un tema y Apuntero te muestra en qué PDF, Word o PowerPoint está, con la página abierta y tus palabras resaltadas.

![Una búsqueda: a la izquierda los archivos que hablan del tema, a la derecha la página con las palabras resaltadas](docs/img/buscar.png)

*English: a local search engine for your study notes. It indexes PDF, Word, PowerPoint and text files, combines keyword search with on-device semantic search, and opens the exact page with your terms highlighted. Nothing leaves your computer.*

## Por qué existe

Después de tres años de carrera tenía más de 2.000 archivos en carpetas como `Nueva carpeta (2)`. Sabía que un tema estaba en algún lado, pero no en cuál. El buscador de Windows, con suerte, encuentra el archivo. Yo necesitaba la página.

## Qué hace

- **Lleva a la página**, la diapositiva o la sección, no solo al archivo.
- **Solo exámenes:** muestra qué se tomó sobre un tema en parciales, finales y recuperatorios. Los reconoce por el nombre del archivo y de la carpeta.
- **Busca por palabras y por significado.** "Que un objeto avise a otros cuando cambia" encuentra el patrón Observer.
- **Entiende el español:** ignora tildes y mayúsculas, y relaciona singular con plural.
- **Junta las copias.** Un archivo repetido en cinco carpetas aparece una sola vez.
- **No toca tus archivos y no sube nada.** El servidor solo responde a tu computadora.

![Con "Solo exámenes", la búsqueda muestra en qué parciales se tomó el tema](docs/img/examenes.png)

## Usarlo

Necesitás [Python](https://www.python.org/downloads/) 3.11 o más nuevo.

**En Windows:** descargá el proyecto y hacé doble clic en `Apuntero.bat`.

**En cualquier sistema:**

```
pip install .
apuntero "ruta/a/tus/apuntes"
```

Las palabras se pueden buscar casi enseguida. La búsqueda por significado se prepara de fondo: la primera vez descarga un modelo de 130 MB. Para no usarla, agregá `--sin-significado`.

| Tecla | Acción |
|---|---|
| `/` | Ir al buscador |
| `←` `→` | Página anterior o siguiente |
| `"entre comillas"` | Buscar la frase exacta |

## Medido con mis apuntes

| | |
|---|---|
| Archivos | 2.071 (1.601 distintos), 7,6 GB |
| Páginas y secciones | unas 60.000 |
| Índice por palabras | 23 segundos |
| Índice por significado | 24 minutos, una sola vez |
| Una búsqueda por palabras | menos de 0,1 segundos |
| Una búsqueda combinada | entre 0,2 y 0,6 segundos |

En una PC de 32 hilos. En una más modesta, el índice por significado va a tardar más.

## Cómo está hecho

```
carpetas.py     recorre las carpetas y deduce materia y tipo de archivo
extraer.py      convierte cada archivo en páginas, diapositivas o secciones
indexar.py      lee en paralelo solo lo nuevo o modificado
base.py         SQLite con FTS5
significado.py  vectores con multilingual-e5-small, en la CPU
buscar.py       combina las dos listas de resultados
paginas.py      dibuja la página y ubica las palabras
servidor.py     API local y pantalla
```

- **Las dos búsquedas se combinan por puesto** (*reciprocal rank fusion*), porque sus puntajes no son comparables entre sí.
- **El índice de un libro va al final.** Nombra todos los temas y no explica ninguno.
- **Un PDF roto no frena al resto:** cada archivo se lee en un proceso aparte.
- **Otra página web no puede leer tus apuntes:** se controla el origen de cada pedido.

El [diseño](docs/diseno.md) explica qué alternativas descarté y por qué.

## Límites

- No lee escaneos ni fotos de apuntes, porque no tienen texto. Te dice cuántas páginas quedaron afuera.
- No abre `.doc` ni `.ppt`, los formatos anteriores a 2007.
- La búsqueda por significado siempre trae lo más cercano, aunque no sea bueno. Esos resultados dicen "Tema parecido, sin tus palabras".

## Pruebas

```
pip install -e .[dev]
pytest
```

Licencia [MIT](LICENSE). Los apuntes de las capturas son ejemplos escritos para este proyecto.
