"""Ayuda para los tests de todas las apps."""

from catalogo.models import ImagenProducto, Producto


def crear_producto(foto=True, **datos):
    """Un producto con foto, que es lo que hace falta para verse en la web."""
    producto = Producto.objects.create(**datos)
    if foto:
        ImagenProducto.objects.create(producto=producto, imagen="p/prueba.webp")
    return producto
