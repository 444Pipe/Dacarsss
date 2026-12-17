"""Carga los productos fotografiados en el local en diciembre de 2026.

Los datos viven en `catalogo/semillas/local.json` y las fotos, ya recortadas
sobre blanco con `tools/fotos-local.py`, en `catalogo/semillas/fotos-local/`.

Hace tres cosas distintas según el producto:

- **Nuevo** (`"nuevo": true`): lo crea, a cotizar. El precio se carga después
  desde el panel.
- **Ya estaba en el inventario** (entró del Excel sin foto ni texto): le pone
  las fotos y la ficha. Cada campo se escribe solo si está vacío o si sigue
  igual a como vino del Excel. Precio y existencias no se tocan.
- **Ya tenía ficha y fotos** (los curados): solo le suma la foto nueva.

Nunca pisa lo que se editó en el panel, y un producto del inventario que ya
no existe en la base (lo borraron) no se vuelve a crear.

    python manage.py productos_local             # completa lo que falte
    python manage.py productos_local --si-falta  # una sola vez (arranque)

`--si-falta` mira si ya está alguno de los productos nuevos: si está, la carga
ya se hizo y no toca nada. Así un producto o una foto que se borre desde el
panel no reaparece en el siguiente despliegue. Es todo o nada, igual que
`catalogo_inicial`: si una foto no sube, se reintenta en el próximo arranque.
"""

import json
import re
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import DatabaseError, transaction

from catalogo.management.commands.catalogo_inicial import SEMILLAS
from catalogo.management.commands.inventario_masivo import Command as Inventario
from catalogo.models import Categoria, ImagenProducto, Marca, Producto

FOTOS = SEMILLAS / "fotos-local"


def _leer(nombre):
    return json.loads((SEMILLAS / nombre).read_text(encoding="utf-8"))["productos"]


def _ya_tiene(producto, base):
    patron = re.compile(r"^%s(_[A-Za-z0-9]+)?(\.webp)?$" % re.escape(base))
    return any(patron.match(Path(i.imagen.name).name) for i in producto.imagenes.all())


class Command(BaseCommand):
    help = "Carga los productos fotografiados en el local (semillas/local.json)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--si-falta",
            action="store_true",
            help="No hace nada si la carga ya se hizo. Es el modo del arranque.",
        )

    def handle(self, *args, **opciones):
        si_falta = opciones["si_falta"]
        datos = _leer("local.json")

        if si_falta:
            try:
                nuevos = [p["slug"] for p in datos if p["nuevo"]]
                if Producto.objects.filter(slug__in=nuevos).exists():
                    return
            except DatabaseError:
                return

        try:
            with transaction.atomic():
                creados, completados = self._cargar(datos)
        except Exception as error:  # noqa: BLE001 — en el arranque nada puede tumbar el sitio
            if not si_falta:
                raise
            self.stderr.write(
                "productos_local: no se pudo cargar ({}: {}). No quedó nada a "
                "medias; se reintenta en el próximo arranque.".format(
                    type(error).__name__, error
                )
            )
            return

        self.stdout.write(
            self.style.SUCCESS(
                "{} producto(s) nuevo(s), {} completado(s).".format(creados, completados)
            )
        )

    def _cargar(self, datos):
        del_excel = {p["slug"]: p for p in _leer("inventario.json")}
        creados = completados = 0
        for d in datos:
            producto = Producto.objects.filter(slug=d["slug"]).first()
            if producto is None:
                if not d["nuevo"]:
                    self.stdout.write("  ? " + d["slug"] + " (no está en la base, se salta)")
                    continue
                producto = Producto(slug=d["slug"], categoria=self._categoria(d["categoria"]))
                self._escribir(producto, d, {})
                producto.instalacion = d["instalacion"]
                producto.destacado = d["destacado"]
                producto.save()
                creados += 1
            else:
                if "nombre" in d:
                    self._escribir(producto, d, del_excel.get(d["slug"], {}))
                    if not d["nuevo"] and not producto.imagenes.filter(referencia=False).exists():
                        # Primera vez que se completa: todavía no tenía foto real.
                        producto.instalacion = d["instalacion"]
                        producto.destacado = producto.destacado or d["destacado"]
                    producto.save()
                completados += 1
            self._fotos(producto, d["fotos"])
        return creados, completados

    @staticmethod
    def _categoria(nombre):
        return Inventario._por_slug(Categoria, nombre)

    @staticmethod
    def _escribir(producto, d, excel):
        """Llena la ficha sin pisar lo editado en el panel.

        Un campo se escribe si está vacío o si todavía tiene exactamente lo
        que trajo el Excel.
        """
        valores = {
            "nombre": d["nombre"],
            "resumen": d["resumen"],
            "descripcion": d["descripcion"],
            "caracteristicas": "\n".join(d["caracteristicas"]),
            "compatibilidad": d["compatibilidad"],
            "seo_titulo": d["seo_titulo"],
            "seo_descripcion": d["seo_descripcion"],
        }
        for campo, valor in valores.items():
            actual = getattr(producto, campo)
            if valor and (not actual or actual == excel.get(campo)):
                setattr(producto, campo, valor)
        if producto.marca_id is None and d["marca"]:
            producto.marca = Inventario._por_slug(Marca, d["marca"])

    @staticmethod
    def _fotos(producto, fotos):
        # Detrás de las que ya tenga, y por delante de una de referencia.
        orden = max(
            (i.orden + 1 for i in producto.imagenes.all() if not i.referencia), default=0
        )
        pendientes = [f for f in fotos if not _ya_tiene(producto, Path(f["archivo"]).stem)]
        if pendientes:
            for i in producto.imagenes.filter(referencia=True, tipo=ImagenProducto.PRODUCTO):
                i.orden += orden + len(pendientes)
                i.save(update_fields=["orden"])
        for n, f in enumerate(pendientes):
            imagen = ImagenProducto(producto=producto, alt=f["alt"], orden=orden + n)
            with (FOTOS / f["archivo"]).open("rb") as archivo:
                imagen.imagen.save(f["archivo"], File(archivo), save=True)
