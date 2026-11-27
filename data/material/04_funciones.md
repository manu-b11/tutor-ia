# Funciones

Una función agrupa instrucciones bajo un nombre para poder reutilizarlas. Se define con `def`, lleva parámetros entre paréntesis y la línea termina con dos puntos.

## Parámetros y return

Los parámetros son los datos de entrada. `return` entrega el resultado a quien llamó la función y termina su ejecución. Lo que se imprime con `print` no es lo mismo que lo que se devuelve con `return`.

```python
def doble(x):
    return x * 2
```

## Probar una función

Después de definirla, se llama con valores concretos, por ejemplo `doble(5)`, y se compara el resultado con lo que esperas. Probar con casos pequeños y con casos límite (como 0 o una lista vacía) ayuda a encontrar errores.

## Recursión

Una función recursiva se llama a sí misma. Necesita un caso base que detenga las llamadas; sin él, el programa falla por exceso de recursión.
