# Errores comunes

## SyntaxError

Significa que Python no entiende cómo está escrita una línea. Causas frecuentes: falta el `:` al final de un `if`, `for`, `while` o `def`; paréntesis o comillas sin cerrar. Python suele señalar la línea cercana al problema.

## IndentationError

La sangría (los espacios al inicio de la línea) debe ser consistente dentro de cada bloque. Mezclar tabuladores y espacios o dejar un bloque sin sangría produce este error.

## NameError

Se usó un nombre que no existe: puede ser una variable mal escrita o una variable usada antes de crearla. Revisa mayúsculas y minúsculas.

## TypeError

Se combinaron tipos incompatibles, como sumar un número con un texto. Convierte con `int()` o `str()` cuando haga falta.

## Resultado incorrecto sin error

Cuando el programa corre pero el resultado no es el esperado, suele ser un error de lógica. Estrategia: probar con un caso muy pequeño, escribir a mano qué debería pasar en cada paso y compararlo con lo que hace el código, o imprimir valores intermedios.
