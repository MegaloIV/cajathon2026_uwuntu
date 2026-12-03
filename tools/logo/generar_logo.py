"""
Vectoriza el logo de Caja Trujillo por piezas para poder animarlas en la intro.

Entrada: tools/logo/caja-trujillo-original.webp  (logo rojo y amarillo sobre fondo blanco)

Piezas:
  punto    : círculo amarillo de arriba (centro y radio por momentos de área)
  trazo    : pincelada amarilla de abajo
  cuerpo   : símbolo rojo (contorno + huecos, regla evenodd)
  caja     : palabra de la primera línea
  trujillo : palabra de la segunda línea

El trazado sale de campos continuos de cobertura (no de máscaras binarias), así el borde
antialias del original da la posición exacta del contorno con precisión de subpíxel.
La imagen se amplía ESCALA veces antes de trazar y cada contorno se simplifica con TOL px.
Las coordenadas se devuelven en píxeles del original.

Salida:
  frontend/src/lib/cajaTrujilloLogo.ts (piezas + cajas de cada pieza para recortes y animación)
  tools/logo/caja-trujillo.svg         (para revisar)

Uso: python tools/logo/generar_logo.py   (requiere numpy, scipy, pillow, scikit-image, shapely)
"""
import json
import os

import numpy as np
from PIL import Image
from scipy import ndimage
from shapely.geometry import Polygon
from skimage import measure

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
ORIGINAL = os.path.join(AQUI, "caja-trujillo-original.webp")
ESCALA = 3
TOL = 0.12  # px del original


def cargar():
    im = Image.open(ORIGINAL).convert("RGBA")
    fondo = Image.new("RGBA", im.size, "white")
    im = Image.alpha_composite(fondo, im).convert("RGB")
    w, h = im.size
    big = np.array(im.resize((w * ESCALA, h * ESCALA), Image.BICUBIC)).astype(float) / 255
    r, g, b = big[..., 0], big[..., 1], big[..., 2]
    # Rojo sobre blanco: el verde cae de 1 a 0. El amarillo apenas baja el verde (~0.75).
    rojo = np.clip(1 - g, 0, 1)
    # Amarillo sobre blanco: el azul cae de 1 a ~0.15; se excluye el rojo (verde bajo).
    amarillo = np.clip((1 - b) / 0.85, 0, 1) * (g > 0.55)

    op = np.array(im).astype(int)
    def media(m):
        return "#%02X%02X%02X" % tuple(int(round(v)) for v in op[m].mean(0))
    color_r = media((op[..., 0] > 230) & (op[..., 1] < 20) & (op[..., 2] < 20))
    color_a = media((op[..., 2] < 60) & (op[..., 1] > 170) & (op[..., 0] > 200))
    return rojo, amarillo, (w, h), color_r, color_a


def poligonos(campo):
    f = np.pad(campo, 2)
    f = ndimage.gaussian_filter(f, 0.6)
    polis = []
    for c in measure.find_contours(f, 0.5):
        pts = [((x - 2) / ESCALA, (y - 2) / ESCALA) for y, x in c]
        p = Polygon(pts)
        if p.area < 2:
            continue
        polis.append(p.simplify(TOL, preserve_topology=True))
    return polis


def a_path(polis):
    partes = []
    for p in polis:
        xs, ys = p.exterior.coords.xy
        pts = list(zip(xs, ys))[:-1]
        partes.append("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z")
    return "".join(partes)


def caja_de(polis, m=0.0):
    xs = [v for p in polis for v in p.exterior.coords.xy[0]]
    ys = [v for p in polis for v in p.exterior.coords.xy[1]]
    return {"x": round(min(xs) - m, 1), "y": round(min(ys) - m, 1),
            "w": round(max(xs) - min(xs) + 2 * m, 1), "h": round(max(ys) - min(ys) + 2 * m, 1)}


def main():
    rojo, amarillo, (w, h), color_r, color_a = cargar()

    # Amarillo: el componente más redondo es el punto; el otro, el trazo.
    lab, n = ndimage.label(amarillo > 0.5)
    comps = sorted(range(1, n + 1), key=lambda i: (lab == i).sum(), reverse=True)[:2]
    def redondez(i):
        ys, xs = np.nonzero(lab == i)
        return (lab == i).sum() / ((np.ptp(xs) + 1) * (np.ptp(ys) + 1))
    comps.sort(key=redondez, reverse=True)
    punto_m, trazo_m = lab == comps[0], lab == comps[1]
    ys, xs = np.nonzero(punto_m)
    area = amarillo[ndimage.binary_dilation(punto_m, iterations=3)].sum()
    punto = {"cx": round(xs.mean() / ESCALA, 2), "cy": round(ys.mean() / ESCALA, 2),
             "r": round(float(np.sqrt(area / np.pi)) / ESCALA, 2)}
    trazo_campo = amarillo * ndimage.binary_dilation(trazo_m, iterations=4)
    trazo_p = poligonos(trazo_campo)

    # Rojo: separar símbolo y letras por la columna vacía más ancha entre ambos.
    cols = (rojo > 0.5).any(0)
    tx = np.nonzero(trazo_m)[1].max()
    simbolo_fin = int(np.nonzero(cols[:tx + 1])[0].max())
    corte = simbolo_fin + int(np.argmax(cols[simbolo_fin + 1:])) // 2 + 1
    simbolo = rojo.copy(); simbolo[:, corte:] = 0
    letras = rojo.copy(); letras[:, :corte] = 0
    cuerpo_p = poligonos(simbolo)

    filas = np.nonzero((letras > 0.5).any(1))[0]
    vacias = [y for y in range(filas.min(), filas.max()) if not (letras[y] > 0.5).any()]
    corte_y = int(np.median(vacias)) if vacias else int((filas.min() + filas.max()) / 2)
    arriba = letras.copy(); arriba[corte_y:] = 0
    abajo = letras.copy(); abajo[:corte_y] = 0
    caja_p, trujillo_p = poligonos(arriba), poligonos(abajo)

    pr = punto["r"]
    cajas = {
        "symbol": caja_de(cuerpo_p + trazo_p + [Polygon([(punto["cx"] - pr, punto["cy"] - pr), (punto["cx"] + pr, punto["cy"] - pr),
                                                         (punto["cx"] + pr, punto["cy"] + pr), (punto["cx"] - pr, punto["cy"] + pr)])], 2),
        "stroke": caja_de(trazo_p, 2), "caja": caja_de(caja_p, 3), "trujillo": caja_de(trujillo_p, 3),
    }
    datos = {"viewBox": f"0 0 {w} {h}", "red": color_r, "yellow": color_a, "dot": punto,
             "body": a_path(cuerpo_p), "stroke": a_path(trazo_p), "caja": a_path(caja_p), "trujillo": a_path(trujillo_p),
             "boxes": cajas}

    ts = ("export const CAJA_TRUJILLO_LOGO = " + json.dumps(datos, indent=2, ensure_ascii=False) + ";\n")
    with open(os.path.join(RAIZ, "frontend", "src", "lib", "cajaTrujilloLogo.ts"), "w", encoding="utf-8") as f:
        f.write(ts)

    d = datos
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" fill="#fff"/>'
           f'<g fill="{color_r}" fill-rule="evenodd"><path d="{d["body"]}"/><path d="{d["caja"]}"/><path d="{d["trujillo"]}"/></g>'
           f'<path d="{d["stroke"]}" fill="{color_a}" fill-rule="evenodd"/>'
           f'<circle cx="{punto["cx"]}" cy="{punto["cy"]}" r="{punto["r"]}" fill="{color_a}"/></svg>')
    with open(os.path.join(AQUI, "caja-trujillo.svg"), "w", encoding="utf-8") as f:
        f.write(svg)
    print("listo:", w, "x", h, "· rojo", color_r, "· amarillo", color_a, "· punto", punto)
    print("cajas", cajas, "· bytes", len(ts))


if __name__ == "__main__":
    main()
