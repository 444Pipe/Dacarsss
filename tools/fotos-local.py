"""Fotos del local (diciembre de 2026) -> fotos de tienda sobre fondo blanco.

Toma las IMG_xxxx de `catalogo/FOTOS/`, recorta el producto y lo deja centrado
en un cuadrado blanco de 1200 px con sombra de apoyo. El producto es siempre
el de la foto real: no se genera ni se redibuja nada.

    python tools/fotos-local.py --cortes <carpeta para las máscaras>
    python tools/fotos-local.py --cortes <carpeta> --solo ome-mt64 sc2

Las máscaras salen de BiRefNet (rembg) y se guardan, porque tardan unos 20 s
cada una; la composición después es instantánea.

Opciones por foto (coordenadas en píxeles de la foto original):
  quad    las cuatro esquinas de la cara de la caja (arriba-izq, arriba-der,
          abajo-der, abajo-izq). Endereza la cara: sirve cuando la sostiene
          una mano o el modelo no la separa del fondo.
  poli    contorno a mano que reemplaza la máscara
  menos   contornos que se le restan a la máscara (una mano, una mesa)
  tapar   etiquetas con precio o código interno, que se dejan en blanco
  sin_blanco  quita lo más claro que ese valor (la espuma del empaque)
  borrar  igual, pero reconstruye la superficie que hay debajo
  centrar     no apoyarlo en el borde aunque la foto lo corte un poco
  girar   grados, en sentido antihorario
"""

import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter, ImageOps

RAIZ = Path(__file__).resolve().parents[1]
ORIGEN = RAIZ / "catalogo" / "FOTOS"
DESTINO = RAIZ / "catalogo" / "semillas" / "fotos-local"
LADO = 1200

FOTOS = {
    "ome-mt64": (9085, {"menos": [[(718, 0), (1080, 0), (1080, 400), (745, 400), (718, 200)]]}),
    "ome-espirales": (9086, {}),
    "warn-vr-evo-8s": (9087, {"menos": [[(320, 944), (420, 966), (528, 984), (532, 922), (620, 910), (1000, 913), (1050, 938), (1085, 930), (1095, 990), (1400, 985), (1400, 1080), (300, 1080)]]}),
    "powerbass-xl1250": (9089, {"menos": [[(380, 814), (830, 796), (1350, 772), (1350, 1080), (380, 1080)]]}),
    "iceco-gris-frente": (9090, {}),
    "iceco-gris-abierta": (9091, {}),
    "iceco-gris-lado": (9092, {}),
    "iceco-gris-34": (9093, {}),
    "iceco-apl55-frente": (9094, {}),
    "iceco-apl55-34": (9095, {}),
    "iceco-apl55-panel": (9096, {}),
    "iceco-apl55-abierta": (9097, {"menos": [[(1365, 0), (1920, 0), (1920, 1080), (1540, 1080), (1535, 800), (1480, 590), (1410, 480), (1365, 360)]]}),
    "antivuelco-frente": (9098, {}),
    "antivuelco-lateral": (9099, {}),
    "novotec-barras": (9100, {}),
    "copas-burbuja": (9101, {}),
    "copas-txl": (9102, {}),
    "carblock": (9103, {}),
    "emblema-toyota": (9104, {"menos": [[(960, 0), (1920, 0), (1920, 700), (1615, 610), (1665, 295), (985, 205), (960, 215)]]}),
    "hilux-cromo": (9105, {}),
    "kit-emblemas-hilux": (9106, {}),
    "emblema-mazda": (9107, {}),
    "reflector-led": (9108, {}),
    "little-dog-mint": (9109, {}),
    "stop-hilux": (9110, {}),
    "little-dog-black": (9111, {"poli": [(68, 190), (75, 150), (95, 122), (130, 108), (920, 92), (965, 100), (995, 130), (1007, 180), (1015, 1640), (1005, 1680), (975, 1710), (930, 1722), (150, 1712), (105, 1700), (80, 1670), (70, 1620)]}),
    "little-dog-cherry": (9112, {}),
    "little-dog-new-car": (9113, {}),
    "little-dog-fruit": (9114, {}),
    "forro-llave-novotec": (9115, {}),
    "timon-lc250-piano": (9116, {"menos": [[(600, 1022), (1250, 1022), (1250, 1080), (600, 1080)], [(1462, 560), (1600, 560), (1600, 900), (1385, 900), (1425, 800), (1448, 700)]]}),
    "apliques-carbono": (9117, {"sin_blanco": 130}),
    "jlt-3": (9118, {}),
    "led-headlight-h4": (9119, {}),
    "imax-pro-abierto": (9120, {}),
    "bola-tiro": (9121, {}),
    "tapa-timon-toyota": (9122, {}),
    "switch-assembly-1": (9125, {}),
    "switch-assembly-2": (9124, {}),
    "pioneer-ap6650": (9126, {}),
    "farola-lc70": (9127, {}),
    "navimeta-12": (9128, {}),
    "novotec-clear-vision": (9129, {}),
    "pioneer-a245": (9130, {}),
    "pantalla-android": (9131, {}),
    "sc-dcs-40": (9133, {"poli": [(0, 415), (480, 364), (840, 332), (1000, 320), (1300, 290), (1600, 252), (1640, 254), (1666, 268), (1641, 382), (1350, 446), (1100, 496), (1000, 528), (850, 560), (800, 572), (600, 610), (400, 666), (100, 736), (0, 678)]}),
    "timon-gr-beige": (9140, {"menos": [[(850, 987), (1130, 987), (1130, 1080), (850, 1080)]]}),
    "timon-lc250-rojo": (9141, {"menos": [[(0, 0), (560, 0), (540, 340), (505, 400), (487, 450), (475, 500), (466, 550), (459, 600), (450, 700), (250, 1080), (0, 1080)], [(500, 1004), (1300, 1004), (1300, 1080), (500, 1080)]]}),
    "timon-gr-piano": (9142, {"menos": [[(1590, 0), (1920, 0), (1920, 1080), (1590, 1080)], [(800, 1057), (1180, 1057), (1180, 1080), (800, 1080)]], "centrar": True}),
    "timon-gr-cuero-plata": (9143, {"menos": [[(0, 0), (400, 0), (400, 1080), (0, 1080)]], "centrar": True}),
    "timon-lc250-cuero": (9144, {"menos": [[(1500, 0), (1920, 0), (1920, 1080), (1260, 1080), (1300, 955), (1350, 922), (1376, 882), (1402, 830), (1416, 780), (1437, 720), (1457, 650), (1472, 610), (1494, 500)], [(1182, 645), (1270, 640), (1300, 650), (1340, 645), (1364, 662), (1350, 698), (1334, 718), (1290, 752), (1264, 798), (1243, 828), (1190, 828)], [(820, 974), (1160, 974), (1160, 1080), (820, 1080)]]}),
    "timon-gr-carbono": (9145, {"menos": [[(0, 0), (440, 0), (455, 600), (480, 740), (530, 860), (590, 950), (590, 1080), (0, 1080)], [(850, 1052), (1180, 1052), (1180, 1080), (850, 1080)]], "centrar": True}),
    "timon-gr-carbono-rojo": (9146, {"menos": [[(1700, 0), (1920, 0), (1920, 1080), (1440, 1080), (1435, 1006), (1485, 991), (1510, 967), (1548, 942), (1580, 890), (1615, 840), (1690, 700)], [(880, 1004), (1440, 1004), (1440, 1080), (880, 1080)]], "centrar": True}),
    "timon-gr-cuero-negro": (9147, {"menos": [[(0, 0), (548, 0), (548, 1080), (0, 1080)], [(900, 1038), (1360, 1038), (1360, 1080), (900, 1080)]], "centrar": True}),
    "timon-clasico-gris": (9148, {"centrar": True}),
    "black-odor-gel": (9149, {}),
    "black-odor-caja": (9150, {}),
    "pomo-gr-sport": (9151, {}),
    "pomo-gr-carbono": (9152, {}),
    "emblema-gr": (9153, {}),
    "jcm-aroma": (9154, {}),
    "wurth-antiempanante": (9155, {}),
    "black-odor-blues": (9156, {}),
    "wurth-quick-fresh": (9157, {}),
    "wurth-espuma": (9158, {}),
    "llavero-gr": (9159, {}),
    "novo-tl1171": (9160, {}),
    "ambiente-18-2": (9161, {"tapar": [[(222, 488), (374, 474), (380, 580), (230, 594)]]}),
    "jlt-parking": (9162, {}),
    "ultra-ut5100": (9163, {}),
    "osram-trunk-3": (9164, {}),
    "tury-1": (9165, {}),
    "tury-2": (9166, {"centrar": True}),
    "smart-key-3": (9167, {}),
    "loyta-2": (9168, {}),
    "cam-waterproof-3": (9169, {"tapar": [[(1466, 522), (1532, 590), (1396, 968), (1322, 905)]]}),
    "sc-11000": (9170, {}),
    "tobys-tf150": (9171, {}),
    "xt65-h4-estuche": (9172, {"borrar": [[(303, 1022), (460, 926), (545, 1016), (393, 1124)], [(306, 994), (358, 958), (362, 968), (314, 1002)]]}),
    "xt65-h4-par": (9173, {}),
    "sc-20000": (9174, {}),
    "sc-30000": (9175, {}),
    "sc-chase": (9176, {}),
    "sc-3pro": (9177, {"quad": [(66, 519), (960, 485), (910, 1601), (108, 1500)]}),
    "sc-m7": (9178, {"quad": [(262, 166), (1698, 196), (1738, 928), (258, 960)]}),
    "sc2": (9179, {"quad": [(322, 0), (1565, 0), (1622, 1015), (272, 1012)]}),
    "hertz-marine-88": (9180, {"quad": [(94, 64), (1820, 52), (1900, 950), (24, 960)]}),
    "audison-apk690": (9181, {"menos": [[(300, 932), (1600, 928), (1600, 1080), (300, 1080)]]}),
    "audison-apk163": (9182, {}),
    "audison-apbx10": (9183, {}),
    "jl-twk88": (9184, {}),
    "powerbass-s10t": (9185, {"tapar": [[(1380, 350), (1560, 337), (1560, 441), (1380, 454)]], "quad": [(560, 50), (1582, 46), (1558, 975), (650, 972)]}),
    "hertz-dcx130": (9186, {}),
    "hertz-dsk165": (9187, {}),
    "hertz-dcx165": (9188, {}),
    "powerbass-pbm600": (9189, {"borrar": [[(952, 290), (1140, 293), (1120, 630), (932, 602)]]}),
    "auxbeam-control": (9190, {}),
    "ateck-c652": (9191, {}),
    "hertz-v4c": (9192, {"menos": [[(1680, 60), (1920, 60), (1920, 300), (1706, 300)]]}),
    "hertz-v5": (9193, {"poli": [(222, 88), (262, 92), (1538, 183), (1535, 935), (1515, 964), (800, 1018), (282, 1053), (222, 1040)]}),
    "hertz-marine-10": (9194, {}),
    "hertz-torre-8": (9195, {}),
    "audison-avk6a": (9196, {"girar": 180}),
    "audison-av10": (9197, {}),
    "jbl-nano": (9198, {}),
    "plumilla-delujo": (9199, {"poli": [(970, 119), (1050, 119), (1055, 336), (1059, 525), (1066, 761), (993, 764), (980, 561), (977, 380)], "girar": -18}),
    "plumilla-metallic": (9200, {"poli": [(465, 55), (531, 55), (526, 264), (522, 447), (516, 697), (445, 700), (450, 484), (457, 295)], "girar": -18}),
}


def abrir(numero):
    return ImageOps.exif_transpose(
        Image.open(ORIGEN / "IMG_{}.JPG.jpeg".format(numero))
    ).convert("RGB")


def mascara(im, numero, cortes):
    ruta = cortes / "{}.png".format(numero)
    if not ruta.exists():
        from rembg import new_session, remove

        global _sesion
        if "_sesion" not in globals():
            _sesion = new_session("birefnet-general")
        remove(im, session=_sesion, only_mask=True).convert("L").save(ruta)
    alfa = np.asarray(Image.open(ruta), np.float32) / 255
    return np.clip((alfa - 0.35) / 0.4, 0, 1)


def contorno(forma, puntos):
    """Un polígono como máscara de borde suave."""
    m = np.zeros(forma, np.uint8)
    cv2.fillPoly(m, [np.array(puntos, np.int32)], 255, lineType=cv2.LINE_AA)
    return cv2.GaussianBlur(m, (3, 3), 0).astype(np.float32) / 255


def limpiar(alfa):
    """Saca las motas sueltas: se queda con los pedazos de tamaño razonable."""
    n, etiquetas, datos, _ = cv2.connectedComponentsWithStats((alfa > 0.5).astype(np.uint8), 8)
    if n <= 1:
        raise ValueError("no se encontró el producto")
    areas = datos[:, cv2.CC_STAT_AREA]
    minimo = 0.03 * areas[1:].max()
    buenas = np.isin(etiquetas, [i for i in range(1, n) if areas[i] >= minimo]).astype(np.uint8)
    return alfa * cv2.dilate(buenas, np.ones((5, 5), np.uint8))


def revelar(rgb):
    """Abre las sombras: las fotos vienen muy contrastadas y lo negro se empasta."""
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    luz = lab[..., 0].astype(np.float32) / 255
    luz = luz + 0.55 * luz * (1 - luz) ** 3 + 0.03 * (1 - luz) ** 4
    lab[..., 0] = np.clip(luz * 255, 0, 255).astype(np.uint8)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)


def recortar(nombre, cortes):
    numero, op = FOTOS[nombre]
    im = abrir(numero)
    rgb = np.asarray(im).copy()
    for zona in op.get("tapar", []):
        m = contorno(rgb.shape[:2], zona)[..., None]
        dentro = rgb[m[..., 0] > 0.9]
        papel = np.percentile(dentro, 80, axis=0)
        rgb = (rgb * (1 - m) + papel * m).astype(np.uint8)

    for zona in op.get("borrar", []):
        m = (contorno(rgb.shape[:2], zona) > 0).astype(np.uint8)
        liso = cv2.inpaint(rgb, cv2.dilate(m, np.ones((5, 5), np.uint8)), 9, cv2.INPAINT_TELEA)
        liso = cv2.GaussianBlur(liso, (0, 0), 9).astype(np.float32)
        liso += np.random.default_rng(1).normal(0, 5, rgb.shape[:2])[..., None]
        m = cv2.GaussianBlur(cv2.dilate(m, np.ones((5, 5), np.uint8)).astype(np.float32), (7, 7), 0)
        rgb = np.clip(rgb * (1 - m[..., None]) + liso * m[..., None], 0, 255).astype(np.uint8)

    if op.get("quad"):
        p = np.array(op["quad"], np.float32)
        ancho = (np.linalg.norm(p[1] - p[0]) + np.linalg.norm(p[2] - p[3])) / 2
        alto = (np.linalg.norm(p[3] - p[0]) + np.linalg.norm(p[2] - p[1])) / 2
        k = max(1, 1100 / max(ancho, alto))
        ancho, alto = round(ancho * k), round(alto * k)
        destino = np.array([[0, 0], [ancho, 0], [ancho, alto], [0, alto]], np.float32)
        rgb = cv2.warpPerspective(
            rgb, cv2.getPerspectiveTransform(p, destino), (ancho, alto), flags=cv2.INTER_CUBIC
        )
        alfa = np.ones((alto, ancho), np.float32)
    elif op.get("poli"):
        alfa = contorno(rgb.shape[:2], op["poli"])
    else:
        alfa = mascara(im, numero, cortes)
    for zona in op.get("menos", []):
        alfa = alfa * (1 - contorno(rgb.shape[:2], zona))
    if op.get("sin_blanco"):
        gris = cv2.GaussianBlur(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), (3, 3), 0)
        alfa = alfa * (gris < op["sin_blanco"])
        alfa = cv2.GaussianBlur(alfa.astype(np.float32), (3, 3), 0)
    alfa = limpiar(alfa)

    rgba = Image.fromarray(np.dstack([revelar(rgb), (alfa * 255).astype(np.uint8)]), "RGBA")
    if op.get("girar"):
        rgba = rgba.rotate(op["girar"], resample=Image.BICUBIC, expand=True)
    caja = rgba.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    # Si el producto se sale de la foto, se apoya en ese mismo borde del
    # cuadrado: se lee como un encuadre cerrado y no como un corte.
    toca = None
    if not (op.get("quad") or op.get("girar") or op.get("centrar")):
        a = np.asarray(rgba.getchannel("A")) > 128
        largos = {"arriba": a[:3].any(0).sum(), "abajo": a[-3:].any(0).sum(),
                  "izq": a[:, :3].any(1).sum(), "der": a[:, -3:].any(1).sum()}
        toca = {k for k, v in largos.items() if v > 60}
    return rgba.crop(caja), toca or set()


def componer(prod, toca):
    escala = min(LADO * 0.86 / prod.width, LADO * 0.82 / prod.height)
    prod = prod.resize((round(prod.width * escala), round(prod.height * escala)), Image.LANCZOS)
    x, y = (LADO - prod.width) // 2, (LADO - prod.height) // 2
    if "der" in toca and "izq" not in toca:
        x = LADO - prod.width
    if "izq" in toca and "der" not in toca:
        x = 0
    if "arriba" in toca and "abajo" not in toca:
        y = 0
    if "abajo" in toca and "arriba" not in toca:
        y = LADO - prod.height

    lienzo = Image.new("RGBA", (LADO, LADO), (255, 255, 255, 255))
    alfa = Image.new("L", (LADO, LADO), 0)
    alfa.paste(prod.getchannel("A"), (x, y))
    for dy, radio, fuerza in ((16, 24, 0.20), (5, 6, 0.16)):
        s = Image.new("L", (LADO, LADO), 0)
        s.paste(alfa, (0, dy))
        s = s.filter(ImageFilter.GaussianBlur(radio)).point(lambda v, f=fuerza: int(v * f))
        capa = Image.new("RGBA", (LADO, LADO), (25, 32, 48, 255))
        capa.putalpha(s)
        lienzo.alpha_composite(capa)
    lienzo.alpha_composite(prod, (x, y))
    return lienzo.convert("RGB")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cortes", required=True, type=Path)
    parser.add_argument("--solo", nargs="*")
    args = parser.parse_args()
    args.cortes.mkdir(parents=True, exist_ok=True)
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nombre in args.solo or FOTOS:
        prod, toca = recortar(nombre, args.cortes)
        componer(prod, toca).save(DESTINO / (nombre + ".webp"), "WEBP", quality=86, method=6)
        print(nombre, "toca " + ",".join(sorted(toca)) if toca else "")


if __name__ == "__main__":
    main()
