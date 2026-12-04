# CONTRATO — cortex9-units-lint (`unitslint`)

## Dolor
`time.sleep(backoff_ms)` duerme 1000 veces más de lo pensado; `if size_bytes > limit_kib` deja pasar archivos
1024 veces más grandes; `math.sin(angulo_deg)` da cualquier cosa. Los type checkers ven `float` en los dos
lados y no dicen nada. Las librerías de cantidades (pint, astropy.units) lo resuelven en runtime, pero obligan a
envolver cada número y nadie las adopta en código existente.

## Mecanismo
Interpretación abstracta sobre el AST de Python, función por función, con un **retículo de unidades**:

- Valores abstractos: `⊤` (sin información), `NUM` (literal, compatible con cualquier unidad; guarda su valor
  si es constante) y una unidad concreta = vector de dimensiones (tiempo, datos, ángulo, longitud) más escala
  respecto de la base (`ms` = tiempo·10⁻³, `KiB` = datos·1024).
- Fuentes de unidades: **sufijos de nombres** (`timeout_ms`, `size_bytes`, `heading_deg`, `self.delay_s`),
  **anotaciones mínimas** (`# unit: ms` en una asignación, `Annotated[float, "unit:ms"]`, `# unit: x=ms,
  return=s` en un `def`), nombres de keyword (`timedelta(seconds=…)`) y un catálogo de la stdlib y librerías
  comunes (`time.monotonic()` da s, `time.sleep` espera s, `math.sin` espera rad, `requests.get(timeout=)` s).
- Transferencia: `+ - < == min max %` exigen la misma unidad; `* /` combinan dimensiones; multiplicar o dividir
  por una constante que convierte a otra unidad con nombre de la misma dimensión **es una conversión**
  (`x_s * 1000` da ms, `n_kib * 1024` da bytes); cualquier otra constante es un escalado y conserva la unidad.
- Flujo: variables sin sufijo heredan la unidad de lo que se les asigna; en `if`/`try`/`match` se hace el join
  de las ramas (unidades distintas → `⊤`, nunca un error); los bucles iteran hasta el punto fijo.
- Interprocedural dentro del proyecto: parámetros y retornos declarados por sufijo o anotación; los retornos no
  declarados se infieren por punto fijo y se usan en los llamadores, también entre módulos (`from m import f`).

## Reglas
| código | qué detecta |
|---|---|
| `UL001` | operación entre escalas distintas de la misma dimensión (`ms + s`), con el factor de corrección |
| `UL002` | operación entre dimensiones distintas (`bytes + s`) |
| `UL003` | asignación a un nombre o atributo cuya unidad declarada es otra |
| `UL004` | argumento con una unidad distinta de la que espera el parámetro |
| `UL005` | `return` con una unidad distinta de la declarada para la función |

Supresión por línea: `# noqa: UL001`, `# noqa` o `# unitslint: ignore`.

## Puertos
- `SourceLoader`: archivos `.py` de un proyecto → módulos (`nombre`, `ruta`, `texto`).
- `Inferer`: módulos → hallazgos (adaptador: el intérprete del dominio con el catálogo de APIs conocidas).
- `Reporter`: texto compatible con ruff (`ruta:línea:col: UL001 mensaje`), JSON y anotaciones de GitHub.

## CLI
```
unitslint check RUTA... [--format ruff|json|github] [--select UL001,...] [--exit-zero]
unitslint units
```
Códigos: 0 sin hallazgos; 1 hay hallazgos; 2 error (ruta inexistente, sintaxis inválida).

## Invariantes
- Ante la duda, `⊤`: un join de unidades distintas, una llamada desconocida o un atributo sin sufijo nunca
  generan un error por sí mismos.
- Los literales son compatibles con cualquier unidad (`x_ms + 5`, `if t_s > 0`).
- El dominio no hace E/S: recibe texto y devuelve hallazgos.

## Aceptación
15 bugs sembrados con mecanismos distintos (aritmética, comparación, `+=`, asignación, argumento posicional y
keyword, retorno, propagación por variable sin sufijo, llamada entre módulos, conversión al revés, catálogo de
stdlib y de requests, atributo de instancia, dimensiones distintas): **15 de 15 detectados con el código y la
línea esperados**, y **0 falsos positivos** en un proyecto limpio que ejercita conversiones correctas, ramas,
bucles, tasas (`bytes/s · s`) y literales.
