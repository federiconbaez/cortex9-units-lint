# cortex9-units-lint (`unitslint`)

Encuentra **bugs de unidades** en Python (`ms` contra `s`, `bytes` contra `KiB`, grados contra radianes) sin
cambiar el código: lee las unidades de los nombres que ya usás (`timeout_ms`, `size_bytes`, `heading_deg`) y
las propaga por interpretación abstracta.

```
$ unitslint check servicio/
servicio/cliente.py:24:24: UL004 `time.sleep` espera `secs` en s y recibe ms (dividí por 1000)
servicio/cliente.py:36:8: UL001 comparación con escalas distintas de datos: bytes y KiB (multiplicá por 1024 el lado en KiB)
servicio/cliente.py:58:18: UL004 `math.sin` espera `x` en rad y recibe ° (multiplicá por π/180)
```

## Por qué es nuevo
mypy y pyright ven `float` en los dos lados de `deadline = time.time() + timeout_ms` y no tienen nada que
decir. pint o astropy.units lo atrapan en runtime, pero obligan a envolver cada número, y nadie reescribe un
servicio entero para eso. unitslint toma un camino intermedio: **la convención de nombres que el código ya tiene
es la anotación**, y un intérprete abstracto la hace cumplir.

## Cómo funciona
- **Retículo de unidades.** Cada expresión vale `⊤` (sin información), `NUM` (un literal, compatible con todo,
  que guarda su valor si es constante) o una unidad concreta: un vector de dimensiones (tiempo, datos, ángulo,
  longitud) más una escala (`ms` = tiempo·10⁻³, `KiB` = datos·1024).
- **Fuentes.** Sufijos de nombres de variables, parámetros, atributos y funciones (`def elapsed_ms()`), tasas
  (`tasa_bytes_per_s`), anotaciones mínimas (`x = f()  # unit: ms`, `Annotated[float, "unit:ms"]`,
  `def f(x):  # unit: x=ms, return=s`), nombres de keyword (`timedelta(seconds=…)`) y un catálogo de APIs
  (`time.monotonic()` da s, `time.sleep` y `requests.get(timeout=)` esperan s, `math.sin` espera rad,
  `math.radians` espera grados, `os.path.getsize` da bytes).
- **Transferencia.** `+ - % < == min max` exigen la misma unidad; `* /` combinan dimensiones
  (`bytes/s · s = bytes`); multiplicar o dividir por una constante que lleva a **otra unidad con nombre de la
  misma dimensión es una conversión** (`x_s * 1000` da ms, `n_kib * 1024` da bytes, también a través de
  constantes como `MS_PER_S = 1000`); cualquier otra constante es un escalado (`espera_s * 2` sigue en s).
- **Flujo.** Las variables sin sufijo heredan la unidad de lo que reciben (`dt = time.monotonic() - t0_s`);
  `if`/`try`/`match` hacen el join de las ramas y unidades distintas dan `⊤`, nunca un error; los bucles
  iteran hasta el punto fijo.
- **Entre funciones y módulos.** Los retornos no declarados se infieren por punto fijo sobre todo el proyecto y
  se usan en los llamadores; los imports (`from .lib import wait`, `import requests as rq`) se resuelven.

| código | qué detecta |
|---|---|
| `UL001` | escalas distintas de la misma dimensión (`ms + s`, `bytes < KiB`, `ms / s`), con el factor que corrige |
| `UL002` | dimensiones distintas (`bytes + s`) |
| `UL003` | asignación (o valor por defecto) con una unidad distinta de la declarada |
| `UL004` | argumento con una unidad distinta de la que espera el parámetro |
| `UL005` | `return` con una unidad distinta de la declarada |

## Arquitectura
```
            ┌──────────── domain/ (puro, sin E/S) ────────────┐
 SourceLoader ─▶ units.py (retículo)  interp.py (3 fases)  model.py ─▶ Finding[]
 (FileLoader)   └─────────────────────────────────────────────────┘        │
 Inferer = AstInferer (intérprete + catálogo de APIs: adapters/catalog.py) │
 Reporter ◀────────────────────────────────────────────────────────────────┘
 (ruff · json · github)          app.py compone · cli.py
```
`import-linter` y un chequeo de imports verifican en CI que el dominio no importe adaptadores ni módulos de E/S.

## Instalación y uso
```
pipx install git+https://github.com/federiconbaez/cortex9-units-lint
unitslint check src/                      # salida compatible con ruff
unitslint check src/ --format github      # anotaciones en el PR
unitslint check src/ --json --select UL001,UL004
unitslint units                           # sufijos reconocidos
```
Códigos de salida: 0 sin hallazgos, 1 hay hallazgos, 2 error (ruta inexistente, sintaxis inválida). Supresión
por línea con `# noqa: UL001`, `# noqa` o `# unitslint: ignore`. Sin dependencias en runtime.

## Resultados medidos
`make demo` (corre en CI con Python 3.11 y 3.13):

- **15 de 15 bugs sembrados** en `examples/sembrados` detectados con el código y la línea esperados, 0 de más.
  Cada uno usa un mecanismo distinto: suma con el catálogo, comparación por variable sin sufijo (ns contra ms),
  `+=` en un bucle, asignación a atributo de instancia, conversión al revés (`timeout_s / 1000` a `_ms`),
  argumento posicional entre módulos, keyword de `requests` y de `timedelta`, `time.sleep`, `math.sin` con
  grados, doble conversión con `math.radians`, `min`, dimensiones distintas, `return` declarado por nombre.
- **0 falsos positivos** en `examples/limpio`, que ejercita conversiones correctas, constantes de conversión,
  retornos inferidos, tasas, ramas con unidades distintas, bucles acumuladores, `socket`/`subprocess` y `noqa`.
- **Código real, para medir ruido:** 0 hallazgos sobre la stdlib de CPython 3.12 (684 archivos, 526 usos de
  nombres con unidad, unos 110 llamados del catálogo) en 11 s, y 0 sobre 1490 archivos de site-packages (pip,
  mypy, pytest, rich, pygments, ruff, packaging, click) en 19 s. Esto mide que no hace ruido; no mide cobertura,
  porque ese código casi no tiene bugs de unidades conocidos.
- 47 tests (`pytest`), lint con ruff, mypy estricto y verificación de capas.

## Límites honestos
- Solo ve unidades que alguien escribió: un nombre sin sufijo, sin anotación y sin pasar por el catálogo es
  `⊤`. Un `timeout` a secas no se chequea.
- `_min`, `_h` y `_m` no se toman como sufijos (casi siempre son "mínimo", "alto" o "mes"); valen en
  anotaciones (`# unit: min`). `_kb` es 1000 bytes y `_kib` 1024: mezclarlos se reporta.
- No sigue atributos de otros objetos sin sufijo, ni el contenido de listas y diccionarios, ni métodos de
  instancias que no sean `self` (salvo constructores y los métodos del catálogo como `settimeout`).
- Sin temperaturas (tienen offset) ni unidades compuestas más allá de productos y cocientes.
- El catálogo cubre stdlib, `requests`, `httpx` y `numpy` en lo básico; una librería con timeouts en ms
  (como Playwright) no está y por eso no se chequea su `timeout=`.
