# Cadenas y listas

## Cadenas de texto

Una cadena es una secuencia de caracteres y se puede recorrer con `for`. Métodos útiles: `.lower()` convierte a minúsculas, `.upper()` a mayúsculas y `len(texto)` da su longitud. El operador `in` pregunta si un carácter está dentro de otro texto: `'a' in 'casa'` es verdadero.

Las cadenas no se modifican: operaciones como `+` crean una cadena nueva. Para construir un resultado se parte de una cadena vacía `''` y se le va agregando texto.

## Listas

Una lista guarda varios valores en orden: `notas = [4, 3, 5]`. Se accede por posición empezando en 0, así que `notas[0]` es el primero. Con `.append(x)` se agrega un elemento al final.

Funciones comunes: `len(lista)` da la cantidad de elementos y `sum(lista)` suma los números. Dividir entre `len(lista)` cuando la lista está vacía produce un error, por eso conviene revisar ese caso antes.
