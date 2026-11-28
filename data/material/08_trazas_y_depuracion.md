# Guía: trazas y depuración

Depurar es encontrar en qué paso el programa deja de hacer lo que esperas. La herramienta principal es la traza.

## Qué es una traza

Una traza es una tabla donde anotas, línea por línea, cómo cambian las variables mientras el programa corre. Cada columna es una variable y cada fila es un paso. Por ejemplo, para un ciclo que recorre los valores 1, 2 y 3 y guarda su cuadrado en `ultimo`, la tabla tendría las columnas `k` y `ultimo`, y tres filas.

## Cómo hacer una traza

1. Elige un caso de prueba muy pequeño.
2. Escribe el valor inicial de cada variable.
3. Avanza una línea a la vez y actualiza la tabla solo cuando una variable cambia.
4. En cada vuelta de un ciclo, agrega una fila nueva.
5. Compara la tabla con lo que habrías hecho a mano. El primer paso donde no coinciden es donde está el error.

## Imprimir valores intermedios

Si la traza a mano es larga, agrega `print` temporales dentro del ciclo para ver los valores en cada vuelta. Cuando encuentres el problema, quítalos: la función debe devolver el resultado con `return`, no imprimirlo.

## Errores de lógica frecuentes

- **Acumulador mal inicializado:** un contador o una suma deben empezar en 0; un producto, en 1; un texto que se construye, en `''`.
- **Acumulador reiniciado dentro del ciclo:** si la línea que lo inicializa queda dentro del ciclo, vuelve a su valor inicial en cada vuelta.
- **Límite del rango:** `range(a, b)` no incluye `b`. Revisa si tu ciclo debe llegar hasta el último valor.
- **return dentro del ciclo:** un `return` dentro del ciclo termina la función en la primera vuelta. Pregúntate si la decisión se puede tomar con un solo elemento o si hay que revisarlos todos.
- **Ciclo while que no termina:** algo dentro del ciclo debe cambiar la condición; si no, el programa nunca se detiene.
- **Asignación en lugar de comparación:** en un `if` se compara con `==`; un solo `=` guarda un valor.

## Leer un mensaje de error

Lee el mensaje de abajo hacia arriba: la última línea dice el tipo de error y la línea señalada muestra dónde ocurrió. El tipo de error orienta la búsqueda: `SyntaxError` es de escritura, `NameError` es un nombre que no existe y `TypeError` es una mezcla de tipos incompatibles.
