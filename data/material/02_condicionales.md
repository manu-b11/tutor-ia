# Condicionales

Un condicional ejecuta código solo si una condición es verdadera. La línea del `if` termina con dos puntos y el bloque va con sangría de 4 espacios.

## if, elif y else

```python
if temperatura > 30:
    mensaje = "calor"
elif temperatura > 15:
    mensaje = "templado"
else:
    mensaje = "frío"
```

Python evalúa las condiciones en orden y ejecuta solo el primer bloque cuya condición sea verdadera.

## Comparaciones

Para preguntar si dos valores son iguales se usa `==` (dos signos). También existen `!=`, `<`, `>`, `<=` y `>=`. Confundir `=` con `==` es un error muy común.

## Operadores lógicos

`and`, `or` y `not` combinan condiciones. `a > 0 and a < 10` es verdadera solo si ambas lo son.
