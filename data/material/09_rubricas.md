# Rúbricas de evaluación de los ejercicios

Cada ejercicio se evalúa con cuatro criterios generales y algunos criterios propios del ejercicio. Las rúbricas describen qué se valora; no contienen la solución.

## Criterios generales

- **Funcionamiento (40 %):** la función devuelve el resultado correcto en los casos normales y en los casos límite.
- **Uso de conceptos (25 %):** usa las estructuras pedidas (ciclos, condicionales, acumuladores) y respeta las restricciones del enunciado.
- **Legibilidad (20 %):** nombres de variables claros, sangría correcta y sin código innecesario.
- **Pruebas (15 %):** el estudiante muestra al menos tres casos de prueba con su resultado esperado, incluido un caso límite.

Niveles de desempeño por criterio: 4 = excelente, 3 = adecuado, 2 = en desarrollo, 1 = insuficiente.

## Rúbrica ej01 · Suma de dos números

Se valora que la función reciba dos parámetros y devuelva el resultado con `return` en lugar de imprimirlo. Casos límite sugeridos: números negativos y decimales.

## Rúbrica ej02 · Par o impar

Se valora el uso correcto del operador residuo y que la función devuelva un booleano. Casos límite sugeridos: 0 y números negativos.

## Rúbrica ej03 · Máximo de tres números

Se valora que no se use `max()`, que se comparen todos los valores y que funcione cuando hay números repetidos o negativos. Casos límite sugeridos: tres números iguales y el mayor en la última posición.

## Rúbrica ej04 · Suma de 1 hasta n

Se valora el uso de un acumulador bien inicializado y un rango que incluya el último número. Casos límite sugeridos: n = 1 y n = 0.

## Rúbrica ej05 · Contar vocales

Se valora que se recorra todo el texto, que no importen las mayúsculas y que el contador empiece en el valor correcto. Casos límite sugeridos: texto vacío y texto sin vocales.

## Rúbrica ej06 · Factorial

Se valora que el resultado empiece en el valor neutro de la multiplicación y que 0! dé 1. Si se usa recursión, se valora un caso base correcto. Casos límite sugeridos: 0 y 1.

## Rúbrica ej07 · Invertir una cadena

Se valora que no se use el corte `[::-1]`, que el resultado empiece como cadena vacía y que el orden de concatenación sea el adecuado. Casos límite sugeridos: cadena vacía y una sola letra.

## Rúbrica ej08 · Promedio de una lista

Se valora que se revise la lista vacía antes de dividir y que el resultado sea decimal. Casos límite sugeridos: lista vacía y lista de un elemento.

## Rúbrica ej09 · Número primo

Se valora que la función revise todos los divisores necesarios antes de concluir que el número es primo y que no devuelva el resultado en la primera vuelta del ciclo. Casos límite sugeridos: 2, 4 y 9.

## Rúbrica ej10 · FizzBuzz

Se valora el orden de las condiciones, de modo que los múltiplos de 3 y de 5 a la vez se reconozcan primero, y que la función devuelva una lista. Casos límite sugeridos: n = 15 y n = 1.
