# Bucles

Un bucle repite instrucciones. Python tiene `for` y `while`.

## El bucle for y range

`for` recorre los elementos de una secuencia. `range(a, b)` produce los enteros desde `a` hasta `b - 1`: el final nunca se incluye.

```python
for k in range(1, 4):
    print(k * k)
```

Ese ejemplo imprime 1, 4 y 9. Si necesitas incluir el último número, suma 1 al límite.

## Acumuladores

Un acumulador es una variable que empieza en un valor inicial y se actualiza dentro del bucle, por ejemplo `cuenta = 0` y luego `cuenta += 1`. Si el acumulador empieza en un valor equivocado o se reinicia dentro del bucle, el resultado sale mal. Para productos se empieza en 1, no en 0.

## El bucle while

`while` repite mientras una condición sea verdadera. Hay que modificar algo dentro del bucle para que la condición llegue a ser falsa; si no, el programa nunca termina.
