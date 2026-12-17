# -*- coding: utf-8 -*-
"""
build.py — Excel Wyscout por posición + nombres + fotos + mapas + radares  ->  docs/ (la página)
===============================================================================================
Uso:   python build.py

Hay dos modos (se elige solo):
  A) LISTA (si existe ARCHIVO_LISTA, la hoja "lista_fichas" que se llena desde la página):
     cada renglón = una ficha (ID | Liga | Posición | Nombre completo | Comparar con 1 | Comparar con 2).
     Los datos se toman de ARCHIVO_BASE ("Data Wyscout 26-27.xlsx", una hoja por liga) y los radares
     se generan solos con radares.py (si falla, se usan los de CARPETA_RADARES).
  B) EXCEL POR POSICIÓN (el de siempre), si no hay lista:

Flujo modo B
  1. Cada .xlsx de CARPETA_EXCEL es una POSICIÓN (delantero.xlsx, central.xlsx...).
     Cada fila del Excel es un jugador con ficha.
  2. El nombre que se imprime es el NOMBRE COMPLETO de CARPETA_NOMBRES
     (NOMBRE EXCEL | NOMBRE COMPLETO). Si no está, se usa el del Excel.
  3. Fotos, mapas y radares se buscan con el nombre tal cual viene en el Excel
     (también sirve el nombre completo):
        datos/fotos/A. Bertaccini.png
        datos/mapas/A. Bertaccini.png
        datos/radar/A. Bertaccini/promedio.png | jugador.png | <vs>.png

Genera
  docs/data/fichas.js        datos que usa la página
  docs/img/fotos|mapas|radares
  reporte_build.txt          a quién le falta algo
"""
import json
import math
import os
import re
import sys
import unicodedata
from datetime import date, datetime

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageOps

import config as C
from radares import leer_excel as _xlsx       # calamine: lee los Excel ≈8 veces más rápido

# Rutas propias de cada compu (trabajo / casa): config_local.py NO se sube a GitHub.
try:
    import config_local as _L
    for _k in dir(_L):
        if _k.isupper():
            setattr(C, _k, getattr(_L, _k))
    print("Usando rutas de config_local.py")
except ImportError:
    pass
# Rutas a lo que bajó descargar_drive.py (GitHub Actions o actualizar.bat con llave). Tampoco se sube.
try:
    import config_auto as _A
    for _k in dir(_A):
        if _k.isupper():
            setattr(C, _k, getattr(_A, _k))
    print("Usando datos bajados de Drive (config_auto.py)")
except ImportError:
    pass

# python build.py --femenil  -> la sección Femenil de la página (docs/femenil/), con la data_fichas y la base
# de Femenil (RAMA_FEMENIL en config_auto.py, que escribe descargar_drive.py). Sin --femenil -> Varonil (docs/).
MODO_FEMENIL = "--femenil" in sys.argv
if MODO_FEMENIL:
    _rf = getattr(C, "RAMA_FEMENIL", None)
    if not _rf:
        print("[ERROR] No hay datos de Femenil (RAMA_FEMENIL en config_auto.py). Corre descargar_drive.py con la llave\n"
              "  y revisa que la carpeta 'Scouting 26-27' esté compartida con la cuenta de servicio.")
        sys.exit(1)
    for _k, _v in _rf.items():
        setattr(C, _k, _v)
    C.LIGA_REFERENCIA = getattr(C, "FEMENIL_LIGA_REFERENCIA", "Liga MX Femenil")
    C.FACTOR_LIGA = getattr(C, "FEMENIL_FACTOR_LIGA", {})          # en Femenil no hay ajuste por nivel de liga
    print("Rama: Femenil")
from paises import PAISES

# Temporadas (solo Varonil). La actual va en docs/ como siempre; cada anterior en docs/<temporada>/ (p. ej. docs/25-26/)
# con su propia base (TEMPORADAS_BASE de config_auto.py) y solo las fichas de lista_fichas con esa Temporada
# (columna "Temporada"; vacía = la actual).
#   python build.py --temporada 25-26   -> solo esa temporada
#   python build.py --temporadas        -> todas las anteriores (si una no tiene base, se deja como estaba)
TEMPORADA_ACTUAL = str(getattr(C, "TEMPORADA_ACTUAL", None) or "26-27")
TEMPORADAS_ANTERIORES = list(getattr(C, "TEMPORADAS_ANTERIORES", None) or ["25-26", "24-25"])
_i = sys.argv.index("--temporada") if "--temporada" in sys.argv else -1
TEMPORADA = sys.argv[_i + 1] if 0 <= _i < len(sys.argv) - 1 else TEMPORADA_ACTUAL
MODO_TEMPORADA = TEMPORADA != TEMPORADA_ACTUAL and not MODO_FEMENIL
if MODO_TEMPORADA:
    if not re.fullmatch(r"\d{2}-\d{2}", TEMPORADA):
        print(f"[ERROR] Temporada inválida: {TEMPORADA} (ejemplo: 25-26)")
        sys.exit(1)
    _b = (getattr(C, "TEMPORADAS_BASE", None) or {}).get(TEMPORADA)
    if not _b:
        print(f"[AVISO] Temporada {TEMPORADA}: no hay base de datos (TEMPORADAS_BASE de config_auto.py). "
              "Se deja como estaba.")
        sys.exit(0)
    BASE_ACTUAL = getattr(C, "ARCHIVO_BASE", None)  # "Comparar con" y el promedio de liga: SIEMPRE la temporada actual
    C.ARCHIVO_BASE = _b
    C.COMBINAR_EXCEL = False                     # los Excel por posición son de la temporada actual
    print(f"Temporada: {TEMPORADA}")

BASE = os.path.dirname(os.path.abspath(__file__))
# python build.py --pumas  -> fichas de jugadores de Pumas SOLO en esta compu (carpeta pumas_local/, no se sube
# a GitHub ni toca la página). Sin --pumas -> la página de siempre (docs/), ya sin jugadores de Pumas.
# python build.py --pumas --web  -> las mismas fichas de Pumas para la página en internet (docs/pumas/ = <página>/pumas/).
MODO_PUMAS = "--pumas" in sys.argv and not MODO_FEMENIL
MODO_WEB = MODO_PUMAS and "--web" in sys.argv
DOCS = (os.path.join(BASE, "docs", "femenil") if MODO_FEMENIL
        else os.path.join(BASE, "docs", TEMPORADA) if MODO_TEMPORADA and not MODO_PUMAS
        else os.path.join(BASE, "docs", "pumas") if MODO_WEB
        else os.path.join(BASE, "pumas_local" if MODO_PUMAS else "docs"))
OUT_DATA = os.path.join(DOCS, "data", "fichas.js")
OUT_OPCIONES = os.path.join(DOCS, "data", "opciones.js")
OUT_IMG = {k: os.path.join(DOCS, "img", k) for k in ("fotos", "mapas", "radares")}
REPORTE = os.path.join(BASE, "reporte_pumas.txt" if MODO_PUMAS else "reporte_femenil.txt" if MODO_FEMENIL
                       else f"reporte_{TEMPORADA}.txt" if MODO_TEMPORADA else "reporte_build.txt")

cfg = lambda nombre, default=None: getattr(C, nombre, default)  # noqa: E731


# ============================================================================= utilidades
def ruta(p):
    return p if os.path.isabs(p) else os.path.join(BASE, p)


def slug(texto):
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")


def es_vacio(v):
    return v is None or (isinstance(v, float) and math.isnan(v)) or str(v).strip() in {"", "nan", "NaT", "None"}


def to_number(x):
    if es_vacio(x):
        return np.nan
    if isinstance(x, (int, float, np.integer, np.floating)):
        return float(x)
    s = str(x).strip().replace("%", "").replace("\xa0", "").replace(" ", "")
    if s.lower() in {"nan", "none", "null", "-"}:
        return np.nan
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) in (1, 2) else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return np.nan


def leer_carpeta(carpeta, ext=(".xlsx", ".xlsm", ".xls")):
    carpeta = ruta(carpeta)
    if not os.path.isdir(carpeta):
        return []
    return sorted(os.path.join(carpeta, f) for f in os.listdir(carpeta)
                  if f.lower().endswith(ext) and not f.startswith("~$"))


# ============================================================================= imágenes
def indexar_imagenes(carpeta, recursivo=True):
    idx = {}
    carpeta = ruta(carpeta)
    if not os.path.isdir(carpeta):
        print(f"  [aviso] no existe la carpeta {carpeta}")
        return idx
    for raiz, _, archivos in os.walk(carpeta):
        for a in sorted(archivos):
            stem, ext = os.path.splitext(a)
            if ext.lower() in C.EXTENSIONES_IMAGEN:
                idx.setdefault(slug(stem), os.path.join(raiz, a))
        if not recursivo:
            break
    return idx


def indexar_radares(carpeta):
    """Radares por jugador y posición. Acepta cualquiera de estas formas:
        radar/<Nombre>/<Posición>/jugador.png     (jugador evaluado en varias posiciones)
        radar/<Posición>/<Nombre>/jugador.png
        radar/<Nombre>/jugador.png                (sin posición: sirve para todas)
    La carpeta de posición se reconoce igual que los Excel ("central", "Mediocampista", "medio"...).
    Devuelve {(slug(nombre), posición o None): {"promedio", "jugador", "vs", "ignorados"}}."""
    out = {}
    carpeta = ruta(carpeta)
    if not os.path.isdir(carpeta):
        print(f"  [aviso] no existe la carpeta {carpeta}")
        return out
    k_prom, k_jug = slug(cfg("RADAR_PROMEDIO", "promedio")), slug(cfg("RADAR_JUGADOR", "jugador"))
    for raiz, _, archivos in os.walk(carpeta):
        imgs = sorted(f for f in archivos if os.path.splitext(f)[1].lower() in C.EXTENSIONES_IMAGEN)
        rel = os.path.relpath(raiz, carpeta)
        if not imgs or rel == ".":
            continue
        partes = rel.split(os.sep)
        if len(partes) == 1:
            nombre, pos = partes[0], None
        elif len(partes) == 2:
            p0, p1 = posicion_de(partes[0]), posicion_de(partes[1])
            if p1 and not p0:
                nombre, pos = partes[0], p1
            elif p0 and not p1:
                nombre, pos = partes[1], p0
            else:
                print(f"  [aviso] radares: no sé cuál es la posición en '{rel}'; se omite")
                continue
        else:
            print(f"  [aviso] radares: carpeta con demasiados niveles '{rel}'; se omite")
            continue
        r = {}
        for f in imgs:
            s = slug(os.path.splitext(f)[0])
            if s == k_prom:
                r["promedio"] = os.path.join(raiz, f)
            elif s == k_jug:
                r["jugador"] = os.path.join(raiz, f)
        # radar vs = solo "<Nombre del jugador>_<otro jugador>.png"; cualquier otro nombre se ignora
        pref = slug(nombre) + "_"
        otros = [f for f in imgs if slug(os.path.splitext(f)[0]) not in (k_prom, k_jug)]
        r["vs"] = [os.path.join(raiz, f) for f in otros if slug(os.path.splitext(f)[0]).startswith(pref)]
        r["ignorados"] = [f"{rel}/{f}" for f in otros if not slug(os.path.splitext(f)[0]).startswith(pref)]
        out[(slug(nombre), pos)] = r
    return out


def buscar_radares(idx, posicion, *claves):
    """Primero los de esa posición; si no hay, los que no tienen posición."""
    for pos in (posicion, None):
        for k in claves:
            if k and (slug(k), pos) in idx:
                return idx[(slug(k), pos)]
    return {}


def buscar(idx, *claves):
    for k in claves:
        if k and slug(k) in idx:
            return idx[slug(k)]
    return None


# Fotos, mapas y radares de Drive: se reconocen por su CONTENIDO (no por la fecha del archivo, que en GitHub
# siempre parece nueva). Si la imagen de origen y los ajustes son iguales a la vez pasada, no se vuelve a procesar.
_HUELLAS_IMG_RUTA = os.path.join(DOCS, "img", ".huellas_img.json")
_HUELLAS_IMG = None


def _huellas_img():
    global _HUELLAS_IMG
    if _HUELLAS_IMG is None:
        try:
            _HUELLAS_IMG = json.load(open(_HUELLAS_IMG_RUTA, encoding="utf-8"))
        except (OSError, ValueError):
            _HUELLAS_IMG = {}
    return _HUELLAS_IMG


def guardar_huellas_img():
    if _HUELLAS_IMG is None:
        return
    vivas = {k: v for k, v in _HUELLAS_IMG.items() if os.path.exists(os.path.join(DOCS, k))}
    os.makedirs(os.path.dirname(_HUELLAS_IMG_RUTA), exist_ok=True)
    with open(_HUELLAS_IMG_RUTA, "w", encoding="utf-8") as f:
        json.dump(vivas, f, indent=0, sort_keys=True)


def al_dia(src, dst):
    """True si dst ya se hizo con esta misma imagen y estos ajustes. Si no, lo anota (se va a procesar ahora)."""
    import hashlib
    ajustes = [cfg("FOTO_TAMANO"), cfg("FOTO_ALTO_JUGADOR", 0.86), cfg("MAPA_LADO_MAX"), cfg("RADAR_LADO_MAX"), "img-1"]
    h = hashlib.sha1(open(src, "rb").read() + repr(ajustes).encode()).hexdigest()
    clave = os.path.relpath(dst, DOCS).replace(os.sep, "/")
    ok = os.path.exists(dst) and _huellas_img().get(clave) == h
    _huellas_img()[clave] = h
    return ok


def _mascara_jugador(im):
    """Máscara de lo que NO es fondo (transparente o blanco)."""
    rgba = np.asarray(im.convert("RGBA")).astype(np.int16)
    alfa = rgba[..., 3]
    if alfa.min() < 250:
        return alfa > 25
    rgb = rgba[..., :3]
    return (rgb.min(axis=2) < 232) | ((rgb.max(axis=2) - rgb.min(axis=2)) > 18)


def procesar_foto(src, dst):
    """Recorta al jugador y lo escala igual para todas las fotos (mismo alto, pegado abajo)."""
    if al_dia(src, dst):
        return
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGBA")
    W, H = C.FOTO_TAMANO
    lienzo = Image.new("RGB", (W, H), (255, 255, 255))
    mask = _mascara_jugador(im)
    filas, cols = np.where(mask)
    if len(filas) < 50:
        plano = Image.new("RGB", im.size, (255, 255, 255))
        plano.paste(im, mask=im.split()[-1])
        ImageOps.fit(plano, (W, H), Image.LANCZOS, centering=(0.5, 0.2)).save(dst, "JPEG", quality=88)
        return
    original = im.crop((cols.min(), filas.min(), cols.max() + 1, filas.max() + 1))
    m0 = _mascara_jugador(original)
    banda = np.where(m0[int(original.height * 0.9):].any(axis=0))[0]
    ancho_hombros = (banda.max() - banda.min() + 1) if len(banda) else original.width
    esc = (cfg("FOTO_ALTO_JUGADOR", 0.86) * H) / original.height
    esc = max(esc, (W * 1.02) / ancho_hombros)
    sujeto = original.resize((max(1, round(original.width * esc)), max(1, round(original.height * esc))), Image.LANCZOS)
    m2 = _mascara_jugador(sujeto)
    cabeza = np.where(m2[: max(1, sujeto.height // 3)])[1]
    cx = cabeza.mean() if len(cabeza) else sujeto.width / 2
    hombros = np.where(m2[int(sujeto.height * 0.9):].any(axis=0))[0]
    x = round(W / 2 - cx)
    if len(hombros):
        x = min(x, -int(hombros.min()))
        x = max(x, W - int(hombros.max()) - 1)
    y = H - sujeto.height if sujeto.height <= H * 0.96 else round(H * 0.04)
    lienzo.paste(sujeto, (x, y), sujeto)
    lienzo.save(dst, "JPEG", quality=88, optimize=True)


def procesar_mapa(src, dst):
    if al_dia(src, dst):
        return
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGBA")
    im.thumbnail((C.MAPA_LADO_MAX, C.MAPA_LADO_MAX), Image.LANCZOS)
    fondo = Image.new("RGB", im.size, (255, 255, 255))
    fondo.paste(im, mask=im.split()[-1])
    fondo.save(dst, "JPEG", quality=88, optimize=True)


def _quitar_fondo_liso(im):
    """Radar guardado sin transparencia: vuelve transparente el fondo liso que toca las orillas
    (el círculo de en medio y los gajos no se tocan)."""
    rgb = im.convert("RGB")
    W, H = rgb.size
    marca = (255, 0, 254)
    for xy in ((0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1)):
        if rgb.getpixel(xy) != marca:
            ImageDraw.floodfill(rgb, xy, marca, thresh=10)
    a = np.asarray(rgb)
    fondo = (a[..., 0] == 255) & (a[..., 1] == 0) & (a[..., 2] == 254)
    out = np.asarray(im.convert("RGBA")).copy()
    out[fondo, 3] = 0
    return Image.fromarray(out, "RGBA")


def procesar_radar(src, dst):
    if al_dia(src, dst):
        return
    recortar_radar(src, dst)


def recortar_radar(src, dst):
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGBA")
    if np.asarray(im)[..., 3].min() >= 250:
        im = _quitar_fondo_liso(im)
    caja = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    if caja:
        pad = round(0.01 * max(im.size))
        im = im.crop((max(0, caja[0] - pad), max(0, caja[1] - pad),
                      min(im.width, caja[2] + pad), min(im.height, caja[3] + pad)))
    im.thumbnail((C.RADAR_LADO_MAX, C.RADAR_LADO_MAX), Image.LANCZOS)
    im.save(dst, "PNG", optimize=True)


# ============================================================================= nombres completos
def cargar_nombres():
    """Nombres completos y videos (NOMBRE EXCEL | NOMBRE COMPLETO | VIDEO opcional), de:
      1. CARPETA_NOMBRES (Excel/CSV, la carpeta nombres_y_video de antes), y
      2. la pestaña "Nombres y video" de lista_fichas (ahí guarda la página los videos). Esta gana.
    Devuelve ({slug(nombre Excel): nombre completo}, {slug(nombre Excel): link del video})."""
    out, videos = {}, {}
    fuentes = []
    for path in leer_carpeta(cfg("CARPETA_NOMBRES", "datos/nombres"), (".xlsx", ".xlsm", ".xls", ".csv")):
        fuentes.append((path, {"csv": pd.read_csv(path, dtype=object)} if path.lower().endswith(".csv")
                        else _xlsx(path, sheet_name=None, dtype=object)))
    lista = cfg("ARCHIVO_LISTA")
    if lista and os.path.isfile(ruta(lista)):
        try:
            hojas = _xlsx(ruta(lista), sheet_name=None, dtype=object)
            fuentes.append((lista, {h: df for h, df in hojas.items() if "nombre" in slug(h) and "video" in slug(h)}))
        except Exception as e:                          # noqa: BLE001
            print(f"  [aviso] no pude leer la pestaña 'Nombres y video' de lista_fichas: {e}")
    for path, hojas in fuentes:
        for hoja, df in hojas.items():
            if df.shape[1] < 2:
                continue
            cols = [str(c) for c in df.columns]
            c_comp = next((c for c in cols if "complet" in slug(c)), cols[1])
            c_vid = next((c for c in cols if any(p in slug(c) for p in ("video", "link", "url"))), None)
            c_exc = next((c for c in cols if c not in (c_comp, c_vid)), cols[0])
            n0 = len(out)
            for _, r in df.iterrows():
                k, v = r[c_exc], r[c_comp]
                if es_vacio(k):
                    continue
                if not es_vacio(v):
                    out[slug(k)] = re.sub(r"\s+", " ", str(v)).strip()
                if c_vid and not es_vacio(r[c_vid]):
                    videos[slug(k)] = str(r[c_vid]).strip()
            print(f"  Nombres: {os.path.basename(path)} / {hoja}: {len(out) - n0}")
    return out, videos


# Letras sin acento "quitable" (Unicode no las descompone): se escriben como se suelen transliterar
_TRANSLIT = str.maketrans({"Đ": "Dj", "đ": "dj", "Ł": "L", "ł": "l", "Ħ": "H", "ħ": "h", "ı": "i", "Ŧ": "T", "ŧ": "t"})


def _translit(texto):
    return str(texto).translate(_TRANSLIT)


def nombre_portada(nom_excel, completo):
    """Nombre corto para la portada: primer nombre + apellido como lo escribe Wyscout.
      'A. Bertaccini'  + 'Adriano Bertaccini'                    -> 'Adriano Bertaccini'
      'S. Godoy'       + 'Santiago Leandro Godoy'                -> 'Santiago Godoy'
      'J. Hernández'   + 'José Francisco Hernández de la Torre'  -> 'José Hernández'
      'Juninho' (sin inicial = apodo)                            -> 'Juninho'"""
    m = re.match(r"^(?:[^\W\d_]{1,2}\.\s*)+(.+)$", nom_excel)
    if not m or not completo:
        return nom_excel                       # apodo, nombre sin inicial o sin nombre completo: tal cual
    apellido = m.group(1).strip()
    toks = completo.split()
    ap = apellido.split()
    # el apellido como viene en el nombre completo (con acentos), si se encuentra
    s = lambda x: slug(_translit(x))           # "Đurđević" = "Djurdjevic"
    for i in range(1, len(toks) - len(ap) + 1):
        if [s(t) for t in toks[i:i + len(ap)]] == [s(t) for t in ap]:
            apellido = " ".join(toks[i:i + len(ap)])
            break
    return f"{toks[0]} {apellido}"


# ============================================================================= datos extra
def cargar_extra():
    """Excel(es) de CARPETA_EXTRA: 1a columna = nombre tal cual el Excel de Wyscout,
    las demás = datos que se pegan a ese jugador (se usan en config.py como cualquier columna).
    Devuelve {columna: {slug(nombre): (nombre, valor)}}."""
    out = {}
    for path in leer_carpeta(cfg("CARPETA_EXTRA", "datos/extra"), (".xlsx", ".xlsm", ".xls", ".csv")):
        hojas = {"csv": pd.read_csv(path, dtype=object)} if path.lower().endswith(".csv") \
            else _xlsx(path, sheet_name=None, dtype=object)
        for hoja, df in hojas.items():
            if df.shape[1] < 2:
                continue
            df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in df.columns]
            clave = df.columns[0]
            n = 0
            for _, r in df.iterrows():
                if es_vacio(r[clave]):
                    continue
                n += 1
                for c in df.columns[1:]:
                    if not es_vacio(r[c]):
                        out.setdefault(c, {})[slug(r[clave])] = (str(r[clave]).strip(), r[c])
            print(f"  Datos extra: {os.path.basename(path)} / {hoja}: {n} jugadores, columnas: {', '.join(df.columns[1:])}")
    return out


def pegar_extra(df, extra):
    """Agrega las columnas extra al Excel de la posición (por nombre del jugador)."""
    if not extra:
        return df
    df = df.copy()
    k = df[C.COL_JUGADOR].map(slug)
    for col, vals in extra.items():
        nuevos = k.map({s: v for s, (_, v) in vals.items()})
        df[col] = nuevos.combine_first(df[col]) if col in df.columns else nuevos
    return df


# ============================================================================= formatos
def traducir_pais(p, rep):
    p = str(p).strip()
    extra = cfg("TRADUCCION_PAISES", {}) or {}
    for d in (extra, PAISES):
        if p in d:
            return d[p]
    por_slug = {slug(k): v for d in (PAISES, extra) for k, v in d.items()}
    if slug(p) in por_slug:
        return por_slug[slug(p)]
    rep["paises"].append(p)
    return p


# Wyscout pone 0 / "unknown" cuando no tiene el dato: en la ficha sale este texto.
SIN_DATO = ("unknown", "desconocido", "-", "0", "n/a", "na", "none", "null")


def fmt_dato(v, formato, posicion, rep):
    if formato == "posicion":
        return posicion
    desconocido = cfg("TEXTO_DESCONOCIDO", "Desconocido")
    if formato in ("edad", "cm", "kg", "pie", "pais") and (es_vacio(v) or str(v).strip().lower() in SIN_DATO):
        return desconocido
    if es_vacio(v):
        return None
    n = to_number(v)
    if formato in ("edad", "cm", "kg") and (math.isnan(n) or n <= 0):
        return desconocido
    if formato == "edad":
        return f"{int(n)} años"
    if formato == "cm":
        return f"{int(round(n))} cm"
    if formato == "kg":
        return f"{int(round(n))} kg"
    if formato == "pie":
        p = str(v).strip()
        return {"right": "Derecho", "left": "Izquierdo", "both": "Ambidiestro"}.get(p.lower(), p.capitalize())
    if formato == "pais":
        paises = [p for p in str(v).split(",") if p.strip() and p.strip().lower() not in SIN_DATO]
        if not paises:
            return desconocido
        return cfg("SEPARADOR_PAISES", " – ").join(traducir_pais(p, rep) for p in paises)
    if formato == "fecha":
        if isinstance(v, (pd.Timestamp, datetime, date)):
            return v.strftime("%d/%m/%Y")
        try:
            return pd.to_datetime(str(v), dayfirst=False).strftime("%d/%m/%Y")
        except (ValueError, TypeError):
            return str(v)
    if formato == "dinero":
        if math.isnan(n):
            return None
        return f"€{n / 1e6:.1f} M".replace(".0 M", " M") if n >= 1e6 else f"€{n / 1e3:.0f} K"
    return str(v).strip()


def fmt_num(v, formato):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "–"
    if formato == "entero":
        return f"{int(round(v))}"
    if formato == "pct":
        return f"{int(round(v))}%"
    if formato == "dec1":
        return f"{v:.1f}"
    return f"{v:.2f}"


# ============================================================================= Excel por posición
def posicion_de(stem):
    s = slug(stem)
    partes = set(s.split("_"))
    for claves, pos in cfg("POSICIONES", []):
        for k in claves:
            k = slug(k)
            if k == s or k in partes or ("_" in k and k in s):
                return pos
    return None


def leer_excel(path):
    df = _xlsx(path, sheet_name=C.HOJA_EXCEL, header=C.FILA_ENCABEZADO)
    cols, vistos = [], set()
    for c in df.columns:
        c = re.sub(r"\s+", " ", str(c)).strip()
        c = re.sub(r"\.\d+$", "", c) if re.sub(r"\.\d+$", "", c) in vistos else c   # pandas: "X.1"
        if c in vistos:
            c = cfg("PREFIJO_REPETIDAS", "GK_") + c
        vistos.add(c)
        cols.append(c)
    df.columns = cols
    if C.COL_JUGADOR not in df.columns:
        print(f"  [aviso] {os.path.basename(path)}: no trae la columna '{C.COL_JUGADOR}'; se omite")
        return None
    df = df[df[C.COL_JUGADOR].notna() & (df[C.COL_JUGADOR].astype(str).str.strip() != "")].reset_index(drop=True)
    try:
        from radares import completar_equipo              # Team vacío -> equipo de la temporada
    except ImportError:
        return df
    return completar_equipo(df, C.COL_EQUIPO)


def stats_de(df, i, posicion, faltan):
    """[[etiqueta, arriba, abajo], ...] ya con formato (texto)."""
    def valor(col):
        if col not in df.columns:
            faltan.add(col)
            return None
        v = to_number(df.at[i, col])
        return None if math.isnan(v) else v

    out = []
    for etiqueta, arriba, abajo in cfg("ESTADISTICAS", {}).get(posicion, []):
        a = fmt_num(valor(arriba[0]), arriba[1]) if arriba else "–"
        b = fmt_num(valor(abajo[0]), abajo[1]) if abajo else None
        out.append([etiqueta, a, b])
    return out


# ============================================================================= modo LISTA
LISTA_COLUMNAS = {            # columna de la hoja -> palabras con que se reconoce (sin acentos)
    "ligac1": ("liga comparar 1", "liga comparar con 1", "liga comp 1"),
    "ligac2": ("liga comparar 2", "liga comparar con 2", "liga comp 2"),
    "id": ("id", "jugador wyscout", "player"),
    "liga": ("liga",),
    "posicion": ("posicion",),
    "completo": ("nombre completo", "completo"),
    "comp1": ("comparar con 1", "comparar 1", "comparar_con_1"),
    "comp2": ("comparar con 2", "comparar 2", "comparar_con_2"),
    "fecha": ("fecha",),
    "temporada": ("temporada",),
}


def _fecha_lista(v):
    """'03/11/2026 11:40' (lo que escribe el Apps Script) -> '2026-11-03 11:40' para ordenar. None si no hay."""
    if es_vacio(v):
        return None
    try:
        t = v if isinstance(v, (pd.Timestamp, datetime)) else pd.to_datetime(str(v).strip(), dayfirst=True)
        return t.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return None


def _id_y_equipo(texto):
    """'A. Bertaccini (Anderlecht)' -> ('A. Bertaccini', 'Anderlecht'). Sirve para homónimos."""
    t = re.sub(r"\s+", " ", str(texto)).strip()
    m = re.match(r"^(.*?)\s*\(([^()]+)\)$", t)
    return (m.group(1).strip(), m.group(2).strip()) if m else (t, None)


def cargar_lista(path, rep):
    df = _xlsx(path, sheet_name=0, dtype=object)
    cols = {}
    for c in df.columns:
        s = slug(c).replace("_", " ")
        for k, pals in LISTA_COLUMNAS.items():
            if k not in cols and any(s == p or s.startswith(p) for p in pals):
                cols[k] = c
                break
    for k in ("id", "liga", "posicion"):
        if k not in cols:
            rep["lista"].append(f"la hoja no tiene la columna '{k}' (encabezados: {', '.join(map(str, df.columns))})")
            return []
    filas, vistos = [], set()
    for n, r in df.iterrows():
        val = lambda k: None if k not in cols or es_vacio(r[cols[k]]) else re.sub(r"\s+", " ", str(r[cols[k]])).strip()  # noqa: E731
        if not val("id"):
            continue
        f = {k: val(k) for k in LISTA_COLUMNAS}
        f["fecha"] = _fecha_lista(r[cols["fecha"]]) if "fecha" in cols else None
        f["renglon"] = n + 2
        clave = (slug(f["id"]), slug(f["liga"] or ""), slug(f["posicion"] or ""), temporada_de(f.get("temporada")))
        if clave in vistos:
            rep["lista"].append(f"renglón {f['renglon']}: {f['id']} ({f['posicion']}) está repetido; se usa el primero")
            continue
        vistos.add(clave)
        filas.append(f)
    print(f"  Lista de fichas: {os.path.basename(path)} — {len(filas)} fichas")
    return filas


def cargar_eliminadas(path, rep):
    """Pestaña "Eliminadas" de lista_fichas (la llena el botón "Eliminar ficha" de la página).
    Devuelve {(jugador, posición): {equipos}} (slugs; equipo vacío = cualquiera). Solo afecta a las fichas de los Excel."""
    try:
        hojas = _xlsx(path, sheet_name=None, dtype=object)
    except Exception as e:                                  # noqa: BLE001
        rep["lista"].append(f"no pude leer la pestaña Eliminadas ({e})")
        return {}
    df = next((h for n, h in hojas.items() if "eliminad" in slug(n)), None)
    if df is None:
        return {}
    cols = {slug(c): c for c in df.columns}
    cj, ce, cp, ct = cols.get("jugador"), cols.get("equipo"), cols.get("posicion"), cols.get("temporada")
    if not (cj and cp):
        rep["lista"].append("la pestaña Eliminadas no tiene las columnas Jugador y Posición")
        return {}
    out = {}
    for _, r in df.iterrows():
        if es_vacio(r[cj]) or es_vacio(r[cp]):
            continue
        if ct and temporada_de(None if es_vacio(r[ct]) else r[ct]) != TEMPORADA:
            continue                                        # se eliminó en otra temporada
        pos = posicion_de(str(r[cp])) or str(r[cp])
        eq = "" if not ce or es_vacio(r[ce]) else slug(r[ce])
        out.setdefault((slug(r[cj]), slug(pos)), set()).add(eq)
    if out:
        print(f"  Fichas eliminadas desde la página: {len(out)}")
    return out


def clave_lista(id_, liga, posicion):
    """Misma clave que usan la página y el Apps Script para identificar un renglón de la lista."""
    n = lambda t: re.sub(r"\s+", " ", unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore")  # noqa: E731
                         .decode().lower()).strip()
    return "|".join((n(id_), n(liga), n(posicion)))


def grupos_lista(filas, base, rep):
    """Arma {posición: DataFrame} con la fila de la base de datos de cada ficha de la lista.
    Columnas extra (no son stats): _completo, _liga, _ficha.
    Los problemas de cada renglón quedan en rep["_avisos"][clave] para mostrarlos en la página."""
    import difflib
    avisos = rep.setdefault("_avisos", {})
    ref = liga_referencia(base)
    if not ref:
        rep["lista"].append(f"la base de datos no tiene la hoja de referencia '{cfg('LIGA_REFERENCIA', 'Liga MX')}' "
                            "(ponla igual que la hoja en LIGA_REFERENCIA de config.py)")
    grupos = {}
    for f in filas:
        r = f"renglón {f['renglon']} ({f['id']})"
        clave = clave_lista(f["id"], f["liga"], f["posicion"])

        def aviso(texto, clave=clave, r=r):
            rep["lista"].append(f"{r}: {texto}")
            avisos.setdefault(clave, []).append(texto)

        posicion = posicion_de(f["posicion"] or "")
        if not posicion:
            aviso(f"no reconozco la posición '{f['posicion']}'")
            continue
        if not f["liga"]:
            aviso("falta la liga")
            continue
        liga = base.liga(f["liga"])
        if not liga:
            aviso(f"la liga '{f['liga']}' no es una hoja de la base de datos")
            continue
        jugador, equipo = _id_y_equipo(f["id"])
        fila = base.jugador(liga, jugador, equipo)
        if fila is None:
            nombres = base.hojas[liga][C.COL_JUGADOR].astype(str).tolist()
            por_slug = {slug(x): x for x in nombres}
            cerca = [por_slug[x] for x in difflib.get_close_matches(slug(jugador), list(por_slug), n=3, cutoff=0.6)]
            aviso(f"no está en {liga}" + (f" — ¿quisiste decir {' / '.join(cerca)}?" if cerca else ""))
            continue
        comparar = []                          # cualquier jugador de cualquier liga (vacía = liga de referencia)
        ref_act = getattr(base, "ref_actual", None)    # temporada anterior: se compara con la temporada actual
        for c, lc in ((f["comp1"], f["ligac1"]), (f["comp2"], f["ligac2"])):
            if c:
                nom, eq = _id_y_equipo(c)
                if ref_act:
                    lc = (lc or ref_act) + SUF_ACTUAL
                comparar.append({"id": nom, "equipo": eq, "liga": lc})
        if not f["comp1"]:
            aviso("falta 'Comparar con 1' (sale sin radar vs Pumas)")
        if not f["completo"]:
            aviso("falta el nombre completo")
        d = fila.to_dict()
        d["_completo"] = f["completo"]
        d["_liga"] = liga
        d["_fila"] = {"id": f["id"], "liga": f["liga"], "posicion": f["posicion"]}   # renglón tal cual en la hoja
        d["_agregado"] = f"{f['fecha'] or '0000'}|{f['renglon']:05d}"   # para ordenar: lo más nuevo arriba (sin fecha: al final)
        d["_ficha"] = {"id": d[C.COL_JUGADOR], "equipo": d.get(C.COL_EQUIPO), "liga": liga, "posicion": posicion,
                       "comparar": comparar,
                       "liga_ref": (ref_act + SUF_ACTUAL) if ref_act else (ref or cfg("LIGA_REFERENCIA", "Liga MX")),
                       "equipo_pumas": cfg("EQUIPO_PUMAS", "Pumas"), "clave_lista": clave}
        grupos.setdefault(posicion, []).append(d)
    return {p: pd.DataFrame(v).reset_index(drop=True) for p, v in grupos.items()}


def liga_referencia(base):
    """Hoja de la liga de referencia (LIGA_REFERENCIA). Si no está exacta y solo una hoja empieza así
    ("Liga MX" -> "Liga MX 26-27"), se usa esa."""
    nombre = cfg("LIGA_REFERENCIA", "Liga MX")
    exacta = base.liga(nombre)
    if exacta:
        return exacta
    cand = [h for h in base.hojas if slug(h).startswith(slug(nombre))]
    return cand[0] if len(cand) == 1 else None


def _txt(v):
    """Texto limpio para el formulario: celdas vacías (NaN) -> ''."""
    return "" if es_vacio(v) else re.sub(r"\s+", " ", str(v)).strip()


def _opciones(base):
    """(ligas, liga de referencia, jugadores de Pumas, {liga: [[jugador, equipo]]}) de una base."""
    ref = liga_referencia(base)
    pumas, jugadores = [], {}
    for liga, df in base.hojas.items():
        col_eq = C.COL_EQUIPO if C.COL_EQUIPO in df.columns else df.columns[1]
        mins = pd.to_numeric(df.get(C.COL_MINUTOS), errors="coerce").fillna(0)
        d = pd.DataFrame({"p": df[C.COL_JUGADOR].map(_txt), "e": df[col_eq].map(_txt), "m": mins}).sort_values("m", ascending=False)
        d = d[d["p"] != ""]
        jugadores[liga] = [[p, e] for p, e in zip(d["p"], d["e"])]
        if liga == ref:
            es = d["e"].map(slug).str.contains(slug(cfg("EQUIPO_PUMAS", "Pumas")), regex=False)
            pos = df[C.COL_POSICION_WYSCOUT].map(_txt) if C.COL_POSICION_WYSCOUT in df.columns else pd.Series("", index=df.index)
            pumas = [[p, pos.get(i, "")] for i, p in zip(d[es].index, d[es]["p"])]
    return list(base.hojas), ref, pumas, jugadores


def exportar_opciones(base, base_comp=None):
    """docs/data/opciones.js: lo que necesita el formulario "Nueva ficha" de la página.
    base_comp (temporadas anteriores): las listas de "Comparar con" salen de la temporada actual."""
    ligas, ref, pumas, jugadores = _opciones(base)
    data = {"ligas": ligas, "ligaRef": ref, "posiciones": [p for _, p in cfg("POSICIONES", [])],
            "pumas": pumas, "jugadores": jugadores}
    if base_comp is not None:
        l2, r2, p2, j2 = _opciones(base_comp)
        data["comp"] = {"ligas": l2, "ligaRef": r2, "pumas": p2, "jugadores": j2, "temporada": TEMPORADA_ACTUAL}
        pumas = p2
    with open(OUT_OPCIONES, "w", encoding="utf-8") as f:
        f.write("window.OPCIONES = ")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)   # JSON válido (sin NaN)
        f.write(";\n")
    print(f"  Opciones del formulario: {len(data['ligas'])} ligas, {len(pumas)} jugadores de Pumas "
          f"({os.path.getsize(OUT_OPCIONES) / 1024:.0f} KB)")


def grupos_excel(rep):
    """Excel por posición de CARPETA_EXCEL -> [(posición, DataFrame, archivo)]."""
    out = []
    for path in leer_carpeta(C.CARPETA_EXCEL):
        posicion = posicion_de(os.path.splitext(os.path.basename(path))[0])
        if posicion is None:
            rep["sin_posicion"].append(os.path.basename(path))
            print(f"  [aviso] {os.path.basename(path)}: no sé qué posición es (revisa POSICIONES en config.py); se omite")
            continue
        df = leer_excel(path)
        if df is not None:
            out.append((posicion, df, os.path.basename(path)))
    return out


# ============================================================================= fichas de Pumas (automáticas)
def es_pumas(equipo):
    return bool(equipo) and slug(cfg("EQUIPO_PUMAS", "Pumas")) in slug(equipo)


def grupos_pumas(base, rep):
    """Una ficha por cada jugador de Pumas de la base de datos (hojas de PUMAS_LIGAS; default la liga de referencia).
    La posición sale de la 1a posición de Wyscout (CF -> Delantero, LCB -> Defensa Central…) o de PUMAS_POSICION.
    Radares: individual + vs promedio de la liga (sin comparativo)."""
    import radares as R
    ref = liga_referencia(base)
    ligas = cfg("PUMAS_LIGAS") or [ref]
    minimo = cfg("PUMAS_MIN_MINUTOS", 1)
    forzar = {slug(k): v for k, v in (cfg("PUMAS_POSICION", {}) or {}).items()}
    grupos = {}
    for l in ligas:
        liga = base.liga(l) if l else None
        if not liga:
            rep["pumas"].append(f"la liga '{l}' (PUMAS_LIGAS) no es una hoja de la base de datos")
            continue
        df = base.hojas[liga]
        col_eq = C.COL_EQUIPO if C.COL_EQUIPO in df.columns else df.columns[1]
        for _, fila in df.iterrows():
            if not es_pumas(_txt(fila[col_eq])):
                continue
            mins = to_number(fila.get(C.COL_MINUTOS))
            if math.isnan(mins) or mins < minimo:
                continue
            nom = _txt(fila[C.COL_JUGADOR])
            w = _txt(fila.get(C.COL_POSICION_WYSCOUT)).split(",")[0].strip()
            posicion = posicion_de(forzar.get(slug(nom)) or R.MAPEO_POSICIONES.get(w, "") or "")
            if not posicion:
                rep["pumas"].append(f"{nom}: no sé su posición (Wyscout '{w}'); ponla en PUMAS_POSICION de config.py")
                continue
            d = fila.to_dict()
            d["_liga"] = liga
            d["_ficha"] = {"id": nom, "equipo": d.get(C.COL_EQUIPO), "liga": liga, "posicion": posicion, "comparar": [],
                           "liga_ref": ref or liga, "equipo_pumas": cfg("EQUIPO_PUMAS", "Pumas"), "clave_lista": ""}
            grupos.setdefault(posicion, []).append(d)
    n = sum(len(v) for v in grupos.values())
    print(f"  Fichas de Pumas: {n} jugadores ({', '.join(str(l) for l in ligas)})")
    return [(p, pd.DataFrame(v).reset_index(drop=True), "pumas") for p, v in grupos.items()]


def cargar_modulo_radares(rep):
    if not cfg("RADARES_AUTOMATICOS", True):
        return None
    import radares
    error = radares.disponible()
    if error:
        rep["lista"].append(f"no se pudieron generar radares automáticos ({error}); se usan los de la carpeta radar. "
                            "Instala con: pip install mplsoccer highlight_text")
        return None
    radares.configurar(cfg)
    radares.TEMPORADA_ETIQUETA = TEMPORADA if MODO_TEMPORADA else None   # "LPF - Argentina 25-26" en los títulos
    return radares


# ============================================================================= main
# ============================================================================= ¿cambió algo desde la última vez?
MARCA_ENTRADAS = os.path.join(DOCS, "data", ".huella_entradas")


def huella_entradas():
    """Huella de TODO lo que usa esta sección: código, configuración, base(s) de datos, lista de fichas
    (en temporadas anteriores, solo sus renglones) y las carpetas de Drive (fotos, mapas, radares, nombres…).
    Si es igual a la de la última vez, la sección ya está al día y no se rehace."""
    import hashlib
    from collections import defaultdict
    h = hashlib.sha1()

    def archivo(p):
        p = ruta(p) if p else None
        if not (p and os.path.isfile(p)):
            h.update(b"-")
            return
        if p.lower().endswith((".xlsx", ".xlsm", ".xls")):
            # Google Sheets exportado: los bytes cambian en cada descarga aunque el contenido sea igual
            for n, df in _xlsx(p, sheet_name=None, dtype=object).items():
                h.update(n.encode())
                h.update(df.to_csv(index=False).encode())
        else:
            h.update(open(p, "rb").read())

    def carpeta(d):
        d = ruta(d) if d else None
        if not (d and os.path.isdir(d)):
            return
        for raiz, _, archivos in sorted(os.walk(d)):
            for a in sorted(archivos):
                h.update(os.path.relpath(os.path.join(raiz, a), d).encode())
                archivo(os.path.join(raiz, a))

    for f in ("build.py", "radares.py", "config.py", "paises.py", "docs/index.html", "docs/informe.js"):
        h.update(f.encode())
        archivo(os.path.join(BASE, f))
    for d in ("herramientas", "docs/assets"):
        carpeta(os.path.join(BASE, d))
    def canon(v):                          # repr estable: los set/dict cambian de orden entre corridas
        if isinstance(v, (set, frozenset)):
            return sorted((canon(x) for x in v), key=repr)
        if isinstance(v, dict):
            return sorted(((repr(k), canon(x)) for k, x in v.items()), key=repr)
        if isinstance(v, (list, tuple)):
            return [canon(x) for x in v]
        return repr(v)
    h.update(repr(sorted((k, canon(getattr(C, k))) for k in dir(C) if k.isupper())).encode())
    h.update(repr([sys.argv[1:], TEMPORADA, MODO_FEMENIL, MODO_PUMAS, MODO_WEB]).encode())
    for b in (cfg("ARCHIVO_BASE"), BASE_ACTUAL if MODO_TEMPORADA else None):
        if b and os.path.isfile(ruta(b)):
            h.update(hashlib.sha1(open(ruta(b), "rb").read()).digest())   # la base es un .xlsx real: basta con sus bytes
    lista = cfg("ARCHIVO_LISTA")
    if lista and os.path.isfile(ruta(lista)) and not MODO_PUMAS:
        if MODO_TEMPORADA:                     # solo los renglones de esta temporada (y sus eliminadas)
            r = defaultdict(list)
            h.update(repr([f for f in cargar_lista(ruta(lista), r)
                           if temporada_de(f.get("temporada")) == TEMPORADA]).encode())
            h.update(repr(sorted((k, sorted(v)) for k, v in cargar_eliminadas(ruta(lista), r).items())).encode())
        else:
            archivo(lista)
    for var in ("CARPETA_EXCEL", "CARPETA_FOTOS", "CARPETA_MAPAS", "CARPETA_RADARES", "CARPETA_NOMBRES", "CARPETA_EXTRA"):
        carpeta(cfg(var))
    if MODO_PUMAS:
        carpeta(cfg("PUMAS_FOTOS", "pumas_fotos"))
        carpeta(cfg("PUMAS_MAPAS", "pumas_mapas"))
    return h.hexdigest()


def sin_cambios():
    """True si esta sección ya está al día (y deja lista la huella para guardarla al terminar)."""
    global _HUELLA
    if "--forzar" in sys.argv:
        _HUELLA = None
        return False
    try:
        _HUELLA = huella_entradas()
    except Exception as e:                                  # noqa: BLE001  (si algo falla, se rehace todo)
        print(f"  [aviso] no pude revisar si hubo cambios ({e}); se rehace todo")
        _HUELLA = None
        return False
    try:
        previa = open(MARCA_ENTRADAS, encoding="utf-8").read().strip()
    except OSError:
        previa = ""
    if previa == _HUELLA and os.path.isfile(OUT_DATA):
        print(f"Sin cambios desde la última vez en {os.path.relpath(DOCS, BASE)}/ (datos, lista, fotos, mapas, radares, "
              "código): se deja igual. Para rehacerla de todos modos: --forzar")
        return True
    return False


def guardar_marca():
    if _HUELLA:
        os.makedirs(os.path.dirname(MARCA_ENTRADAS), exist_ok=True)
        with open(MARCA_ENTRADAS, "w", encoding="utf-8") as f:
            f.write(_HUELLA + "\n")


_HUELLA = None


def main():
    for d in list(OUT_IMG.values()) + [os.path.dirname(OUT_DATA)]:
        os.makedirs(d, exist_ok=True)
    if sin_cambios():
        return
    rep = {k: [] for k in ("lista", "pumas", "sin_posicion", "sin_nombre", "sin_foto", "sin_mapa", "sin_radar", "radar_extra",
                           "radar_ignorado", "paises", "columnas", "repetidos", "extra_sin_jugador", "eliminadas")}

    # ---- de dónde salen las fichas
    arch_lista, arch_base = cfg("ARCHIVO_LISTA"), cfg("ARCHIVO_BASE")
    base = mod_radares = None
    grupos = []                                # [(posición, DataFrame, etiqueta del origen)]
    if MODO_PUMAS:
        main_pumas(rep, arch_base)
        guardar_marca()
        return
    if arch_lista and os.path.isfile(ruta(arch_lista)):
        if not (arch_base and os.path.isfile(ruta(arch_base))):
            print(f"[ERROR] Hay lista de fichas pero no encuentro la base de datos ARCHIVO_BASE = {arch_base}")
            sys.exit(1)
        modo = "lista"
    else:
        modo = "excel"
        # Protección: si la página ya está hecha con la lista, no se pisa con los Excel viejos por accidente
        try:
            previo = open(OUT_DATA, encoding="utf-8").read(300)
        except OSError:
            previo = ""
        if '"modo":"lista"' in previo and "--excel" not in sys.argv:
            print("[ALTO] La página se arma con la lista de fichas (hoja lista_fichas) y aquí no la encuentro.\n"
                  "  - Pon gdrive_key.json en esta carpeta para que actualizar.bat baje la lista de Drive, o\n"
                  "  - publica desde la página (botón Publicar fichas).\n"
                  "  Si de verdad quieres volver a los Excel por posición: python build.py --excel")
            sys.exit(1)
    if modo == "lista" or (arch_base and os.path.isfile(ruta(arch_base))):
        import radares as R
        mod_radares = cargar_modulo_radares(rep) if modo == "lista" else None
        print(f"Base de datos: {os.path.basename(arch_base)}")
        base = R.Base(ruta(arch_base))
        if MODO_TEMPORADA:
            base_act = cargar_base_actual(R)
            exportar_opciones(base, base_act)
            mezclar_base_actual(base, base_act, R)
        else:
            exportar_opciones(base)
    if modo == "lista":
        filas = [f for f in cargar_lista(ruta(arch_lista), rep) if temporada_de(f.get("temporada")) == TEMPORADA]
        print(f"  Temporada {TEMPORADA}: {len(filas)} fichas")
        rep["_eliminadas"] = cargar_eliminadas(ruta(arch_lista), rep)
        for posicion, df in grupos_lista(filas, base, rep).items():
            grupos.append((posicion, df, "lista_fichas"))
        # Las fichas de los Excel por posición se conservan (si un jugador está en los dos, gana la lista)
        if cfg("COMBINAR_EXCEL", True):
            grupos += grupos_excel(rep)
        # Protección: una lista vacía (o toda con errores) no borra las fichas que ya están publicadas
        try:
            previo = open(OUT_DATA, encoding="utf-8").read()
        except OSError:
            previo = ""
        if not grupos and '"jugadores":[{' in previo and "--vacia" not in sys.argv:
            print("[ALTO] La lista de fichas está vacía (o ningún renglón es válido) y la página ya tiene fichas.\n"
                  "  No se publica para no borrarlas. Agrega jugadores a lista_fichas y vuelve a publicar.\n"
                  "  Detalle de errores en reporte_build.txt. Para publicar vacía a propósito: python build.py --vacia")
            with open(REPORTE, "w", encoding="utf-8") as f:
                f.write("Lista vacía o sin renglones válidos; no se publicó.\n" + "".join(f"  - {x}\n" for x in rep["lista"]))
            sys.exit(1)
    else:
        grupos = grupos_excel(rep)
        if not grupos:
            print(f"[ERROR] No hay archivos Excel en {ruta(C.CARPETA_EXCEL)}")
            sys.exit(1)
    armar(rep, modo, grupos, base, mod_radares)
    if MODO_FEMENIL:
        copiar_pagina_femenil()
    if MODO_TEMPORADA:
        copiar_pagina_temporada()
    guardar_marca()


SUF_ACTUAL = f" {TEMPORADA_ACTUAL}"      # hojas de la temporada actual dentro de la base de una temporada anterior


def cargar_base_actual(R):
    if not (BASE_ACTUAL and os.path.isfile(ruta(BASE_ACTUAL))):
        print(f"[ERROR] Temporada {TEMPORADA}: no encuentro la base de la temporada actual ({BASE_ACTUAL}), "
              "que se usa para 'Comparar con' y el promedio de liga.")
        sys.exit(1)
    print(f"Base actual (Comparar con y promedio de liga): {os.path.basename(BASE_ACTUAL)}")
    return R.Base(ruta(BASE_ACTUAL))


def mezclar_base_actual(base, act, R):
    """Agrega a la base de la temporada anterior las hojas de la actual como "<liga> 26-27". Así el jugador se mide
    con su temporada (radar individual y tabla) y contra la temporada actual (promedio de liga y Comparar con)."""
    for k, df in act.hojas.items():
        base.hojas[k + SUF_ACTUAL] = df
    base._por_slug = {R._slug(k): k for k in base.hojas}
    base.ref_actual = liga_referencia(act)


def temporada_de(v):
    """'25-26', '2025-26', ' 25/26 ' -> '25-26'. Vacía -> la actual."""
    s = re.sub(r"\s+", "", str(v or "")).replace("/", "-").replace("–", "-")
    m = re.fullmatch(r"(?:20)?(\d{2})-(?:20)?(\d{2})", s)
    return f"{m.group(1)}-{m.group(2)}" if m else (s or TEMPORADA_ACTUAL)


def temporadas_pagina():
    """Temporadas del selector de Varonil: la actual + las anteriores que tienen base o página ya hecha."""
    if MODO_FEMENIL or MODO_PUMAS:
        return []
    bases = getattr(C, "TEMPORADAS_BASE", None) or {}
    ant = [t for t in TEMPORADAS_ANTERIORES
           if t in bases or t == TEMPORADA or os.path.isfile(os.path.join(BASE, "docs", t, "index.html"))]
    return [TEMPORADA_ACTUAL] + ant if ant else []


def copiar_pagina_temporada():
    """docs/<temporada>/: la MISMA página de docs/index.html con sus datos (data/, img/); el código es el de docs/."""
    import shutil
    t = open(os.path.join(BASE, "docs", "index.html"), encoding="utf-8").read()
    t = re.sub(r"""(src|href)="(vendor|assets)/""", r'\1="../\2/', t)
    menu = ('<nav class="secciones" aria-label="Sección"><a href="../" class="activa">Varonil</a>'
            '<a href="../femenil/">Femenil</a><a href="../pumas/">Pumas</a></nav>')
    t = RE_MENU.sub(lambda m: menu, t, count=1)
    t = t.replace("['data/fichas.js', 'informe.js', 'app.js', 'config_web.js', 'nueva.js']",
                  "['data/fichas.js', '../informe.js', '../app.js', '../config_web.js', '../nueva.js']")
    if "'../app.js'" not in t:
        print("[AVISO] docs/index.html cambió de forma: revisa docs/" + TEMPORADA + "/index.html")
    with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8", newline="\n") as g:
        g.write(t)
    shutil.copytree(os.path.join(BASE, "docs", "assets"), os.path.join(DOCS, "assets"), dirs_exist_ok=True)


def todas_las_temporadas():
    """python build.py --temporadas: cada temporada anterior por separado (si una falla, las demás siguen)."""
    import subprocess
    for t in TEMPORADAS_ANTERIORES:
        print(f"\n==================== Temporada {t}")
        r = subprocess.call([sys.executable, os.path.abspath(__file__), "--temporada", t])
        if r:
            print(f"[AVISO] La temporada {t} no se generó (código {r}); se publica lo demás.")


def main_pumas(rep, arch_base):
    """Solo las fichas de Pumas, en pumas_local/ (la página no se toca) o, con --web, en docs/pumas/."""
    if not (arch_base and os.path.isfile(ruta(arch_base))):
        print(f"[ERROR] No encuentro la base de datos (ARCHIVO_BASE = {arch_base}).\n"
              "  Pon gdrive_key.json en esta carpeta, o ARCHIVO_BASE en config_local.py.")
        sys.exit(1)
    import radares as R
    print(f"Base de datos: {os.path.basename(arch_base)}")
    base = R.Base(ruta(arch_base))
    mod_radares = cargar_modulo_radares(rep)
    grupos = grupos_pumas(base, rep)
    if not grupos:
        print("[ERROR] No encontré jugadores de Pumas en la base de datos (revisa PUMAS_LIGAS / EQUIPO_PUMAS).")
        sys.exit(1)
    armar(rep, "pumas", grupos, base, mod_radares)
    copiar_pagina_pumas()


# Menú para cambiar de sección: Varonil (docs/), Femenil (docs/femenil/), Pumas (docs/pumas/)
SECCIONES = (("Varonil", ""), ("Femenil", "femenil/"), ("Pumas", "pumas/"))


def menu_sitio(actual):
    """Botones del encabezado (Varonil / Femenil / Pumas), vistos desde la sección `actual`."""
    pref = "" if actual == "Varonil" else "../"
    ligas = []
    for nombre, carpeta in SECCIONES:
        if nombre == actual:
            ligas.append(f'<a href="./" class="activa" aria-current="page">{nombre}</a>')
        else:
            ligas.append(f'<a href="{(pref + carpeta) or "./"}">{nombre}</a>')
    return '<nav class="secciones" aria-label="Sección">' + "".join(ligas) + '</nav>'


# el menú viejo (select) o el nuevo (nav): para reemplazarlo en páginas ya generadas
RE_MENU = re.compile(r'<select class="sitio".*?</script>|<nav class="secciones".*?</nav>', re.S)


MENU_SITIO = menu_sitio("Pumas")
CSS_SITIO = ("  header nav.secciones{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap;}\n"
             "  header nav.secciones a{background:#fff;color:var(--navy);border:2px solid #fff;border-radius:6px;padding:8px 18px;"
             "font-size:13px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;text-decoration:none;}\n"
             "  header nav.secciones a{opacity:.55;transition:opacity .15s;}\n"
             "  header nav.secciones a:hover,header nav.secciones a.activa{opacity:1;}\n"
             "  header nav.secciones + .meta{margin-left:14px;}\n")
RE_CSS_SITIO = re.compile(r"^  header nav\.secciones[^\n]*\n", re.M)


def copiar_pagina_pumas_web():
    """docs/pumas/: la página de Pumas TAL CUAL (herramientas/pumas) para internet. Cambia solo las rutas a las
    librerías (usa las de docs/vendor, sin copiarlas) y agrega el menú Varonil / Femenil / Pumas.
    En GitHub Actions no está herramientas/ (no se sube): se conserva la que ya está en docs/pumas/."""
    import shutil
    src = os.path.join(BASE, "herramientas", "pumas")
    if not os.path.isdir(src):
        if not os.path.isfile(os.path.join(DOCS, "index.html")):
            print("[AVISO] Falta la página de Pumas (docs/pumas/index.html). Corre actualizar.bat en tu compu una vez.")
        else:
            print("  Página de Pumas: se conserva docs/pumas/index.html y pumas.js (solo se actualiza su menú)")
            ip = os.path.join(DOCS, "index.html")
            t = open(ip, encoding="utf-8").read()
            t2 = RE_MENU.sub(lambda m: MENU_SITIO, t, count=1)
            t2 = RE_CSS_SITIO.sub("", t2)                               # estilo del menú: siempre el actual
            t2 = t2.replace("</style>", CSS_SITIO + "</style>", 1)
            if t2 != t:
                with open(ip, "w", encoding="utf-8", newline="\n") as g:
                    g.write(t2)
    else:
        for f in os.listdir(src):
            t = open(os.path.join(src, f), encoding="utf-8").read()
            t = re.sub(r"""(['"])vendor/""", r"\1../vendor/", t)            # librerías de la página principal
            if f == "index.html":
                t = t.replace("solo en esta compu", "Pumas UNAM")
                t = t.replace("</style>", CSS_SITIO + "</style>", 1)
                t = t.replace('<div class="meta" id="meta"></div>', MENU_SITIO + '\n  <div class="meta" id="meta"></div>', 1)
            with open(os.path.join(DOCS, f), "w", encoding="utf-8", newline="\n") as g:
                g.write(t)
    shutil.copy2(os.path.join(BASE, "docs", "informe.js"), os.path.join(DOCS, "informe.js"))
    shutil.copytree(os.path.join(BASE, "docs", "assets"), os.path.join(DOCS, "assets"), dirs_exist_ok=True)


def copiar_pagina_femenil():
    """docs/femenil/: la MISMA página de docs/index.html, con sus datos (data/, img/) y el resto compartido
    (../app.js, ../nueva.js, ../vendor…). Solo cambia el menú y window.RAMA = "femenil"."""
    import shutil
    t = open(os.path.join(BASE, "docs", "index.html"), encoding="utf-8").read()
    t = re.sub(r"""(src|href)="(vendor|assets)/""", r'\1="../\2/', t)
    t = RE_MENU.sub(lambda m: menu_sitio("Femenil"), t, count=1)
    t = t.replace("['data/fichas.js', 'informe.js', 'app.js', 'config_web.js', 'nueva.js']",
                  "['data/fichas.js', '../informe.js', '../app.js', '../config_web.js', '../nueva.js']")
    t = t.replace("<script src=\"../vendor/pdf-lib.min.js\"></script>",
                  "<script>window.RAMA = 'femenil';</script>\n<script src=\"../vendor/pdf-lib.min.js\"></script>", 1)
    if "window.RAMA = 'femenil'" not in t or "'../app.js'" not in t:
        print("[AVISO] docs/index.html cambió de forma: revisa docs/femenil/index.html")
    with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8", newline="\n") as g:
        g.write(t)
    # informe.js pide assets/fondo_carta.jpg junto a la página
    shutil.copytree(os.path.join(BASE, "docs", "assets"), os.path.join(DOCS, "assets"), dirs_exist_ok=True)


def copiar_pagina_pumas():
    """La página local de Pumas: herramientas/pumas/* + lo que comparte con la página (diseño, fondo, librerías)."""
    import shutil
    if MODO_WEB:
        return copiar_pagina_pumas_web()
    src = os.path.join(BASE, "herramientas", "pumas")
    for f in os.listdir(src):
        shutil.copy2(os.path.join(src, f), os.path.join(DOCS, f))
    shutil.copy2(os.path.join(BASE, "docs", "informe.js"), os.path.join(DOCS, "informe.js"))
    for d in ("assets", "vendor"):
        shutil.copytree(os.path.join(BASE, "docs", d), os.path.join(DOCS, d), dirs_exist_ok=True)
    faltan = [f for f in ("vendor/pdfjs/pdf.min.mjs", "vendor/pdfjs/pdf.worker.min.mjs", "vendor/jszip.min.js")
              if not os.path.isfile(os.path.join(BASE, "docs", f))]
    if faltan:
        print("\n[AVISO] Faltan archivos para descargar en PNG: " + ", ".join("docs/" + f for f in faltan) +
              "\n  Copia la carpeta docs/vendor del zip que te mandaron y vuelve a correr fichas_pumas.bat.")


MSG_SIN_MINUTOS = "El jugador no cuenta con los minutos suficientes para un análisis estadístico"


# País de las hojas que no lo traen en el nombre ("Liga MX" en vez de "Serie A - Brasil"). Se puede ampliar
# con PAIS_LIGA en config.py: {"Nombre de la hoja": "País"}.
PAIS_LIGA = {slug(k): v for k, v in {
    "Liga MX": "México", "Liga MX U21": "México", "Liga de Expansión": "México", "Liga MX Femenil": "México",
    "MLS": "Estados Unidos",
    **(getattr(C, "PAIS_LIGA", None) or {}),
}.items()}


def pasa_minutos(R, base, ficha):
    """¿El jugador pasa el mismo filtro de minutos que la muestra de los radares (radares.filtro_minutos)?
    Si no se encuentra en la base, se deja pasar (radares.py da su propio aviso)."""
    try:
        liga = base.liga(ficha["liga"])
        fila = base.jugador(liga, ficha["id"], ficha.get("equipo")) if liga else None
        if fila is None:
            return True
        return not R.filtro_minutos(fila.to_frame().T).empty
    except Exception:
        return True


def armar(rep, modo, grupos, base, mod_radares):
    etiqueta_pumas = cfg("PUMAS_ETIQUETA", "Pumas UNAM")
    cache_path = os.path.join(OUT_IMG["radares"], ".cache_radares.json")
    try:
        cache = json.load(open(cache_path, encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}

    idx_fotos = indexar_imagenes(C.CARPETA_FOTOS)
    idx_mapas = indexar_imagenes(C.CARPETA_MAPAS)
    idx_radares = indexar_radares(C.CARPETA_RADARES)
    nombres, videos = cargar_nombres()
    extra = cargar_extra()
    print(f"Fotos: {len(idx_fotos)}   Mapas: {len(idx_mapas)}   Carpetas de radares: {len(idx_radares)}   "
          f"Nombres completos: {len(nombres)}")

    usados = set()
    pendientes = []                                  # radares por dibujar (se hacen todos juntos, en paralelo)
    orden_pos = [p for _, p in cfg("POSICIONES", [])]
    posiciones = {}

    for posicion, df, origen in grupos:
        df = pegar_extra(df, extra)
        if posicion not in cfg("ESTADISTICAS", {}):
            print(f"  [aviso] '{posicion}' no tiene catálogo en ESTADISTICAS; su cuadro sale vacío")
        col_eq = C.COL_EQUIPO if C.COL_EQUIPO in df.columns else df.columns[1]
        col_eq_t = cfg("COL_EQUIPO_TEMPORADA", "Team within selected timeframe")   # equipo donde jugó esa temporada
        faltan = set()
        print(f"\n== {posicion}  ({origen}) — {len(df)} jugadores")

        for i in df.index:
            nom_x = re.sub(r"\s+", " ", str(df.at[i, C.COL_JUGADOR])).strip()
            equipo = None if es_vacio(df.at[i, col_eq]) else str(df.at[i, col_eq]).strip()
            completo = (None if "_completo" not in df.columns or es_vacio(df.at[i, "_completo"])
                        else str(df.at[i, "_completo"]).strip()) or nombres.get(slug(nom_x))
            if not completo:
                rep["sin_nombre"].append(f"[{posicion}] {nom_x}")
            pid = slug(nom_x)
            jid = slug(f"{nom_x} {equipo or ''}")
            if origen not in ("lista_fichas", "pumas"):          # fichas de Excel quitadas con "Eliminar ficha"
                eqs = rep.get("_eliminadas", {}).get((pid, slug(posicion)))
                if eqs is not None and ("" in eqs or slug(equipo or "") in eqs):
                    rep["eliminadas"].append(f"[{posicion}] {nom_x} ({equipo})")
                    continue
            # Los de Pumas van en su propio apartado (no salen en Delantero, Defensa…)
            if MODO_PUMAS:
                pos = posiciones.setdefault("__pumas__", {"id": "pumas", "label": etiqueta_pumas, "pumas": True,
                                                          "portada": cfg("PUMAS_PORTADA", "Primer Equipo Varonil"),
                                                          "portadaSub": cfg("PUMAS_PORTADA_SUBTITULO", None),
                                                          "archivos": [], "jugadores": []})
            else:
                pos = posiciones.setdefault(posicion, {"id": slug(posicion), "label": posicion, "archivos": [], "jugadores": []})
            if origen not in pos["archivos"]:
                pos["archivos"].append(origen)
            if any(j["id"] == jid for j in pos["jugadores"]):
                if origen != "pumas":                       # el automático de Pumas cede ante la lista / Excel sin avisar
                    rep["repetidos"].append(f"[{posicion}] {nom_x} ({equipo})")
                continue
            claves = (nom_x, completo)

            foto = mapa = None
            src = buscar(idx_fotos, *claves)
            if src:
                foto = f"img/fotos/{pid}.jpg"
                if foto not in usados:
                    procesar_foto(src, os.path.join(DOCS, foto))
                usados.add(foto)
            else:
                rep["sin_foto"].append(nom_x)
            src = buscar(idx_mapas, *claves)
            if src:
                mapa = f"img/mapas/{pid}.jpg"
                if mapa not in usados:
                    procesar_mapa(src, os.path.join(DOCS, mapa))
                usados.add(mapa)
            else:
                rep["sin_mapa"].append(nom_x)

            radares = []
            radares_msg = None
            ficha = df.at[i, "_ficha"] if "_ficha" in df.columns else None
            if ficha and cfg("RADARES_MANUALES_PRIMERO", True) and buscar_radares(idx_radares, posicion, *claves):
                ficha = None                                # ya tiene radares hechos a mano en Drive: se usan esos
            if ficha and mod_radares and not pasa_minutos(mod_radares, base, ficha):
                ficha = None                                # no pasa el filtro de minutos de los radares: sin radares
                radares_msg = MSG_SIN_MINUTOS
            if ficha and mod_radares:                       # modo lista: radares automáticos
                ficha = dict(ficha, clave_extra=[cfg("RADAR_LADO_MAX"), cfg("MAX_RADARES", 4)])
                try:
                    n0 = len(pendientes)
                    hechos, avisos = mod_radares.generar(base, ficha, OUT_IMG["radares"], f"{jid}_{slug(posicion)}", cache,
                                                         pendientes=pendientes)
                except Exception as e:                      # un radar malo no tumba todo
                    hechos, avisos = [], [f"error al generar: {e}"]
                for a in avisos:
                    rep["sin_radar"].append(f"[{posicion}] {nom_x}: {a}")
                    rep.setdefault("_avisos", {}).setdefault(ficha.get("clave_lista", ""), []).append(a)
                for _, r in hechos[:cfg("MAX_RADARES", 4)]:
                    dst = f"img/radares/{os.path.basename(r)}"
                    usados.add(dst)
                    radares.append(dst)
                if len(pendientes) > n0:                   # se dibuja después, en paralelo (ver abajo)
                    pendientes[-1].update(lista_ficha=radares, etiqueta=f"[{posicion}] {nom_x}")
            rr = {} if radares or radares_msg else buscar_radares(idx_radares, posicion, *claves)
            for f in rr.get("ignorados", []):
                rep["radar_ignorado"].append(f"{nom_x}: {f}")
            # orden en la ficha: jugador, promedio (siempre 2o), vs...
            fuentes = ([("jugador", rr["jugador"])] if rr.get("jugador") else []) \
                + ([("promedio", rr["promedio"])] if rr.get("promedio") else []) \
                + [(f"vs{k + 1}", s) for k, s in enumerate(rr.get("vs", []))]
            if radares or radares_msg:
                pass
            elif not rr:
                rep["sin_radar"].append(f"[{posicion}] {nom_x}: no hay carpeta de radares")
            else:
                for tipo, nombre in (("jugador", "jugador.png"), ("promedio", "promedio.png")):
                    if not rr.get(tipo):
                        rep["sin_radar"].append(f"[{posicion}] {nom_x}: falta {nombre}")
            maxr = cfg("MAX_RADARES", 4)
            if len(fuentes) > maxr:
                rep["radar_extra"].append(f"{nom_x}: {len(fuentes)} radares, se usan {maxr}; se ignoraron "
                                          + ", ".join(os.path.basename(s) for _, s in fuentes[maxr:]))
                fuentes = fuentes[:maxr]
            for tipo, src in fuentes:
                dst = f"img/radares/{jid}_{slug(posicion)}_drive_{tipo}.png"   # distinto a los automáticos
                if dst not in usados:
                    procesar_radar(src, os.path.join(DOCS, dst))
                usados.add(dst)
                radares.append(dst)

            datos = []
            for etiqueta, col, formato in cfg("DATOS_GENERALES", []):
                v = df.at[i, col] if col and col in df.columns else None
                if col and col not in df.columns:
                    faltan.add(col)
                datos.append([etiqueta, fmt_dato(v, formato, posicion, rep)])

            minutos = to_number(df.at[i, C.COL_MINUTOS]) if C.COL_MINUTOS in df.columns else np.nan
            # Lo que se MUESTRA: el equipo de la temporada (si viene vacío, Team) · liga temporada.
            # "equipo" (Team) se queda igual: con ese se identifica al jugador (fotos, eliminar, Excel…).
            eq_t = (None if col_eq_t not in df.columns or es_vacio(df.at[i, col_eq_t])
                    else str(df.at[i, col_eq_t]).strip()) or equipo
            liga_j = df.at[i, "_liga"] if "_liga" in df.columns and not es_vacio(df.at[i, "_liga"]) else None
            # 2o renglón "Liga · País · Temporada": hoja "Serie A - Brasil" -> "Serie A · Brasil · 25-26"
            # (liga antes del " - ", país después; si la hoja no trae país se usa PAIS_LIGA: "Liga MX · México · 26-27")
            liga_n, _, pais_l = (str(liga_j) if liga_j else "").partition(" - ")
            liga_n = re.sub(r"\s\d{2}-\d{2}$", "", liga_n.strip())           # "Liga MX U21 25-26" -> "Liga MX U21"
            pais_l = pais_l.strip() or PAIS_LIGA.get(slug(liga_n), "")
            linea_liga = " · ".join(x for x in (liga_n, pais_l, TEMPORADA) if x)
            pos["jugadores"].append({
                "id": jid,
                "liga": df.at[i, "_liga"] if "_liga" in df.columns else None,
                "nombre": completo or nom_x,
                "nombreExcel": nom_x,
                "equipo": equipo,
                "equipoTemp": eq_t,
                "lineaLiga": linea_liga,
                "subtitulo": f"Temporada {TEMPORADA}" if MODO_TEMPORADA else None,   # portada: solo temporadas anteriores
                "posicion": posicion,
                "posWyscout": None if C.COL_POSICION_WYSCOUT not in df.columns or es_vacio(df.at[i, C.COL_POSICION_WYSCOUT])
                else str(df.at[i, C.COL_POSICION_WYSCOUT]).strip(),
                "minutos": 0 if math.isnan(minutos) else int(minutos),
                "datos": datos,
                "stats": stats_de(df, i, posicion, faltan),
                "foto": foto,
                "mapa": mapa,
                "video": videos.get(slug(nom_x)),
                "radaresMsg": radares_msg,
                "nombrePortada": nombre_portada(nom_x, completo),
                "radares": radares,
                "fila": (df.at[i, "_fila"] if "_fila" in df.columns and isinstance(df.at[i, "_fila"], dict) else None),
                "agregado": (df.at[i, "_agregado"] if "_agregado" in df.columns and not es_vacio(df.at[i, "_agregado"])
                             else None),
            })
        for c in sorted(faltan):
            rep["columnas"].append(f"[{origen}] {c}")
            print(f"  [aviso] columna que no viene en el Excel: {c}")

    todos = {slug(j["nombreExcel"]) for p in posiciones.values() for j in p["jugadores"]}
    for col, vals in extra.items():
        for k, (nombre, _) in vals.items():
            if k not in todos:
                rep["extra_sin_jugador"].append(nombre)
    lista = sorted(posiciones.values(), key=lambda p: (-1 if p.get("pumas") else
                                                       orden_pos.index(p["label"]) if p["label"] in orden_pos else 99, p["label"]))
    for p in lista:
        if p.get("pumas"):                                  # Pumas: por posición y luego por nombre
            p["jugadores"].sort(key=lambda j: (orden_pos.index(j["posicion"]) if j["posicion"] in orden_pos else 99, slug(j["nombre"])))
        else:
            # lo último que se agregó a la lista, hasta arriba; luego los de Excel por nombre
            p["jugadores"].sort(key=lambda j: slug(j["nombre"]))
            p["jugadores"].sort(key=lambda j: j.get("agregado") or "", reverse=True)

    # radares nuevos o que cambiaron: todos juntos, varios a la vez
    if pendientes:
        import time
        t0 = time.time()
        fallos = mod_radares.dibujar_pendientes(pendientes, cache, procesar=lambda r: recortar_radar(r, r))
        for job, err in fallos:
            rep["sin_radar"].append(f"{job['etiqueta']}: error al generar: {err}")
            for _, r in job["rutas"]:
                dst = f"img/radares/{os.path.basename(r)}"
                if dst in job["lista_ficha"]:
                    job["lista_ficha"].remove(dst)
        print(f"  Radares listos en {time.time() - t0:.0f} s ({len(pendientes) - len(fallos)} ok, {len(fallos)} con error)")

    # caché de radares: solo lo que sigue en uso
    vivos = {os.path.basename(u).rsplit("_", 1)[0] for u in usados if u.startswith("img/radares/")}
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in cache.items() if k in vivos}, f, indent=0, sort_keys=True)

    # borrar imágenes que ya no se usan
    for sub, d in OUT_IMG.items():
        for f in os.listdir(d):
            if not f.startswith(".") and os.path.isfile(os.path.join(d, f)) and f"img/{sub}/{f}" not in usados:
                os.remove(os.path.join(d, f))

    guardar_huellas_img()

    # ?v=<huella del contenido> en cada imagen: si un radar/foto/mapa cambia, el navegador baja el nuevo.
    # Es del contenido (no de la fecha): si la imagen no cambió, el enlace tampoco y no hay nada que publicar.
    import hashlib
    _vh = {}

    def _v(u):
        p = os.path.join(DOCS, u) if u else None
        if not (p and os.path.isfile(p)):
            return u
        if p not in _vh:
            _vh[p] = hashlib.sha1(open(p, "rb").read()).hexdigest()[:10]
        return f"{u}?v={_vh[p]}"
    for p_ in lista:
        for j in p_["jugadores"]:
            j["foto"], j["mapa"] = _v(j.get("foto")), _v(j.get("mapa"))
            j["radares"] = [_v(r) for r in j.get("radares") or []]

    payload = {
        "generado": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "modo": modo,
        "posiciones": lista,
        "avisosLista": rep.get("_avisos", {}),
        "temporada": TEMPORADA,
        "temporadaActual": TEMPORADA_ACTUAL,
        "temporadas": temporadas_pagina(),
    }
    with open(OUT_DATA, "w", encoding="utf-8") as f:
        f.write("window.FICHAS = ")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")

    # (index.html ya no se modifica: carga los .js con ?v=<hora> él solo; así no hay conflictos de git)

    titulos = {
        "lista": "Problemas en la lista de fichas (hoja lista_fichas)",
        "pumas": "Fichas de Pumas con problemas",
        "sin_posicion": "Archivos que no se reconocen como posición (revisa POSICIONES en config.py)",
        "repetidos": "Jugadores repetidos en la misma posición (se tomó el primero; la lista gana sobre los Excel)",
        "columnas": "Columnas que pide config.py y no vienen en el Excel",
        "paises": "Países sin traducir (agrégalos en TRADUCCION_PAISES de config.py)",
        "sin_nombre": "Sin nombre completo (se usa el del Excel)",
        "sin_foto": "Sin foto",
        "sin_mapa": "Sin mapa de calor",
        "sin_radar": "Radares faltantes",
        "radar_extra": "Carpetas con más radares del máximo (MAX_RADARES)",
        "radar_ignorado": "Imágenes en carpetas de radares que no se usan (el vs debe llamarse <Jugador>_<Otro>.png)",
        "extra_sin_jugador": "Nombres en los Excel de datos extra que no están en ningún Excel de posición",
        "eliminadas": "Fichas de Excel que no salen porque se eliminaron desde la página (pestaña Eliminadas de lista_fichas)",
    }
    with open(REPORTE, "w", encoding="utf-8") as f:
        f.write(f"Reporte de actualización — {payload['generado']}\n")
        for k, t in titulos.items():
            items = sorted(set(rep[k]))
            f.write(f"\n=== {t}: {len(items)}\n" + "".join(f"  - {x}\n" for x in items))

    n = sum(len(p["jugadores"]) for p in lista)
    print(f"\nModo: {({'lista': 'lista de fichas', 'pumas': 'fichas de Pumas (' + ('página, docs/pumas/' if MODO_WEB else 'solo local, pumas_local/') + ')'}).get(modo, 'Excel por posición')}")
    print(f"Listo -> {os.path.relpath(OUT_DATA, BASE)}  ({n} fichas en {len(lista)} posiciones, "
          f"{os.path.getsize(OUT_DATA) / 1024:.0f} KB)")
    for k in ("lista", "pumas", "sin_posicion", "columnas", "paises", "sin_nombre", "sin_foto", "sin_mapa", "sin_radar"):
        if rep[k]:
            print(f"  {titulos[k].split(' (')[0]}: {len(set(rep[k]))}")
    print(f"  Detalle en {os.path.basename(REPORTE)}")


if __name__ == "__main__":
    if "--temporadas" in sys.argv:
        todas_las_temporadas()
    else:
        main()
