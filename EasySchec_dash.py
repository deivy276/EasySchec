# -*- coding: utf-8 -*-
"""
EasySchec (Dash)

Sección 1: Configuración general, utilidades y carga de librerías

- Lee librerías CSV desde la carpeta:  ./librerias
    - casing_liner_library.csv
    - tubing_library.csv
    - accesorios_library.csv
    - fluidos_library.csv
    - figuras_accesorios.csv
- Define rutas de proyectos, constantes globales y funciones auxiliares.
"""

from __future__ import annotations

import os
import re
import math
from math import pi   # 👈 AÑADIR ESTA LÍNEA
import base64 # <--- AGREGAR ESTO AL INICIO
import io
import json
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
from dash import (
    Dash, html, dcc, dash_table,
    Output, Input, State, callback_context
)
from dash.dash_table.Format import Format
import dash_bootstrap_components as dbc
from dash.exceptions import PreventUpdate


# ------------------- Constantes generales -------------------

APP_NAME = "EasySchec"
PORT = 8051

# Conversión de unidades
FT_TO_M = 0.3048
M_TO_FT = 1 / FT_TO_M
BBL_TO_M3 = 0.1589873
M3_TO_BBL = 1 / BBL_TO_M3

# --- Tamaños típicos de agujero/bit por OD de casing (pulgadas) ---
# Basados en práctica común: 20" en 26", 13-3/8" en 17-1/2", 9-5/8" en 12-1/4", etc.
HOLE_SIZE_DEFAULTS = {
    4.50: 6.00,    # 4-1/2" en 6"
    5.50: 8.75,    # 5-1/2" en 8-3/4"
    7.00: 8.50,    # 7" en 8-1/2"
    9.625: 12.25,  # 9-5/8" en 12-1/4"
    13.375: 17.50, # 13-3/8" en 17-1/2"
    16.00: 20.00,  # 16" en 20"
    18.625: 24.00, # 18-5/8" en 24"
    20.00: 26.00,  # 20" en 26"
    22.00: 26.00,  # 22" en 26" (práctica frecuente)
}

# Margen genérico si no hay dato en la tabla (fallback)
HOLE_MARGIN_IN = 2.0

# Escala horizontal para el esquemático (pulgadas -> coordenada X)
ESCALA_X = 0.02

# Colores base
COLOR_CASING = "#1B4965"
COLOR_TUBING = "#1985A1"
# Colores para el símbolo del packer
COLOR_PACKER_BODY = "#C3CBD7"   # cuerpo gris claro
COLOR_PACKER_SLIP = "#7F8690"   # orejas / slips
COLOR_PACKER_BAND = "#111111"   # bandas de sellado

# Colores transparentes para los anulares (fluidos)
COLOR_ANULARES = [
    "rgba(27, 73, 101, 0.16)",   # azul grisáceo (combina con fondo)
    "rgba(25, 133, 161, 0.16)",  # turquesa tenue
    "rgba(255, 193, 7, 0.16)",   # amarillo suave
    "rgba(108, 117, 125, 0.16)", # gris tenue
]

# ------------------- Agujero perforado / bit size -------------------

# Tabla típica de tamaño de agujero/bit por OD de casing
# (puedes ampliarla o ajustar valores cuando quieras)
BIT_SIZE_MAP = [
    (4.5,   6.0),     # 4½"    -> 6"
    (5.5,   7.875),   # 5½"    -> 7-7/8"
    (7.0,   9.0),     # 7"     -> 9"
    (9.625, 12.25),   # 9-5/8" -> 12-1/4"
    (13.375,17.5),    # 13-3/8"-> 17-1/2"
    (16.0,  20.0),    # 16"    -> ~20"
    (20.0,  26.0),    # 20"    -> 26"
]

HOLE_MARGIN_MIN = 2.0  # pulgadas, margen mínimo de seguridad


# ------------------- Rutas del proyecto -------------------

import sys
import os

# Función para obtener la ruta correcta si está empaquetado o no
def resource_path(relative_path):
    """Obtiene la ruta absoluta al recurso, funciona para dev y para PyInstaller"""
    try:
        # PyInstaller crea una carpeta temporal en _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)

# --- Definición de directorios usando la función dinámica ---
# Esto buscará la carpeta 'Librerias' junto al ejecutable o dentro de él
LIB_DIR = resource_path("Librerias")
PROJECTS_DIR = resource_path("proyectos")

# Aseguramos que existan (para escritura, la carpeta proyectos debe estar afuera)
if not os.path.exists(PROJECTS_DIR):
    # Si estamos en el exe, intentamos crearla en la carpeta del usuario o junto al exe
    # Para simplificar, usaremos la ruta actual de ejecución para guardar proyectos
    PROJECTS_DIR = os.path.join(os.getcwd(), "proyectos")
    os.makedirs(PROJECTS_DIR, exist_ok=True)


# ------------------- Utilidades generales -------------------

def recommended_hole_od(od_casing_in: float | None) -> float:
    """
    Devuelve un diámetro de agujero/bit recomendado (in) para un OD de casing dado.

    - Usa una tabla BIT_SIZE_MAP con pares (OD_casing, bit_size).
    - Si el OD no coincide exactamente, toma el registro más cercano.
    - Como respaldo aplica un margen mínimo HOLE_MARGIN_MIN.
    """
    if od_casing_in is None:
        return 0.0
    try:
        od = float(od_casing_in)
    except Exception:
        return 0.0

    # Buscar el OD más cercano en la tabla
    closest = None
    best_diff = None
    for od_ref, bit_size in BIT_SIZE_MAP:
        diff = abs(od - od_ref)
        if best_diff is None or diff < best_diff:
            best_diff = diff
            closest = (od_ref, bit_size)

    if closest is not None:
        _, bit_size = closest
        # Asegurar que el agujero sea mayor que el casing al menos HOLE_MARGIN_MIN
        if bit_size <= od + 0.1:
            bit_size = od + HOLE_MARGIN_MIN
        return bit_size

    # Respaldo: OD + margen fijo
    return od + HOLE_MARGIN_MIN


def pulgadas_a_m(valor: float | None) -> float | None:
    """Convierte pulgadas a metros."""
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return None
    return float(valor) * 0.0254


def m_a_pies(valor: float | None) -> float | None:
    """Convierte metros a pies."""
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return None
    return float(valor) * M_TO_FT


def pies_a_m(valor: float | None) -> float | None:
    """Convierte pies a metros."""
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return None
    return float(valor) * FT_TO_M


def normalizar_columnas(df: pd.DataFrame) -> pd.DataFrame:
    """Limpia nombres de columnas (trim) y los vuelve string."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    return df


def slugify(text: str | None) -> str:
    """Convierte un texto en un 'slug' para nombres de archivo."""
    if not text:
        return "proyecto"
    text = text.strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = text.strip("_")
    return text or "proyecto"


def listar_proyectos() -> list[dict]:
    """Lista los proyectos guardados en la carpeta pro⁠yectos/."""
    opciones = []
    if not os.path.isdir(PROJECTS_DIR):
        return opciones

    for fname in sorted(os.listdir(PROJECTS_DIR)):
        if not fname.lower().endswith(".json"):
            continue
        ruta = os.path.join(PROJECTS_DIR, fname)
        etiqueta = fname
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                data = json.load(f)
                etiqueta = data.get("proyecto_nombre", fname)
        except Exception:
            pass

        opciones.append({"label": etiqueta, "value": fname})
    return opciones

def cargar_librerias_csv(
    nombre_archivo: str,
    columnas_requeridas: list[str] | None = None
) -> pd.DataFrame:
    """
    Carga una librería CSV desde la carpeta ./librerias.

    Si no se puede leer el archivo, devuelve un DataFrame vacío
    con las columnas requeridas (si se especifican).
    """
    ruta = os.path.join(LIB_DIR, nombre_archivo)
 
    
    
    # --- intentar varias codificaciones ---
    encodings_to_try = ["utf-8", "latin1", "cp1252"]
    df = None
    last_error = None

    for enc in encodings_to_try:
        try:
            df = pd.read_csv(ruta, encoding=enc)
            df = normalizar_columnas(df)
            if enc != "utf-8":
                print(f"[EasySchec] '{nombre_archivo}' cargado con encoding '{enc}'")
            break
        except UnicodeDecodeError as e:
            last_error = e
            continue
        except Exception as e:
            print(f"[EasySchec] Error al leer '{ruta}' con encoding '{enc}': {e!r}")
            # error distinto a encoding → salimos
            return pd.DataFrame(columns=columnas_requeridas or [])
    else:
        # No se pudo leer con ninguna codificación
        print(f"[EasySchec] No se pudo cargar '{ruta}': {last_error!r}")
        return pd.DataFrame(columns=columnas_requeridas or [])

    # --- verificar columnas requeridas ---
    if columnas_requeridas:
        faltan = [c for c in columnas_requeridas if c not in df.columns]
        if faltan:
            print(
                f"[EasySchec] Advertencia: en '{nombre_archivo}' faltan columnas: {faltan}. "
                f"Columnas encontradas: {list(df.columns)}"
            )
            return pd.DataFrame(columns=columnas_requeridas)

    return df

# ------------------- Carga de librerías y limpieza -------------------

def convertir_a_decimal(valor):
    """Intenta convertir '4 1/2' o '9.625' a float 4.5 o 9.625"""
    if pd.isna(valor): return 0.0
    s = str(valor).strip()
    try:
        # Si es un número directo
        return float(s)
    except ValueError:
        # Si es fracción con espacio "4 1/2"
        if ' ' in s:
            partes = s.split()
            if len(partes) == 2:
                try:
                    entero = float(partes[0])
                    frac = partes[1].split('/')
                    decimal = float(frac[0]) / float(frac[1])
                    return entero + decimal
                except:
                    pass
        return 0.0

# 1) Casing / Liner
CASING_LIB = cargar_librerias_csv(
    "casing_liner_library.csv",
    columnas_requeridas=["nominal_size", "weight_lbft", "od_in", "id_in"]
)

# --- CORRECCIÓN IMPORTANTE: Convertir OD a números reales ---
if not CASING_LIB.empty:
    # Convertir columna od_in a float usando la función auxiliar
    CASING_LIB["od_in"] = CASING_LIB["od_in"].apply(convertir_a_decimal)
    # Convertir id_in también por si acaso
    CASING_LIB["id_in"] = CASING_LIB["id_in"].apply(convertir_a_decimal)
    
    # Asegurar que weight_lbft sea numérico
    CASING_LIB["weight_lbft"] = pd.to_numeric(CASING_LIB["weight_lbft"], errors='coerce')

# Nominales para dropdown (ordenados numéricamente)
if not CASING_LIB.empty:
    # 1. Obtenemos la lista única de textos
    lista_nominales = CASING_LIB["nominal_size"].dropna().astype(str).unique().tolist()
    
    # 2. Ordenamos usando la función auxiliar como 'key'
    # Esto convierte temporalmente "9 5/8" a 9.625 para saber su posición
    CASING_NOMINALES = sorted(lista_nominales, key=convertir_a_decimal)
else:
    CASING_NOMINALES = []

# ------------------- Columnas tabla Casing / Liner -------------------

CASING_COLUMNS = [
    {"name": "Tipo",                "id": "tipo",          "editable": False},
    {"name": "Nominal",             "id": "nominal",       "editable": False},
    {"name": "Peso (lb/ft)",        "id": "peso_lbft",     "editable": False},
    {"name": "Metalurgia",          "id": "metalurgia",    "editable": False},
    {"name": "Rosca",               "id": "rosca",         "editable": False},
    {"name": "OD (pulg)",           "id": "od_pulg",       "editable": False},
    {"name": "ID (pulg)",           "id": "id_pulg",       "editable": False},
    {
        "name": "Agujero / Bit (pulg)",
        "id": "hole_od_pulg",       # clave interna, sin espacios
        "editable": True,
        "type": "numeric",
    },
    {"name": "Top",                 "id": "top",           "editable": False},
    {"name": "Bottom",              "id": "bottom",        "editable": False},
    {"name": "Offset Etiqueta (+/-)", "id": "label_offset", "type": "numeric"},
                                ]

# 2) Tubing
TUBING_LIB = cargar_librerias_csv(
    "tubing_library.csv",
    columnas_requeridas=["nominal_size", "od_in", "weight_lbft", "wall_in", "id_in", "drift_in"]
)

TUBING_NOMINALES = sorted(
    TUBING_LIB["nominal_size"].dropna().astype(str).unique().tolist()
) if not TUBING_LIB.empty else []


# 3) Accesorios
ACCESORIOS_LIB = cargar_librerias_csv(
    "accesorios_library.csv",
    columnas_requeridas=[
        "Nombre_base", "Tipo", "String_sugerido",
        "OD_pulg", "ID_pulg", "Longitud_m", "Figura_id", "Notas"
    ]
)

TIPOS_ACCESORIO = sorted(
    ACCESORIOS_LIB["Tipo"].dropna().astype(str).unique().tolist()
) if not ACCESORIOS_LIB.empty else []


# 4) Fluidos
FLUIDOS_LIB = cargar_librerias_csv(
    "fluidos_library.csv",
    columnas_requeridas=[
        "nombre_fluido", "tipo",
        "densidad_min_ppg", "densidad_max_ppg", "densidad_ref_ppg"
    ]
)

NOMBRES_FLUIDOS = sorted(
    FLUIDOS_LIB["nombre_fluido"].dropna().astype(str).unique().tolist()
) if not FLUIDOS_LIB.empty else []

# --- Colores para fluidos en anulares (semi–transparentes) ---
FLUID_COLOR_MAP = {
    "cemento":   "rgba(108, 117, 125, 0.55)",  # gris medio
    "salmuera":  "rgba(13, 110, 253, 0.45)",   # azul intenso
    "aceite":    "rgba(52, 58, 64, 0.45)",     # gris oscuro
    "diesel":    "rgba(173, 181, 189, 0.45)",  # gris claro
    "nitrogeno": "rgba(253, 126, 20, 0.45)",   # naranja
    "agua":      "rgba(0, 123, 255, 0.45)",    # azul fuerte (muy visible)
    "aire":      "rgba(25, 135, 84, 0.45)",    # verde
    "lodo":      "rgba(160, 100, 60, 0.60)",
    "otro":      "rgba(108, 117, 125, 0.25)",  # fallback suave
}


# ------------------- 5) Carga de Metalurgias y Roscas (Dinámico) -------------------

# Cargar Metalurgias desde CSV
METALLURGY_LIB = cargar_librerias_csv(
    "metallurgy_library.csv",
    columnas_requeridas=["metallurgy_library"]
)

if not METALLURGY_LIB.empty:
    # Extraer valores únicos, eliminar vacíos y ordenar
    METALURGIAS_UNICAS = sorted(
        METALLURGY_LIB["metallurgy_library"].dropna().astype(str).unique().tolist()
    )
else:
    # Fallback por si falla el archivo
    METALURGIAS_UNICAS = [
        "J-55", "K-55", "N-80", "L-80", "C-90", "C-95", "T-95", "P-110", 
        "Q-125", "13Cr", "22Cr", "25Cr"
    ]


# Cargar Roscas (Conexiones) desde CSV
CONNECTION_LIB = cargar_librerias_csv(
    "Connection_library.csv",
    columnas_requeridas=["Connection_library"]
)

if not CONNECTION_LIB.empty:
    # Extraer valores únicos, eliminar vacíos y ordenar
    ROSCAS_UNICAS = sorted(
        CONNECTION_LIB["Connection_library"].dropna().astype(str).unique().tolist()
    )
else:
    # Fallback por si falla el archivo
    ROSCAS_UNICAS = [
        "STC", "LTC", "BTC", "EUE", "NUE", "VamTop", "Premium", "Hydril"
    ]

def _normalizar_txt(s: str | None) -> str:
    """Normaliza texto genérico (para fluidos, etc.)."""
    if not s:
        return ""
    s = str(s).strip().lower()
    s = (s
         .replace("á", "a")
         .replace("é", "e")
         .replace("í", "i")
         .replace("ó", "o")
         .replace("ú", "u")
         .replace("ñ", "n"))
    return s
  
def _clasificar_fluido_texto(nombre: str | None, tipo: str | None = None) -> str:
    """
    Devuelve una clave estándar presente en FLUID_COLOR_MAP
    a partir del texto de la columna 'Fluido' o del tipo en FLUIDOS_LIB.
    """
    base = _normalizar_txt(nombre) or _normalizar_txt(tipo)
    if not base:
        return "otro"

    if "cement" in base:
        return "cemento"
    if "salmuera" in base or "brine" in base or "salada" in base:
        return "salmuera"

    if "agua" in base or "water" in base or "fw" in base or "dulc" in base:
        return "agua"

    if "diesel" in base or "gasoleo" in base:
        return "diesel"
    if "nitro" in base:
        return "nitrogeno"
    if "aire" in base or "air" in base:
        return "aire"
    if "aceite" in base or "oil" in base:
        return "aceite"
    if "lodo" in base or "mud" in base:
        return "lodo"

    return "otro"


def get_color_fluido(nombre_fluido: str | None) -> str:
    """
    Se usa directamente con el texto de la columna 'Fluido' de la tabla de anulares.
    Si coincide con FLUIDOS_LIB, también aprovecha su columna 'tipo'.
    """
    tipo = None
    if nombre_fluido and not FLUIDOS_LIB.empty:
        df = FLUIDOS_LIB[FLUIDOS_LIB["nombre_fluido"].astype(str) == str(nombre_fluido)]
        if not df.empty:
            tipo = df.iloc[0].get("tipo")

    clave = _clasificar_fluido_texto(nombre_fluido, tipo)
    return FLUID_COLOR_MAP.get(clave, FLUID_COLOR_MAP["otro"])


# Alias para compatibilidad si en algún sitio se sigue usando este nombre
def get_fluid_color_rgba(nombre_fluido: str | None) -> str:
    return get_color_fluido(nombre_fluido)


# 5) Figuras de accesorios
FIGURAS_LIB = cargar_librerias_csv(
    "figuras_accesorios.csv",
    columnas_requeridas=[
        "Figura_id", "Tipo_accesorio", "Forma", "Offset_x",
        "Altura_relativa_m", "Color_linea", "Color_relleno", "Mostrar_texto"
    ]
)

# Para facilitar el join por tipo de accesorio
if not FIGURAS_LIB.empty:
    FIGURAS_LIB["Tipo_accesorio_low"] = FIGURAS_LIB["Tipo_accesorio"].astype(str).str.lower()
else:
    FIGURAS_LIB["Tipo_accesorio_low"] = []

# ----------------------------------------------------------
# Utilidades para gestión de documento (Nuevo / Abrir / Guardar)
# ----------------------------------------------------------
def _build_project_payload(
    nombre,
    datos_pozo,
    casing,
    tubing,
    anulares,
    accesorios,
    disparos,
    unidades,
    warnings,
    anotaciones,
    elevacion,
):
    """Empaqueta todo el estado del documento en un solo dict."""
    return {
        "nombre": nombre or "EasySchec",
        "app": APP_NAME,
        "version": "1.0",
        "timestamp": datetime.now().isoformat(),
        "datos_pozo": datos_pozo or {},
        "casing": casing or [],
        "tubing": tubing or [],
        "anulares": anulares or [],
        "accesorios": accesorios or [],
        "disparos": disparos or [],
        "elevacion": elevacion or {},
        "unidades": unidades or {},
        "warnings": warnings or [],
        "anotaciones": anotaciones or [],
    }


def _generar_nombre_archivo(nombre=None):
    """Genera un nombre de archivo limpio + timestamp."""
    base = (nombre or "EasySchec").strip()
    base = re.sub(r"[^A-Za-z0-9_\-]+", "_", base) or "EasySchec"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{base}_{stamp}.json"


def _guardar_archivo_proyecto(payload, filename):
    """Guarda el proyecto como JSON en la carpeta proyectos/."""
    path = os.path.join(PROJECTS_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path

# ==========================================================
# SECCIÓN 2 · Creación de la app y layout principal
# ==========================================================

def crear_figura_vacia():
    """Figura vacía inicial para el esquemático."""
    fig = go.Figure()
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(
        template="plotly_white",
        plot_bgcolor="#E0F7FA",   # fondo azul cielo
        paper_bgcolor="#f8f9fa",
        margin=dict(l=0, r=0, t=5, b=10),
        annotations=[
            dict(
                text="Captura datos en la columna central para ver el esquemático.",
                x=0.5, y=0.5,
                xref="paper", yref="paper",
                showarrow=False,
                font=dict(size=14, color="grey"),
            )
        ],
    )
    return fig

# ------------------- Crear la app Dash -------------------
app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.FLATLY],
    suppress_callback_exceptions=True,
    title=APP_NAME,
)
server = app.server

# (Este menú tipo dropdown ya no se usa, lo puedes borrar si quieres)
document_menu = dbc.DropdownMenu(
    label="Documento",
    id="menu-documento",
    size="sm",
    color="secondary",
    className="mb-0",
    children=[
        dbc.DropdownMenuItem("Nuevo", id="menu-doc-nuevo"),
        dbc.DropdownMenuItem("Abrir…", id="menu-doc-abrir"),
        dbc.DropdownMenuItem(divider=True),
        dbc.DropdownMenuItem("Guardar", id="menu-doc-guardar"),
        dbc.DropdownMenuItem("Guardar como…", id="menu-doc-guardar-como"),
        dbc.DropdownMenuItem(divider=True),
        dbc.DropdownMenuItem("Exportar…", id="menu-doc-exportar"),
    ],
)

# =============================================================================
# 1. PANEL DE VOLÚMENES (CON BOTÓN DE RECÁLCULO)
# =============================================================================
def layout_panel_volumenes():
    """Panel lateral con tablas, reporte de ingeniería y GAPs al final."""
    return html.Div(
        [
            # 1. Botón Recalcular
            dbc.Row(
                [dbc.Col(dbc.Button("🔄 Recalcular Todo", id="btn-recalcular-volumenes", color="success", outline=True, size="sm", className="w-100"), width=12)],
                className="mb-2"
            ),

            # 2. Reporte Operativo (Zapatas, TOC)
            dbc.Card(
                [
                    dbc.CardHeader("Reporte Operativo / Ingeniería", className="fw-bold text-white bg-primary"),
                    dbc.CardBody(html.Div(id="reporte-avanzado", className="small"), className="p-2"),
                ],
                className="mb-3 shadow-sm",
            ),

            # 3. Tabla Capacidades Internas
            dbc.Card(
                [
                    dbc.CardHeader("Capacidades Internas", className="fw-bold bg-light"),
                    dbc.CardBody(
                        dash_table.DataTable(
                            id="tabla-vol-tubulares",
                            columns=[
                                {"name": "Elemento", 'id': "elemento"},
                                {"name": "Tipo", 'id': "tipo"},
                                {"name": 'Nominal', 'id': "nominal"},
                                {"name": "ID (\")", 'id': "id_pulg"},
                                {"name": "Long (m)", 'id': "long_m"},
                                {"name": "Cap (bbl/m)", 'id': "cap_bbl_m"},
                                {"name": "Vol (bbl)", 'id': "vol_bbl"},
                                {"name": "Peso (ton)", 'id': "peso_ton"},
                            ],
                            data=[], editable=False, fixed_rows={'headers': True},
                            style_table={"overflowX": "auto", "maxHeight": "30vh", "minWidth": "100%"},
                            style_cell={"textAlign": "left", "padding": "5px", "fontSize": 11, "color": "black", "fontFamily": "sans-serif"},
                            style_header={"backgroundColor": "#fff3cd", "fontWeight": "bold", "color": "black", "fontSize": 11},
                            page_action="none",
                        ),
                        className="p-0"
                    ),
                ],
                className="mb-3 shadow-sm",
            ),

            # 4. Tabla Volúmenes Anulares
            dbc.Card(
                [
                    dbc.CardHeader("Volúmenes Anulares", className="fw-bold bg-light"),
                    dbc.CardBody(
                        dash_table.DataTable(
                            id="tabla-vol-anulares",
                            columns=[
                                {"name": "Anular", 'id': "nombre"},
                                {"name": "Top", 'id': "top_ui"},
                                {"name": "Base", 'id': "bottom_ui"},
                                {"name": "Fluido", 'id': "fluido"},
                                {"name": "Vol (bbl)", 'id': "vol_bbl"},
                                {"name": "Masa (ton)", 'id': "masa_ton"},
                            ],
                            data=[], editable=False, fixed_rows={'headers': True},
                            style_table={"overflowX": "auto", "maxHeight": "30vh", "minWidth": "100%"},
                            style_cell={"textAlign": "left", "padding": "5px", "fontSize": 11, "color": "black", "fontFamily": "sans-serif"},
                            style_header={"backgroundColor": "#fff3cd", "fontWeight": "bold", "color": "black", "fontSize": 11},
                            page_action="none",
                        ),
                        className="p-0"
                    ),
                ],
                className="mb-3 shadow-sm",
            ),

            # 5. NUEVO: Análisis de Holgura (AQUÍ ESTABA FALTANDO EL ID)
            dbc.Card(
                [
                    dbc.CardHeader("Análisis de Holgura (GAP)", className="fw-bold bg-light text-dark"),
                    dbc.CardBody(html.Div(id="gap-analysis-content", className="small"), className="p-0"),
                ],
                className="mb-3 shadow-sm",
            ),
            
            # Resumen final
            html.Div(id="resumen-volumenes", className="small text-muted mt-2")
        ]
    )

def layout_principal():
    # Definir ruta segura por si la variable global no existe
    ruta_proyectos = PROJECTS_DIR if 'PROJECTS_DIR' in globals() else "./proyectos"

    return dbc.Container(
        style={
            "padding": "0.5rem 0.75rem", 
            "backgroundColor": "#f0f2f5",
            "minHeight": "100vh"
        },
        
        children=[
            # 1. STORES
            dcc.Store(id="store-datos-pozo", data={}),
            dcc.Store(id="store-casing", data=[]),
            dcc.Store(id="store-tubing", data=[]),
            dcc.Store(id="store-anulares", data=[]),
            dcc.Store(id="store-accesorios", data=[]),
            dcc.Store(id="store-unidades", data={"profundidad": "m"}),
            dcc.Store(id="store-warnings", data=[]),
            dcc.Store(id="store-anotaciones", data=[]),
            dcc.Store(id="store-documento", data={"filename": None, "nombre": None}),
            dcc.Store(id="store-disparos", data=[]),
            dcc.Store(id="store-elevacion", data={}),

            # 2. ENCABEZADO
            dbc.Card(
                dbc.CardBody(
                    dbc.Row(
                        [
                            dbc.Col(
                                html.Div(
                                    [
                                        html.Span("EasySchec", style={"fontSize": "24px", "fontWeight": "800", "color": "#1B4965", "letterSpacing": "-0.5px"}),
                                        html.Span("v1.0", className="badge bg-light text-secondary ms-2 border", style={"fontSize": "10px", "verticalAlign": "middle"}),
                                    ],
                                    className="d-flex align-items-center"
                                ),
                                width="auto", className="me-4"
                            ),
                            dbc.Col(
                                dbc.ButtonGroup(
                                    [
                                        dbc.Button(["📄 Nuevo"], id="doc-menu-nuevo", color="primary", n_clicks=0, className="border-end border-light"),
                                        dbc.Button(["📂 Abrir"], id="doc-menu-abrir", color="primary", n_clicks=0, className="border-end border-light"),
                                        dbc.Button(["💾 Guardar"], id="doc-menu-guardar", color="primary", n_clicks=0),
                                        dbc.DropdownMenu(
                                            [
                                                dbc.DropdownMenuItem("Guardar como...", id="doc-menu-guardar-como"),
                                                dbc.DropdownMenuItem(divider=True),
                                                dbc.DropdownMenuItem("Exportar / Descargar...", id="doc-menu-exportar"),
                                            ],
                                            label="▼", color="primary", caret=False,
                                        ),
                                    ],
                                    size="sm", className="shadow-sm"
                                ),
                                width="auto", className="d-flex align-items-center"
                            ),
                            dbc.Col(
                                html.Div(
                                    [
                                        html.Span(id="document-status", className="small text-muted me-3 text-end", style={"fontSize": "0.8rem", "fontStyle": "italic"}),
                                        html.Div(
                                            [
                                                dbc.Label("Autosave", html_for="autosave-toggle", className="small text-muted me-2 mb-0"),
                                                dbc.Checklist(id="autosave-toggle", options=[{"label": "", "value": "on"}], value=[], switch=True, inline=True),
                                            ],
                                            className="d-flex align-items-center border rounded-pill px-3 py-1 bg-light"
                                        ),
                                        dcc.Interval(id="autosave-interval", interval=5*60*1000, n_intervals=0, disabled=True),
                                    ],
                                    className="d-flex justify-content-end align-items-center w-100"
                                ),
                                width=True,
                            ),
                        ],
                        align="center", className="g-0"
                    )
                ),
                className="mb-3 shadow-sm border-0", style={"backgroundColor": "#ffffff"}
            ),

            # 3. PANELES FLOTANTES (ESTE ES EL CAMBIO CLAVE)
            html.Div(
                id="panel-abrir-doc",
                children=dbc.Card(
                    [
                        dbc.CardHeader("📂 Cargar proyecto desde tu PC", className="fw-bold small bg-light"),
                        dbc.CardBody(
                            [
                                html.Small("Sube el archivo .json seleccionado:", className="text-muted d-block mb-2"),
                                
                                # --- CAJA PUNTEADA (UPLOAD) ---
                                dcc.Upload(
                                    id='upload-proyecto',
                                    children=html.Div([
                                        'Arrastra y suelta o ',
                                        html.A('Selecciona un Archivo', style={"fontWeight": "bold", "textDecoration": "underline"})
                                    ]),
                                    style={
                                        'width': '100%',
                                        'height': '60px',
                                        'lineHeight': '60px',
                                        'borderWidth': '1px',
                                        'borderStyle': 'dashed',
                                        'borderRadius': '5px',
                                        'textAlign': 'center',
                                        'margin': '10px',
                                        'cursor': 'pointer',
                                        'backgroundColor': '#fafafa'
                                    },
                                    multiple=False
                                ),
                                # ------------------------------
                            ]
                        ),
                    ],
                    className="mb-2 shadow"
                ),
                style={"display": "none"},
            ),
            html.Div(id="panel-guardar-doc"),

            # 4. CONTENIDO PRINCIPAL
            dbc.Row(
                [
                    # COL 1: ESQUEMÁTICO
                    dbc.Col(
                        [
                            html.Div(
                                [
                                    html.H5("Esquemático", className="text-primary m-0", style={"fontWeight": "700"}),
                                    dbc.Button("⚙ Configurar Visualización", id="btn-toggle-capas", color="light", size="sm", className="border text-muted"),
                                ],
                                className="d-flex justify-content-between align-items-center mb-2"
                            ),
                            dbc.Collapse(
                                dbc.Card(
                                    dbc.CardBody(
                                        [
                                            html.Small("Capas:", className="text-uppercase text-muted fw-bold"),
                                            dbc.Checklist(
                                                id="layers-checklist",
                                                options=[
                                                    {"label": "Casing", "value": "casing"},
                                                    {"label": "Tubing", "value": "tubing"},
                                                    {"label": "Accesorios", "value": "accesorios"},
                                                    {"label": "Fluidos", "value": "anulares"},
                                                ],
                                                value=["casing", "tubing", "accesorios", "anulares"],
                                                switch=True, inline=True, className="mb-2"
                                            ),
                                            html.Hr(className="my-1"),
                                            dbc.Row([
                                                dbc.Col(html.Small("Color de Fondo:", className="text-uppercase text-muted fw-bold"), width=12),
                                                dbc.Col(
                                                    dcc.Dropdown(
                                                        id="bg-color-selector",
                                                        options=[
                                                            {"label": "Blanco (Estándar)", "value": "white"},
                                                            {"label": "Azul Cielo (Claro)", "value": "#E0F7FA"},
                                                            {"label": "Gris Suave", "value": "#f8f9fa"},
                                                            {"label": "Papel Antiguo", "value": "#faf0e6"},
                                                            {"label": "Oscuro (Blueprint)", "value": "#2c3e50"},
                                                        ],
                                                        value="white", clearable=False, style={"fontSize": "12px"}
                                                    ), width=12
                                                )
                                            ], className="mb-2"),
                                            html.Small("Zoom / Escala X:", className="text-uppercase text-muted fw-bold"),
                                            dcc.RangeSlider(
                                                id="x-range", min=-3.0, max=3.0, step=0.1, value=[-2.0, 2.0],
                                                marks={-3: "-3", 0: "0", 3: "3"}, tooltip={"placement": "bottom", "always_visible": False},
                                            ),
                                            html.Hr(className="my-1"),
                                            html.Small("Etiquetas:", className="text-uppercase text-muted fw-bold"),
                                            dbc.Checklist(
                                                id="annot-options",
                                                options=[
                                                    {"label": "Accesorios (Mar)", "value": "acc-markers"},
                                                    {"label": "Accesorios (Etq)", "value": "acc-labels"},
                                                    {"label": "Casing", "value": "casing-labels"},
                                                    {"label": "Tubing", "value": "tubing-labels"},
                                                ],
                                                value=["acc-markers", "acc-labels", "casing-labels", "tubing-labels"],
                                                switch=True, inline=True,
                                            ),
                                            html.Hr(className="my-1"),
                                            dbc.Row([
                                                dbc.Col([dbc.Label("Tipo"), dcc.Dropdown(id="annot-tipo", options=[{"label": "Texto", "value": "texto"}, {"label": "Línea", "value": "linea"}], value="texto", clearable=False)], md=4),
                                                dbc.Col([dbc.Label("Prof"), dbc.Input(id="annot-prof", type="number", placeholder="0", size="sm")], md=4),
                                                dbc.Col([dbc.Label("Texto"), dbc.Input(id="annot-texto", placeholder="Nota...", size="sm")], md=4),
                                            ], className="mt-2"),
                                            dbc.Button("Agregar Anotación", id="btn-agregar-annot", color="secondary", size="sm", className="mt-2 w-100"),
                                            html.Div(id="annot-status", className="text-muted small mt-1"),
                                            html.Div(
                                                dash_table.DataTable(
                                                    id="tabla-anotaciones",
                                                    columns=[{"name": "Tipo", "id": "tipo"}, {"name": "Prof", "id": "prof"}, {"name": "Txt", "id": "texto"}],
                                                    data=[], editable=True, row_deletable=True, style_as_list_view=True,
                                                    fixed_rows={'headers': True},
                                                    style_header={"backgroundColor": "#fff3cd", "fontWeight": "bold", "color": "black", "fontSize": 12},
                                                    style_cell={"fontSize": 12, "padding": "2px", "textAlign": "left", "color": "black", "fontFamily": "sans-serif"},
                                                ),
                                                className="mt-2 border-top"
                                            )
                                        ],
                                        className="p-2"
                                    ),
                                    className="mb-2 shadow-sm border-light bg-light"
                                ),
                                id="collapse-capas", is_open=False,
                            ),
                            dcc.Graph(
                                id="graph-esquematico",
                                figure=crear_figura_vacia(),
                                style={"height": "80vh", "width": "100%", "margin": "0"},
                                config={"toImageButtonOptions": {"format": "png", "filename": "EasySchec"}},
                                className="shadow-sm border bg-white"
                            ),
                        ],
                        width=4,
                    ),

                    # COL 2: TABS
                    dbc.Col(
                        [
                            html.Div([html.H4("Datos del pozo y completación", style={"color": "#1B4965", "marginBottom": 0})], className="mb-2"),
                            dbc.Card(
                                dbc.CardBody(
                                    [
                                        dcc.RadioItems(id="unidades-profundidad", options=[{"label": "m", "value": "m"}, {"label": "ft", "value": "ft"}], value="m", inline=True),
                                        html.Div(id="unidades-info"),
                                    ]
                                ),
                                style={"display": "none"},
                            ),
                            html.Div(
                                [
                                    dcc.Tabs(
                                        id="tabs-datos", value="tab-datos-pozo",
                                        parent_style={'backgroundColor': '#f0f2f5'},
                                        children=[
                                            dcc.Tab(label="Datos del pozo", value="tab-datos-pozo", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(label="Datos de Elevación", value="tab-elevacion", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(label="Casing / Liner", value="tab-casing", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(label="Tubing", value="tab-tubing", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(
                                                label="Intervenciones", value="tab-disparos",
                                                style={"color": "#1B4965", "fontWeight": "bold", "display": "flex", "justifyContent": "center", "alignItems": "center"},
                                                selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1", "display": "flex", "justifyContent": "center", "alignItems": "center"}
                                            ),
                                            dcc.Tab(label="Anulares / Fluidos", value="tab-anulares", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(label="Accesorios", value="tab-accesorios", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                        ],
                                    ),
                                    html.Div(id="tabs-content", style={"maxHeight": "85vh", "overflowY": "auto", "overflowX": "hidden", "paddingRight": "0.5rem", "paddingTop": "0.5rem"}),
                                ]
                            ),
                            html.Div(id="panel-warnings", className="mt-2"),
                            # Placeholders
                            html.Div(
                                [
                                    dbc.Input(id="proyecto-nombre", style={"display": "none"}),
                                    dcc.Dropdown(id="proyecto-archivo", style={"display": "none"}),
                                    html.Div(id="proyecto-status", style={"display": "none"}),
                                    dbc.Button("Guardar", id="btn-guardar-proyecto", style={"display": "none"}),
                                    dbc.Button("Borrador", id="btn-guardar-borrador", style={"display": "none"}),
                                    dbc.Input(id="input-doc-nombre", style={"display": "none"}),
                                    dbc.Input(id="input-doc-autor", style={"display": "none"}),
                                    dbc.Textarea(id="input-doc-notas", style={"display": "none"}),
                                    dbc.Button("Confirmar", id="btn-confirmar-guardar", style={"display": "none"}),
                                ],
                                style={"display": "none"},
                            ),
                        ],
                        width=4,
                    ),

                    # COL 3: VOLÚMENES
                    dbc.Col(
                        [
                            html.H4("Volúmenes y otros cálculos", style={"color": "#1B4965"}),
                            html.Div(id="volumenes-content", children=layout_panel_volumenes(), style={"maxHeight": "80vh", "overflowY": "auto", "paddingRight": "0.5rem"}),
                        ],
                        width=3,
                    ),
                ],
            ),
            
            # --- COMPONENTES DE EXPORTACIÓN ---
            dcc.Download(id="descarga-excel"),
            dcc.Download(id="descarga-json"),

            dbc.Modal(
                [
                    dbc.ModalHeader(dbc.ModalTitle("Exportar Datos")),
                    dbc.ModalBody(
                        [
                            html.P("Selecciona el formato de exportación:"),
                            dbc.Button("📊 Generar Reporte Excel (.xlsx)", id="btn-exportar-excel", color="success", className="w-100 mb-2"),
                            dbc.Button("💾 Descargar Respaldo (.json)", id="btn-exportar-json", color="info", className="w-100"),
                        ]
                    ),
                    dbc.ModalFooter(
                        dbc.Button("Cerrar", id="btn-cerrar-exportar", className="ms-auto", n_clicks=0)
                    ),
                ],
                id="modal-exportar",
                is_open=False,
            ),
        ],
        fluid=True,
    )

# =============================================================================
# 1. FUNCIÓN DE VOLÚMENES (Debe ir ANTES del layout principal)
# =============================================================================
def generar_resumen_ingenieria(casing_data, tubing_data, anulares_data, accesorios_data, unidades_data):
    """
    Calcula Zapatas, TOC, Volumen Tubing, Volumen sobre Packer y GAPs.
    CORRECCIÓN: Lógica robusta para detectar Tubing y calcular volumen anular.
    """
    unidad_prof = (unidades_data or {}).get("profundidad", "m")
    import re

    # --- Función auxiliar para limpiar claves ---
    def clean_key(s):
        if not s: return ""
        # Solo letras y números, minúsculas
        return re.sub(r'[^a-zA-Z0-9]', '', str(s).lower())

    # ---------------------------------------------------------
    # 0. PREPARAR DICCIONARIO DE GEOMETRÍA
    # ---------------------------------------------------------
    geo_map = {}
    
    # Mapear Casings
    for c in casing_data:
        nom = str(c.get("nominal", ""))
        tipo = str(c.get("tipo", "Casing"))
        try: 
            id_v = float(c.get("id_pulg", 0))
            od_v = float(c.get("od_pulg", 0))
        except: id_v, od_v = 0, 0
        
        info = {"id": id_v, "od": od_v, "es_tubing": False}
        # Guardamos múltiples claves para asegurar el match
        geo_map[clean_key(nom)] = info
        geo_map[clean_key(f"{tipo}{nom}")] = info
        geo_map[clean_key(f"{tipo} {nom}")] = info

    # Mapear Tubing
    for t in tubing_data:
        nom = str(t.get("nominal", ""))
        sarta = str(t.get("string", ""))
        try: 
            id_v = float(t.get("id_pulg", 0))
            od_v = float(t.get("od_pulg", 0))
        except: id_v, od_v = 0, 0
        
        info = {"id": id_v, "od": od_v, "es_tubing": True}
        geo_map[clean_key(nom)] = info
        geo_map[clean_key(f"tubing{nom}")] = info
        full = f"Tubing {nom} ({sarta})" if sarta else f"Tubing {nom}"
        geo_map[clean_key(full)] = info

    # ---------------------------------------------------------
    # 1. ZAPATAS
    # ---------------------------------------------------------
    items_zapatas = []
    for c in casing_data:
        if str(c.get("bottom_type", "shoe")) == "shoe":
            try:
                depth = float(c.get("bottom", 0))
                nom = c.get("nominal", "")
                tipo = c.get("tipo", "Casing")
                items_zapatas.append(html.Li(f"{tipo} {nom} @ {depth:,.0f} {unidad_prof}"))
            except: pass
    
    col_izq = []
    if items_zapatas:
        col_izq.append(html.Strong("📍 Profundidad de Zapatas:"))
        col_izq.append(html.Ul(items_zapatas, style={"marginBottom": "5px", "paddingLeft": "1.2rem"}))

    # ---------------------------------------------------------
    # 2. TOCs
    # ---------------------------------------------------------
    items_tocs = []
    an_ord = sorted(anulares_data, key=lambda x: float(x.get("top", 0)))
    for r in an_ord:
        if "cemento" in str(r.get("fluido", "")).lower():
            try:
                top = float(r.get("top", 0))
                nom = r.get("nombre", "Anular")
                items_tocs.append(html.Li(f"{nom}: {top:,.0f} {unidad_prof}"))
            except: pass
    
    col_der = []
    if items_tocs:
        col_der.append(html.Strong("🏗️ Cimas (TOC):"))
        col_der.append(html.Ul(items_tocs, style={"marginBottom": "5px", "paddingLeft": "1.2rem"}))

    # ---------------------------------------------------------
    # 3. VOLÚMENES
    # ---------------------------------------------------------
    
    # A) Vol. Tubing
    vol_tubing_bbl = 0.0
    for t in tubing_data:
        try:
            id_pulg = float(t.get("id_pulg", 0))
            largo = float(t.get("bottom", 0)) - float(t.get("top", 0))
            if unidad_prof == "ft": largo *= 0.3048
            if id_pulg > 0 and largo > 0:
                cap_m3 = (pi * ((id_pulg * 0.0254)/2)**2) * largo
                vol_tubing_bbl += cap_m3 * 6.28981
        except: pass
    vol_tubing_m3 = vol_tubing_bbl / 6.28981

    # B) Vol. Anular sobre Packer (CORREGIDO)
    packer_depth_m = 0.0
    hay_packer = False
    for acc in accesorios_data:
        txt = (str(acc.get("tipo", "")) + str(acc.get("nombre", ""))).lower()
        if "pack" in txt or "empacador" in txt:
            try:
                d_val = float(acc.get("prof_m", 0))
                d_m = d_val * 0.3048 if unidad_prof == "ft" else d_val
                if d_m > packer_depth_m: packer_depth_m = d_m; hay_packer = True
            except: pass
    
    vol_sobre_packer_bbl = 0.0
    
    if hay_packer:
        for r in anulares_data:
            try:
                inner_raw = str(r.get("inner_string", ""))
                k_inner = clean_key(inner_raw)
                
                # VERIFICACIÓN DE TUBING (Doble chequeo)
                props_in = geo_map.get(k_inner)
                es_tubing = False
                
                if props_in and props_in.get("es_tubing"):
                    es_tubing = True
                elif "tubing" in inner_raw.lower():
                    es_tubing = True
                
                if not es_tubing: continue

                # Coordenadas
                top_val, bot_val = float(r.get("top", 0)), float(r.get("bottom", 0))
                top_m = top_val * 0.3048 if unidad_prof == "ft" else top_val
                bot_m = bot_val * 0.3048 if unidad_prof == "ft" else bot_val

                # Intersección
                inicio = max(top_m, 0)
                fin = min(bot_m, packer_depth_m)
                
                if fin > inicio:
                    len_eff_m = fin - inicio
                    
                    # 1. Usar área guardada si existe
                    area_m2 = float(r.get("area_m2", 0))
                    
                    # 2. Si no, calcularla con geometría
                    if area_m2 <= 0:
                        outer_raw = str(r.get("outer_string", ""))
                        k_outer = clean_key(outer_raw)
                        props_out = geo_map.get(k_outer)
                        
                        id_out = props_out["id"] if props_out else 0
                        
                        # Si props_in falló antes pero sabemos que es tubing por nombre,
                        # buscamos su OD de otra forma (o estimamos)
                        od_in = props_in["od"] if props_in else 0
                        
                        # Fallback agujero
                        if id_out <= 0 and "agujero" in outer_raw.lower(): 
                            id_out = od_in + 2.0

                        if id_out > od_in > 0:
                            r_out = (id_out * 0.0254) / 2.0
                            r_in = (od_in * 0.0254) / 2.0
                            area_m2 = pi * (r_out**2 - r_in**2)
                    
                    if area_m2 > 0:
                        vol_sobre_packer_bbl += (area_m2 * len_eff_m * 6.28981)

            except Exception: continue

    vol_packer_m3 = vol_sobre_packer_bbl / 6.28981

    col_der.append(html.Div([html.Strong("💧 Vol. Tubing: "), html.Span(f"{vol_tubing_bbl:,.1f} bbl ({vol_tubing_m3:,.1f} m³)")]))
    col_der.append(html.Div([html.Strong("🔄 Anular (a Packer): "), html.Span(f"{vol_sobre_packer_bbl:,.1f} bbl ({vol_packer_m3:,.1f} m³)")]))

    layout_reporte = dbc.Row([
        dbc.Col(col_izq, width=6, style={"borderRight": "1px solid #eee"}),
        dbc.Col(col_der, width=6),
    ], className="g-2")

    # ---------------------------------------------------------
    # 4. TABLA DE GAPs
    # ---------------------------------------------------------
    filas_gap = []
    anulares_vistos = set()

    for r in anulares_data:
        try:
            out_raw = str(r.get("outer_string", ""))
            inn_raw = str(r.get("inner_string", ""))
            
            k_out = clean_key(out_raw)
            k_inn = clean_key(inn_raw)
            
            if (k_out, k_inn) in anulares_vistos: continue
            
            data_out = geo_map.get(k_out)
            data_inn = geo_map.get(k_inn)
            
            # ID Outer
            id_outer = 0
            if "agujero" in out_raw.lower():
                try:
                    area_m2 = float(r.get("area_m2", 0))
                    # Necesitamos el OD inner para despejar el ID del agujero
                    od_temp = data_inn["od"] if data_inn else 0
                    if area_m2 > 0 and od_temp > 0:
                        r_in_m = (od_temp * 0.0254) / 2.0
                        r_out_m = ( (area_m2 / pi) + (r_in_m**2) )**0.5
                        id_outer = (r_out_m * 2) / 0.0254
                except: pass
            else:
                id_outer = data_out.get("id", 0) if data_out else 0
            
            # OD Inner
            od_inner = data_inn.get("od", 0) if data_inn else 0
            
            if id_outer > 0 and od_inner > 0:
                gap_in = (id_outer - od_inner) / 2.0
                if gap_in > 50: continue 

                if gap_in >= 0.50: status = "OK"
                elif gap_in >= 0.30: status = "AJUSTADO"
                else: status = "CRITICO"
                
                filas_gap.append({
                    "anular": f"{out_raw} / {inn_raw}",
                    "id_od": f'{id_outer:.3f}" / {od_inner:.3f}"',
                    "gap": f'{gap_in:.2f}"',
                    "status": status
                })
                anulares_vistos.add((k_out, k_inn))
        except: continue

    layout_gaps = None
    if filas_gap:
        layout_gaps = dash_table.DataTable(
            columns=[
                {"name": "Anular", "id": "anular"},
                {"name": "ID / OD", "id": "id_od"},
                {"name": "Gap", "id": "gap"},
                {"name": "Status", "id": "status"},
            ],
            data=filas_gap,
            editable=False,
            fixed_rows={'headers': True},
            style_table={"overflowX": "auto", "maxHeight": "30vh", "minWidth": "100%"},
            style_cell={"textAlign": "left", "padding": "5px", "fontSize": 11, "color": "black", "fontFamily": "sans-serif"},
            style_header={"backgroundColor": "#fff3cd", "fontWeight": "bold", "color": "black", "fontSize": 11},
            style_data_conditional=[
                {'if': {'filter_query': '{status} = "OK"', 'column_id': 'status'}, 'backgroundColor': '#d4edda', 'color': '#155724', 'fontWeight': 'bold'},
                {'if': {'filter_query': '{status} = "AJUSTADO"', 'column_id': 'status'}, 'backgroundColor': '#fff3cd', 'color': '#856404', 'fontWeight': 'bold'},
                {'if': {'filter_query': '{status} = "CRITICO"', 'column_id': 'status'}, 'backgroundColor': '#f8d7da', 'color': '#721c24', 'fontWeight': 'bold'},
            ]
        )
    else:
        layout_gaps = html.Div("No hay datos suficientes para calcular GAPs.", className="text-muted text-center small p-2")

    return layout_reporte, layout_gaps


# =============================================================================
# 2. LAYOUT PRINCIPAL (Usa la función anterior)
# =============================================================================
def layout_principal():
    # Definir ruta segura por si la variable global no existe
    ruta_proyectos = PROJECTS_DIR if 'PROJECTS_DIR' in globals() else "./proyectos"

    return dbc.Container(
        style={
            "padding": "0.5rem 0.75rem", 
            "backgroundColor": "#f0f2f5",
            "minHeight": "100vh"
        },
        
        children=[
            # 1. STORES (Memoria del navegador)
            dcc.Store(id="store-datos-pozo", data={}),
            dcc.Store(id="store-casing", data=[]),
            dcc.Store(id="store-tubing", data=[]),
            dcc.Store(id="store-anulares", data=[]),
            dcc.Store(id="store-accesorios", data=[]),
            dcc.Store(id="store-unidades", data={"profundidad": "m"}),
            dcc.Store(id="store-warnings", data=[]),
            dcc.Store(id="store-anotaciones", data=[]),
            dcc.Store(id="store-documento", data={"filename": None, "nombre": None}),
            dcc.Store(id="store-disparos", data=[]), # Ya corregido a lista vacía
            dcc.Store(id="store-elevacion", data={}),

            # 2. ENCABEZADO
            dbc.Card(
                dbc.CardBody(
                    dbc.Row(
                        [
                            dbc.Col(
                                html.Div(
                                    [
                                        html.Span("EasySchec", style={"fontSize": "24px", "fontWeight": "800", "color": "#1B4965", "letterSpacing": "-0.5px"}),
                                        html.Span("v1.0", className="badge bg-light text-secondary ms-2 border", style={"fontSize": "10px", "verticalAlign": "middle"}),
                                    ],
                                    className="d-flex align-items-center"
                                ),
                                width="auto", className="me-4"
                            ),
                            dbc.Col(
                                dbc.ButtonGroup(
                                    [
                                        dbc.Button(["📄 Nuevo"], id="doc-menu-nuevo", color="primary", n_clicks=0, className="border-end border-light"),
                                        dbc.Button(["📂 Abrir"], id="doc-menu-abrir", color="primary", n_clicks=0, className="border-end border-light"),
                                        dbc.Button(["💾 Guardar"], id="doc-menu-guardar", color="primary", n_clicks=0),
                                        dbc.DropdownMenu(
                                            [
                                                dbc.DropdownMenuItem("Guardar como...", id="doc-menu-guardar-como"),
                                                dbc.DropdownMenuItem(divider=True),
                                                dbc.DropdownMenuItem("Exportar / Descargar...", id="doc-menu-exportar"),
                                            ],
                                            label="▼", color="primary", caret=False,
                                        ),
                                    ],
                                    size="sm", className="shadow-sm"
                                ),
                                width="auto", className="d-flex align-items-center"
                            ),
                            dbc.Col(
                                html.Div(
                                    [
                                        html.Span(id="document-status", className="small text-muted me-3 text-end", style={"fontSize": "0.8rem", "fontStyle": "italic"}),
                                        html.Div(
                                            [
                                                dbc.Label("Autosave", html_for="autosave-toggle", className="small text-muted me-2 mb-0"),
                                                dbc.Checklist(id="autosave-toggle", options=[{"label": "", "value": "on"}], value=[], switch=True, inline=True),
                                            ],
                                            className="d-flex align-items-center border rounded-pill px-3 py-1 bg-light"
                                        ),
                                        dcc.Interval(id="autosave-interval", interval=5*60*1000, n_intervals=0, disabled=True),
                                    ],
                                    className="d-flex justify-content-end align-items-center w-100"
                                ),
                                width=True,
                            ),
                        ],
                        align="center", className="g-0"
                    )
                ),
                className="mb-3 shadow-sm border-0", style={"backgroundColor": "#ffffff"}
            ),

            # Paneles ocultos
            html.Div(
                id="panel-abrir-doc",
                children=dbc.Card(
                    [
                        dbc.CardHeader("📂 Cargar proyecto desde tu PC", className="fw-bold small bg-light"),
                        dbc.CardBody(
                            [
                                html.Small("Sube el archivo .json que descargaste previamente:", className="text-muted d-block mb-2"),
                                
                                # --- COMPONENTE DE SUBIDA (UPLOAD) ---
                                dcc.Upload(
                                    id='upload-proyecto',
                                    children=dbc.Button("Seleccionar Archivo JSON", color="dark", outline=True, className="w-100"),
                                    multiple=False, # Solo un archivo a la vez
                                    style={
                                        'width': '100%',
                                        'borderWidth': '1px',
                                        'borderStyle': 'dashed',
                                        'borderRadius': '5px',
                                        'textAlign': 'center',
                                    },
                                ),
                                # -------------------------------------
                            ]
                        ),
                    ],
                    className="mb-2 shadow"
                ),
                style={"display": "none"},
            ),
            html.Div(id="panel-guardar-doc"),

            # CONTENIDO PRINCIPAL
            dbc.Row(
                [
                    # COL 1: ESQUEMÁTICO
                    dbc.Col(
                        [
                            html.Div(
                                [
                                    html.H5("Esquemático", className="text-primary m-0", style={"fontWeight": "700"}),
                                    dbc.Button("⚙ Configurar Visualización", id="btn-toggle-capas", color="light", size="sm", className="border text-muted"),
                                ],
                                className="d-flex justify-content-between align-items-center mb-2"
                            ),
                            dbc.Collapse(
                                dbc.Card(
                                    dbc.CardBody(
                                        [
                                            html.Small("Capas:", className="text-uppercase text-muted fw-bold"),
                                            dbc.Checklist(
                                                id="layers-checklist",
                                                options=[
                                                    {"label": "Casing", "value": "casing"},
                                                    {"label": "Tubing", "value": "tubing"},
                                                    {"label": "Accesorios", "value": "accesorios"},
                                                    {"label": "Fluidos", "value": "anulares"},
                                                ],
                                                value=["casing", "tubing", "accesorios", "anulares"],
                                                switch=True, inline=True, className="mb-2"
                                            ),
                                            html.Hr(className="my-1"),
                                            dbc.Row([
                                                dbc.Col(html.Small("Color de Fondo:", className="text-uppercase text-muted fw-bold"), width=12),
                                                dbc.Col(
                                                    dcc.Dropdown(
                                                        id="bg-color-selector",
                                                        options=[
                                                            {"label": "Blanco (Estándar)", "value": "white"},
                                                            {"label": "Azul Cielo (Claro)", "value": "#E0F7FA"},
                                                            {"label": "Gris Suave", "value": "#f8f9fa"},
                                                            {"label": "Papel Antiguo", "value": "#faf0e6"},
                                                            {"label": "Oscuro (Blueprint)", "value": "#2c3e50"},
                                                        ],
                                                        value="white", clearable=False, style={"fontSize": "12px"}
                                                    ), width=12
                                                )
                                            ], className="mb-2"),
                                            html.Small("Zoom / Escala X:", className="text-uppercase text-muted fw-bold"),
                                            dcc.RangeSlider(
                                                id="x-range", min=-3.0, max=3.0, step=0.1, value=[-2.0, 2.0],
                                                marks={-3: "-3", 0: "0", 3: "3"}, tooltip={"placement": "bottom", "always_visible": False},
                                            ),
                                            html.Hr(className="my-1"),
                                            html.Small("Etiquetas:", className="text-uppercase text-muted fw-bold"),
                                            dbc.Checklist(
                                                id="annot-options",
                                                options=[
                                                    {"label": "Accesorios (Mar)", "value": "acc-markers"},
                                                    {"label": "Accesorios (Etq)", "value": "acc-labels"},
                                                    {"label": "Casing", "value": "casing-labels"},
                                                    {"label": "Tubing", "value": "tubing-labels"},
                                                ],
                                                value=["acc-markers", "acc-labels", "casing-labels", "tubing-labels"],
                                                switch=True, inline=True,
                                            ),
                                            html.Hr(className="my-1"),
                                            dbc.Row([
                                                dbc.Col([dbc.Label("Tipo"), dcc.Dropdown(id="annot-tipo", options=[{"label": "Texto", "value": "texto"}, {"label": "Línea", "value": "linea"}], value="texto", clearable=False)], md=4),
                                                dbc.Col([dbc.Label("Prof"), dbc.Input(id="annot-prof", type="number", placeholder="0", size="sm")], md=4),
                                                dbc.Col([dbc.Label("Texto"), dbc.Input(id="annot-texto", placeholder="Nota...", size="sm")], md=4),
                                            ], className="mt-2"),
                                            dbc.Button("Agregar Anotación", id="btn-agregar-annot", color="secondary", size="sm", className="mt-2 w-100"),
                                            html.Div(id="annot-status", className="text-muted small mt-1"),
                                            html.Div(
                                                dash_table.DataTable(
                                                    id="tabla-anotaciones",
                                                    columns=[{"name": "Tipo", "id": "tipo"}, {"name": "Prof", "id": "prof"}, {"name": "Txt", "id": "texto"}],
                                                    data=[], editable=True, row_deletable=True, style_as_list_view=True,
                                                    fixed_rows={'headers': True},
                                                    style_header={"backgroundColor": "#fff3cd", "fontWeight": "bold", "color": "black", "fontSize": 12},
                                                    style_cell={"fontSize": 12, "padding": "2px", "textAlign": "left", "color": "black", "fontFamily": "sans-serif"},
                                                ),
                                                className="mt-2 border-top"
                                            )
                                        ],
                                        className="p-2"
                                    ),
                                    className="mb-2 shadow-sm border-light bg-light"
                                ),
                                id="collapse-capas", is_open=False,
                            ),
                            dcc.Graph(
                                id="graph-esquematico",
                                figure=crear_figura_vacia(),
                                style={"height": "80vh", "width": "100%", "margin": "0"},
                                config={"toImageButtonOptions": {"format": "png", "filename": "EasySchec"}},
                                className="shadow-sm border bg-white"
                            ),
                        ],
                        width=4,
                    ),

                    # COL 2: TABS
                    dbc.Col(
                        [
                            html.Div([html.H4("Datos del pozo y completación", style={"color": "#1B4965", "marginBottom": 0})], className="mb-2"),
                            dbc.Card(
                                dbc.CardBody(
                                    [
                                        dcc.RadioItems(id="unidades-profundidad", options=[{"label": "m", "value": "m"}, {"label": "ft", "value": "ft"}], value="m", inline=True),
                                        html.Div(id="unidades-info"),
                                    ]
                                ),
                                style={"display": "none"},
                            ),
                            html.Div(
                                [
                                    dcc.Tabs(
                                        id="tabs-datos", value="tab-datos-pozo",
                                        parent_style={'backgroundColor': '#f0f2f5'},
                                        children=[
                                            dcc.Tab(label="Datos del pozo", value="tab-datos-pozo", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(label="Datos de Elevación", value="tab-elevacion", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(label="Casing / Liner", value="tab-casing", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(label="Tubing", value="tab-tubing", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(
                                                label="Intervenciones", value="tab-disparos",
                                                style={"color": "#1B4965", "fontWeight": "bold", "display": "flex", "justifyContent": "center", "alignItems": "center"},
                                                selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1", "display": "flex", "justifyContent": "center", "alignItems": "center"}
                                            ),
                                            dcc.Tab(label="Anulares / Fluidos", value="tab-anulares", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                            dcc.Tab(label="Accesorios", value="tab-accesorios", style={"color": "#1B4965", "fontWeight": "bold"}, selected_style={"backgroundColor": "#1B4965", "color": "white", "fontWeight": "bold", "borderTop": "3px solid #1985A1"}),
                                        ],
                                    ),
                                    html.Div(id="tabs-content", style={"maxHeight": "85vh", "overflowY": "auto", "overflowX": "hidden", "paddingRight": "0.5rem", "paddingTop": "0.5rem"}),
                                ]
                            ),
                            html.Div(id="panel-warnings", className="mt-2"),
                            # Placeholders
                            html.Div(
                                [
                                    dbc.Input(id="proyecto-nombre", style={"display": "none"}),
                                    dcc.Dropdown(id="proyecto-archivo", style={"display": "none"}),
                                    html.Div(id="proyecto-status", style={"display": "none"}),
                                    dbc.Button("Guardar", id="btn-guardar-proyecto", style={"display": "none"}),
                                    dbc.Button("Borrador", id="btn-guardar-borrador", style={"display": "none"}),
                                    dbc.Input(id="input-doc-nombre", style={"display": "none"}),
                                    dbc.Input(id="input-doc-autor", style={"display": "none"}),
                                    dbc.Textarea(id="input-doc-notas", style={"display": "none"}),
                                    dbc.Button("Confirmar", id="btn-confirmar-guardar", style={"display": "none"}),
                                ],
                                style={"display": "none"},
                            ),
                        ],
                        width=4,
                    ),

                    # COL 3: VOLÚMENES
                    dbc.Col(
                        [
                            html.H4("Volúmenes y otros cálculos", style={"color": "#1B4965"}),
                            html.Div(id="volumenes-content", children=layout_panel_volumenes(), style={"maxHeight": "80vh", "overflowY": "auto", "paddingRight": "0.5rem"}),
                        ],
                        width=3,
                    ),
                ],
            ),
            
            # --- COMPONENTES DE EXPORTACIÓN ---
            dcc.Download(id="descarga-excel"),
            
            # --- NUEVO COMPONENTE PARA DESCARGA JSON ---
            dcc.Download(id="descarga-json"),
            # -------------------------------------------

            dbc.Modal(
                [
                    dbc.ModalHeader(dbc.ModalTitle("Exportar Datos")),
                    dbc.ModalBody(
                        [
                            html.P("Selecciona el formato de exportación:"),
                            dbc.Button("📊 Generar Reporte Excel (.xlsx)", id="btn-exportar-excel", color="success", className="w-100 mb-2"),
                            # --- NUEVO BOTÓN ---
                            dbc.Button("💾 Descargar Respaldo (.json)", id="btn-exportar-json", color="info", className="w-100"),
                            # -------------------
                        ]
                    ),
                    dbc.ModalFooter(
                        dbc.Button("Cerrar", id="btn-cerrar-exportar", className="ms-auto", n_clicks=0)
                    ),
                ],
                id="modal-exportar",
                is_open=False,
            ),
        ],
        fluid=True,
    )
# ==========================================================
# SECCIÓN 3 · Layout dinámico (tabs, capas, unidades)
# ==========================================================

# ------------------- Layout de cada tab -------------------

def layout_tab_datos_pozo():
    """Tarjeta con los datos básicos del pozo, coordenadas y equipos."""
    return dbc.Card(
        [
            dbc.CardHeader("Datos Generales del Pozo", className="fw-bold bg-light"),
            dbc.CardBody(
                [
                    # FILA 1: Identificación
                    dbc.Row(
                        [
                            dbc.Col([dbc.Label("Nombre del pozo"), dbc.Input(id="pozo-nombre", placeholder="Ej. BACAB-308", size="sm")], md=6),
                            dbc.Col([dbc.Label("Campo"), dbc.Input(id="pozo-campo", placeholder="Ej. BACAB", size="sm")], md=6),
                        ],
                        className="mb-2",
                    ),
                    # FILA 2: Bloque / Operador
                    dbc.Row(
                        [
                            dbc.Col([dbc.Label("Bloque / Activo"), dbc.Input(id="pozo-bloque", placeholder="Ej. Litoral Tabasco", size="sm")], md=6),
                            dbc.Col([dbc.Label("Operador"), dbc.Input(id="pozo-operador", placeholder="Ej. PEMEX", size="sm")], md=6),
                        ],
                        className="mb-2",
                    ),
                    # FILA 3: Ubicación
                    dbc.Row(
                        [
                            dbc.Col([dbc.Label("Ubicación / Plataforma"), dbc.Input(id="pozo-ubicacion", placeholder="Ej. Plataforma A", size="sm")], md=12),
                        ],
                        className="mb-2",
                    ),
                    
                    # --- NUEVA SECCIÓN: COORDENADAS ---
                    html.Hr(className="my-2"),
                    html.Small("Ubicación del Conductor (UTM):", className="text-muted fw-bold"),
                    dbc.Row(
                        [
                            dbc.Col([dbc.Label("Coordenada X"), dbc.Input(id="pozo-utm-x", placeholder="Easting (m)", size="sm")], md=6),
                            dbc.Col([dbc.Label("Coordenada Y"), dbc.Input(id="pozo-utm-y", placeholder="Northing (m)", size="sm")], md=6),
                        ],
                        className="mb-2",
                    ),
                    # ----------------------------------

                    # --- NUEVA SECCIÓN: EQUIPOS DE SUPERFICIE ---
                    html.Small("Equipos de Superficie:", className="text-muted fw-bold"),
                    dbc.Row(
                        [
                            dbc.Col([dbc.Label("Cabezales"), dbc.Input(id="pozo-cabezales", placeholder="Ej. 18-3/4\" 10K", size="sm")], md=6),
                            dbc.Col([dbc.Label("Árbol de Válvulas (MAV)"), dbc.Input(id="pozo-mav", placeholder="Ej. MAV Vertical 5K", size="sm")], md=6),
                        ],
                        className="mb-2",
                    ),
                    # --------------------------------------------

                    html.Hr(className="my-2"),

                    # FILA FINAL: Taladro y Profundidad
                    dbc.Row(
                        [
                            dbc.Col([dbc.Label("Taladro / Equipo"), dbc.Input(id="pozo-taladro", placeholder="Ej. Equipo 101", size="sm")], md=6),
                            dbc.Col(
                                [
                                    dbc.Label("Profundidad Total (Planeada)"),
                                    dbc.Input(id="pozo-profundidad-planeada", type="number", placeholder="MD", size="sm"),
                                    html.Small("Unidad según selector global.", className="text-muted"),
                                ],
                                md=6,
                            ),
                        ],
                        className="mb-3",
                    ),
                    
                    # Botón Actualizar
                    dbc.Row([dbc.Col(dbc.Button("Actualizar Datos", id="btn-aplicar-datos-pozo", color="primary", size="sm", className="w-100"), md=12)]),
                    html.Div(id="datos-pozo-status", className="text-muted small mt-2 text-center"),
                ]
            ),
        ],
        className="mt-2 shadow-sm", 
    )

def layout_tab_elevacion(data_elevacion=None):
    if data_elevacion is None: data_elevacion = {}
    
    # Recuperar valores guardados o defaults
    tipo_pozo = data_elevacion.get("tipo_pozo", "marino") # 'marino' o 'terrestre'
    
    # Valores Marino
    val_emr_lm = data_elevacion.get("emr_lm")
    val_emr_nm = data_elevacion.get("emr_nm")
    val_emr_yugos_m = data_elevacion.get("emr_yugos_m")
    val_ta = data_elevacion.get("ta")
    
    # Valores Terrestre
    val_emr_suelo = data_elevacion.get("emr_suelo")
    val_emr_yugos_t = data_elevacion.get("emr_yugos_t")
    val_emr_contra = data_elevacion.get("emr_contra")

    return dbc.Container(
        [
            dbc.Card(
                [
                    dbc.CardHeader("Configuración de Referencias y Elevaciones", className="fw-bold bg-light"),
                    dbc.CardBody(
                        [
                            # 1. Selector de Tipo de Pozo
                            dbc.Row(
                                [
                                    dbc.Col(html.Label("Tipo de Pozo:", className="fw-bold"), width="auto"),
                                    dbc.Col(
                                        dbc.RadioItems(
                                            id="radio-tipo-pozo",
                                            options=[
                                                {"label": "Marino (Cabezal Seco)", "value": "marino"},
                                                {"label": "Terrestre", "value": "terrestre"},
                                            ],
                                            value=tipo_pozo,
                                            inline=True
                                        ),
                                        width=True
                                    ),
                                ],
                                className="mb-3 border-bottom pb-2"
                            ),
                            
                            # 2. SECCIÓN MARINA
                            html.Div(
                                id="seccion-marina",
                                children=[
                                    html.H6("Referencias Marinas", className="text-primary mb-3"),
                                    dbc.Row([
                                        dbc.Col([
                                            dbc.Label("EMR - Lecho Marino (LM)"),
                                            dbc.Input(id="input-emr-lm", type="number", placeholder="m", value=val_emr_lm)
                                        ], md=3),
                                        dbc.Col([
                                            dbc.Label("EMR - Nivel del Mar (NM)"),
                                            dbc.Input(id="input-emr-nm", type="number", placeholder="m", value=val_emr_nm)
                                        ], md=3),
                                        dbc.Col([
                                            dbc.Label("EMR - Yugos"),
                                            dbc.Input(id="input-emr-yugos-m", type="number", placeholder="m", value=val_emr_yugos_m)
                                        ], md=3),
                                        dbc.Col([
                                            dbc.Label("Tirante de Agua (TA)"),
                                            dbc.Input(id="input-ta", type="number", placeholder="m", value=val_ta)
                                        ], md=3),
                                    ], className="mb-3")
                                ],
                                style={"display": "block" if tipo_pozo == "marino" else "none"}
                            ),

                            # 3. SECCIÓN TERRESTRE
                            html.Div(
                                id="seccion-terrestre",
                                children=[
                                    html.H6("Referencias Terrestres", className="text-success mb-3"),
                                    dbc.Row([
                                        dbc.Col([
                                            dbc.Label("EMR - Suelo Natural"),
                                            dbc.Input(id="input-emr-suelo", type="number", placeholder="m", value=val_emr_suelo)
                                        ], md=4),
                                        dbc.Col([
                                            dbc.Label("EMR - Yugos"),
                                            dbc.Input(id="input-emr-yugos-t", type="number", placeholder="m", value=val_emr_yugos_t)
                                        ], md=4),
                                        dbc.Col([
                                            dbc.Label("EMR - Contrapozo"),
                                            dbc.Input(id="input-emr-contra", type="number", placeholder="m", value=val_emr_contra)
                                        ], md=4),
                                    ], className="mb-3")
                                ],
                                style={"display": "block" if tipo_pozo == "terrestre" else "none"}
                            ),
                            
                            # Botón Guardar
                            html.Hr(),
                            dbc.Button("Guardar Elevaciones", id="btn-guardar-elevacion", color="primary", className="w-100")
                        ]
                    )
                ],
                className="mt-2 shadow-sm"
            ),
            html.Div(id="elevacion-status", className="text-muted mt-2 small")
        ],
        fluid=True, className="p-0"
    )

def layout_tab_casing(data_casing=None):
    data_casing = data_casing or []

    # Opciones de nominal
    opciones_nominal = [{"label": str(s), "value": str(s)} for s in CASING_NOMINALES]
    opciones_nominal.append({"label": "Personalizado", "value": "custom"})
    
    opciones_tipo = [
        {"label": "Casing", "value": "Casing"},
        {"label": "Liner", "value": "Liner"},
        {"label": "Casing ranurado", "value": "Casing ranurado"},
        {"label": "Liner ranurado", "value": "Liner ranurado"},
        {"label": "Agujero descubierto", "value": "Agujero descubierto"},
    ]

    return html.Div(
        [
            # ---- 1. Tarjeta de captura rápida (Formulario) ----
            dbc.Card(
                [
                    dbc.CardHeader("Agregar tramo de Casing / Liner", className="fw-bold bg-light"),
                    dbc.CardBody(
                        [
                            # FILA 1
                            dbc.Row(
                                [
                                    dbc.Col([dbc.Label("Tipo"), dcc.Dropdown(id="casing-tipo", options=opciones_tipo, value="Casing", clearable=False)], md=2),
                                    dbc.Col([dbc.Label("Nominal"), dcc.Dropdown(id="casing-nominal", options=opciones_nominal, placeholder="Selec.")], md=3),
                                    dbc.Col([dbc.Label("Peso (lb/ft)"), dcc.Dropdown(id="casing-peso", options=[], placeholder="Peso", clearable=False)], md=2),
                                    dbc.Col([dbc.Label("Grado"), dcc.Dropdown(id="casing-metalurgia", options=[{"label": m, "value": m} for m in METALURGIAS_UNICAS], placeholder="Selec.")], md=2),
                                    dbc.Col([dbc.Label("Conexión"), dcc.Dropdown(id="casing-rosca", options=[{"label": r, "value": r} for r in ROSCAS_UNICAS], placeholder="Selec.")], md=3),
                                ],
                                className="mb-2",
                            ),
                            # FILA 2
                            dbc.Row(
                                [
                                    dbc.Col([dbc.Label("OD (\")"), dbc.Input(id="casing-od", type="number", step="any")], md=2),
                                    dbc.Col([dbc.Label("ID (\")"), dbc.Input(id="casing-id", type="number", step="any")], md=2),
                                    dbc.Col([dbc.Label("Bit (\")"), dbc.Input(id="casing-hole", type="number", step="any", placeholder="Auto")], md=2),
                                    dbc.Col([dbc.Label("Top (m)"), dbc.Input(id="casing-top", type="number", step="any", value=0)], md=2),
                                    dbc.Col([dbc.Label("Bottom (m)"), dbc.Input(id="casing-bottom", type="number", step="any")], md=2),
                                ],
                                className="mb-2",
                            ),
                            # FILA 3
                            dbc.Row(
                                [
                                     dbc.Col([dbc.Label("Offset Etiqueta"), dbc.Input(id="casing-label-offset", type="number", step="any", value=0, placeholder="+/-")], md=2),
                                     dbc.Col([
                                         dbc.Label("Terminación"), 
                                         dcc.Dropdown(
                                             id="casing-bottom-type",
                                             options=[{"label": "Zapata", "value": "shoe"}, {"label": "Espiga", "value": "tieback"}],
                                             value="shoe",
                                             clearable=False
                                         )
                                     ], md=3),
                                     dbc.Col([dbc.Label("Acción", className="invisible"), dbc.Button("Agregar Tramo", id="btn-agregar-casing", color="primary", className="w-100")], md=7),
                                ]
                            ),
                            html.Div(id="casing-status", className="text-success mt-2 small"),
                        ]
                    ),
                ],
                className="mb-3 shadow-sm",
            ),
            
            # ---- 2. Botón Combinar ----
            dbc.Row(
                [
                    dbc.Col(
                        dbc.Button(
                            "🔗 Combinar Seleccionados (Crear Sarta)", 
                            id="btn-combinar-casing", 
                            color="secondary", 
                            size="sm",
                            className="mb-2"
                        ),
                        width="auto"
                    ),
                    dbc.Col(
                        html.Small(
                            "Selecciona varios tramos y pulsa 'Combinar' para unirlos visualmente (misma zapata).",
                            className="text-muted ms-2"
                        ),
                        align="center"
                    )
                ],
                align="center"
            ),

            # ---- 3. Tabla de datos (ORGANIZADA) ----
            dbc.Card(
                [
                    dbc.CardBody(
                        dash_table.DataTable(
                            id="tabla-casing",
                            columns=[
                                {"name": ["General", "Tipo"], "id": "tipo", "presentation": "dropdown"},
                                {"name": ["General", "ID Sarta"], "id": "sarta_id", "editable": True},
                                {"name": ["General", "Nominal"], "id": "nominal", "presentation": "dropdown"},
                                {"name": ["Dimensiones", "OD"], "id": "od_pulg", "type": "numeric", "format": Format(precision=3)},
                                {"name": ["Dimensiones", "ID"], "id": "id_pulg", "type": "numeric", "format": Format(precision=3)},
                                {"name": ["Propiedades", "Peso"], "id": "peso_lbft", "type": "numeric"},
                                {"name": ["Propiedades", "Grado"], "id": "metalurgia"},
                                {"name": ["Propiedades", "Conex."], "id": "rosca"},
                                {"name": ["Dimensiones", "Bit"], "id": "hole_od_pulg", "type": "numeric", "format": Format(precision=3)},
                                {"name": ["Fondo", "Tipo"], "id": "bottom_type", "presentation": "dropdown"}, 
                                {"name": ["Profundidad", "Top"], "id": "top", "type": "numeric"},
                                {"name": ["Profundidad", "Bottom"], "id": "bottom", "type": "numeric"},
                                {"name": ["Visual", "Offset"], "id": "label_offset", "type": "numeric"},
                            ],
                            merge_duplicate_headers=True,
                            data=data_casing,
                            editable=True,
                            row_deletable=True,
                            row_selectable="multi", 
                            selected_rows=[],       
                            dropdown={
                                "tipo": {"options": [{"label": "Casing", "value": "Casing"}, {"label": "Liner", "value": "Liner"}, {"label": "Casing ranurado", "value": "Casing ranurado"}, {"label": "Liner ranurado", "value": "Liner ranurado"}, {"label": "Agujero descubierto", "value": "Agujero descubierto"}]},
                                "nominal": {"options": opciones_nominal},
                                "bottom_type": {"options": [{"label": "Zapata", "value": "shoe"}, {"label": "Espiga", "value": "tieback"}]}
                            },
                            
                            fixed_rows={'headers': True},
                            style_table={
                                "overflowX": "auto", 
                                "overflowY": "auto",
                                "maxHeight": "75vh",
                                "minWidth": "100%"
                            },
                            style_cell={"textAlign": "left", "padding": "5px", "fontSize": 12, "color": "black", "fontFamily": "sans-serif"},
                            
                            # --- CONTROL DE ANCHOS (Optimizado) ---
                            style_cell_conditional=[
                                {'if': {'column_id': 'tipo'}, 'width': '8%'},
                                {'if': {'column_id': 'sarta_id'}, 'width': '10%'},
                                {'if': {'column_id': 'nominal'}, 'width': '7%'},
                                {'if': {'column_id': 'od_pulg'}, 'width': '6%'},
                                {'if': {'column_id': 'id_pulg'}, 'width': '6%'},
                                {'if': {'column_id': 'peso_lbft'}, 'width': '6%'},
                                {'if': {'column_id': 'metalurgia'}, 'width': '7%'},
                                {'if': {'column_id': 'rosca'}, 'width': '7%'},
                                {'if': {'column_id': 'hole_od_pulg'}, 'width': '5%'},
                                {'if': {'column_id': 'bottom_type'}, 'width': '7%'},
                                {'if': {'column_id': 'top'}, 'width': '6%'},
                                {'if': {'column_id': 'bottom'}, 'width': '6%'},
                                {'if': {'column_id': 'label_offset'}, 'width': '6%'},
                            ],
                            
                            style_header={
                                "backgroundColor": "#fff3cd", 
                                "fontWeight": "bold", 
                                "color": "black", 
                                "fontSize": 12,
                                "textAlign": "center",
                                "border": "1px solid #dee2e6"
                            },
                        ),
                        className="p-0"
                    )
                ],
                className="mt-1 shadow-sm"
            ),
        ]
    )   


def layout_tab_tubing(data_tubing=None):
    # Variables fallback
    try:
        ops_met = [{"label": m, "value": m} for m in METALURGIAS_UNICAS]
        ops_rosca = [{"label": r, "value": r} for r in ROSCAS_UNICAS]
    except NameError:
        ops_met, ops_rosca = [], []

    # 1. Panel de Control (Formulario)
    control_panel = dbc.Card(
        [
            dbc.CardHeader("Agregar Tubería de Producción", className="fw-bold bg-light"),
            dbc.CardBody(
                [
                    dbc.Row(
                        [
                            dbc.Col([
                                dbc.Label("Tipo"), 
                                dcc.Dropdown(
                                    id="tubing-tipo", 
                                    options=[
                                        {"label": "Tubería (Ciega)", "value": "tubing"}, 
                                        {"label": "Cedazo / Malla (Screen)", "value": "screen"},
                                        {"label": "Tubería Ranurada", "value": "slotted"}
                                    ], 
                                    value="tubing", 
                                    clearable=False
                                )
                            ], md=3),
                            
                            dbc.Col([dbc.Label("Sarta"), dcc.Dropdown(id="tubing-string", options=[{"label": "Primaria", "value": "Primaria"}, {"label": "Secundaria", "value": "Secundaria"}], value="Primaria", clearable=False)], md=2),
                            dbc.Col([dbc.Label("Nominal"), dcc.Dropdown(id="tubing-nominal", options=[{'label': '2-3/8"', 'value': '2-3/8"'}, {'label': '2-7/8"', 'value': '2-7/8"'}, {'label': '3-1/2"', 'value': '3-1/2"'}, {'label': '4-1/2"', 'value': '4-1/2"'}, {'label': 'Custom', 'value': 'custom'}], placeholder="Selec.")], md=2),
                            dbc.Col([dbc.Label("Peso (lb/ft)"), dcc.Dropdown(id="tubing-peso", options=[], placeholder="Peso")], md=2),
                            dbc.Col([dbc.Label("Grado"), dcc.Dropdown(id="tubing-metalurgia", options=ops_met, placeholder="Selec.")], md=3),
                        ],
                        className="mb-2",
                    ),
                    dbc.Row(
                        [
                            dbc.Col([dbc.Label("Conexión"), dcc.Dropdown(id="tubing-rosca", options=ops_rosca, placeholder="Selec.")], md=3),
                            dbc.Col([dbc.Label("OD (\")"), dbc.Input(id="tubing-od", type="number", placeholder="OD")], md=2),
                            dbc.Col([dbc.Label("ID (\")"), dbc.Input(id="tubing-id", type="number", placeholder="ID")], md=2),
                            dbc.Col([dbc.Label("Top (m)"), dbc.Input(id="tubing-top", type="number", placeholder="Top")], md=2),
                            dbc.Col([dbc.Label("Base (m)"), dbc.Input(id="tubing-bottom", type="number", placeholder="Base")], md=2),
                        ],
                        align="end",
                    ),
                    dbc.Row(
                        [
                            dbc.Col([dbc.Label(" ", className="invisible"), dbc.Button("Agregar Tubing", id="btn-agregar-tubing", color="warning", className="w-100")], md=12),
                        ],
                        className="mt-2"
                    ),
                    dbc.Row([dbc.Col(html.Div(id="tubing-status", className="text-muted small mt-2"), md=12)]),
                ]
            ),
        ],
        className="mt-2 shadow-sm",
    )

    # 2. Tabla Organizada
    panel_tabla = dbc.Card(
        [
            dbc.CardBody(
                dash_table.DataTable(
                    id="tabla-tubing",
                    columns=[
                        {"name": ["General", "Tipo"], "id": "tipo", "presentation": "dropdown"},
                        {"name": ["General", "Sarta"], "id": "string"},
                        {"name": ["General", "Nominal"], "id": "nominal"},
                        {"name": ["Dimensiones", "OD"], "id": "od_pulg", "type": "numeric", "format": Format(precision=3)},
                        {"name": ["Dimensiones", "ID"], "id": "id_pulg", "type": "numeric", "format": Format(precision=3)},
                        {"name": ["Propiedades", "Peso"], "id": "peso_lbft", "type": "numeric"},
                        {"name": ["Propiedades", "Grado"], "id": "metalurgia"},
                        {"name": ["Propiedades", "Rosca"], "id": "rosca"},
                        {"name": ["Profundidad", "Top"], "id": "top", "type": "numeric"},
                        {"name": ["Profundidad", "Bottom"], "id": "bottom", "type": "numeric"},
                    ],
                    merge_duplicate_headers=True, # <--- Encabezados agrupados
                    data=data_tubing if data_tubing else [],
                    row_deletable=True,
                    dropdown={
                        "tipo": {
                            "options": [
                                {"label": "Tubería (Ciega)", "value": "tubing"}, 
                                {"label": "Cedazo / Malla (Screen)", "value": "screen"},
                                {"label": "Tubería Ranurada", "value": "slotted"}
                            ]
                        }
                    },
                    fixed_rows={'headers': True},
                    style_table={
                        "overflowX": "auto", 
                        "overflowY": "auto",
                        "maxHeight": "75vh",
                        "minWidth": "100%"
                    },
                    style_cell={"textAlign": "left", "padding": "5px", "fontSize": 12, "color": "black", "fontFamily": "sans-serif"},
                    
                    # --- CONTROL DE ANCHOS ---
                    style_cell_conditional=[
                        {'if': {'column_id': 'tipo'}, 'width': '12%'},
                        {'if': {'column_id': 'string'}, 'width': '10%'},
                        {'if': {'column_id': 'nominal'}, 'width': '10%'},
                        {'if': {'column_id': 'od_pulg'}, 'width': '8%'},
                        {'if': {'column_id': 'id_pulg'}, 'width': '8%'},
                        {'if': {'column_id': 'peso_lbft'}, 'width': '8%'},
                        {'if': {'column_id': 'metalurgia'}, 'width': '10%'},
                        {'if': {'column_id': 'rosca'}, 'width': '10%'},
                        {'if': {'column_id': 'top'}, 'width': '8%'},
                        {'if': {'column_id': 'bottom'}, 'width': '8%'},
                    ],
                    
                    style_header={
                        "backgroundColor": "#fff3cd", 
                        "fontWeight": "bold", 
                        "color": "black", 
                        "fontSize": 12, 
                        "textAlign": "center",
                        "border": "1px solid #dee2e6"
                    },
                ),
                className="p-0"
            )
        ],
        className="mt-3 shadow-sm"
    )

    return dbc.Container([control_panel, panel_tabla], fluid=True, className="p-0")

def layout_tab_anulares(data_anulares=None):
    if data_anulares is None: data_anulares = []

    # 1. Generar opciones de Fluidos desde la librería global
    # Si la librería falló, usamos una lista básica de respaldo
    if 'NOMBRES_FLUIDOS' in globals() and NOMBRES_FLUIDOS:
        lista_fluidos = NOMBRES_FLUIDOS
    else:
        lista_fluidos = ["Agua dulce", "Agua salada", "Lodo base agua", "Lodo base aceite", "Diesel", "Nitrogeno", "Espuma", "Cemento"]
    
    # Formato para Dash DataTable [{'label': 'X', 'value': 'X'}, ...]
    opciones_fluidos = [{"label": str(f), "value": str(f)} for f in sorted(lista_fluidos)]

    return dbc.Container(
        [
            # Panel Agregar (Formulario superior)
            dbc.Card(
                [
                    dbc.CardHeader("Gestión de Fluidos y Anulares", className="fw-bold bg-light"),
                    dbc.CardBody(
                        [
                            dbc.Row(
                                [
                                    dbc.Col([dbc.Label("Nombre Anular"), dbc.Input(id="anular-nombre", placeholder="Ej. Anular A")], md=4),
                                    dbc.Col([dbc.Label("Externo"), dcc.Dropdown(id="anular-externo", placeholder="Casing/Liner...", clearable=True)], md=4),
                                    dbc.Col([dbc.Label("Interno"), dcc.Dropdown(id="anular-interno", placeholder="Tubing/Casing...", clearable=True)], md=4),
                                ],
                                className="mb-2",
                            ),
                            dbc.Row(
                                [
                                    dbc.Col([dbc.Label("Top (m)"), dbc.Input(id="anular-top", type="number", placeholder="0")], md=3),
                                    dbc.Col([dbc.Label("Fondo (m)"), dbc.Input(id="anular-bottom", type="number", placeholder="0")], md=3),
                                    
                                    # Dropdown del formulario (Panel de arriba)
                                    dbc.Col([dbc.Label("Fluido"), dcc.Dropdown(id="anular-fluido", options=opciones_fluidos, placeholder="Fluido")], md=3),
                                    
                                    dbc.Col([dbc.Label("Densidad (ppg)"), dbc.Input(id="anular-densidad", type="number", placeholder="8.33")], md=3),
                                ],
                                className="mb-3",
                            ),
                            dbc.Row(
                                [
                                    dbc.Col(dbc.Button("Agregar Manual", id="btn-agregar-anular", color="primary", className="w-100"), md=3),
                                    dbc.Col(
                                        [
                                            dbc.Row(
                                                [
                                                    dbc.Col(dbc.Checklist(id="check-incluir-internos", options=[{"label": "Incluir volúmenes internos", "value": "si"}], value=[], switch=True, inline=True), width="auto"),
                                                    dbc.Col(dbc.Button("Detectar Automático", id="btn-detectar-anulares", color="success", className="w-100"), width=True),
                                                ],
                                                align="center"
                                            )
                                        ],
                                        md=9
                                    ),
                                ],
                                align="end"
                            ),
                            html.Div(id="anulares-status", className="text-muted small mt-2"),
                        ]
                    ),
                ],
                className="mt-2 shadow-sm",
            ),

            # Tabla
            dbc.Card(
                [
                    dbc.CardHeader("Tabla de Volúmenes", className="fw-bold bg-light"),
                    dbc.CardBody(
                        dash_table.DataTable(
                            id="tabla-anulares",
                            columns=[
                                {"name": "Nombre", "id": "nombre", "editable": True},
                                {"name": "Externo", "id": "outer_string", "editable": True, "presentation": "dropdown"},
                                {"name": "Interno", "id": "inner_string", "editable": True, "presentation": "dropdown"},
                                {"name": "Top", "id": "top", "editable": True, "type": "numeric"},
                                {"name": "Fondo", "id": "bottom", "editable": True, "type": "numeric"},
                                
                                # --- IMPORTANTE: 'presentation': 'dropdown' ---
                                {"name": "Fluido", "id": "fluido", "editable": True, "presentation": "dropdown"},
                                # ----------------------------------------------
                                
                                {"name": "Dens. (ppg)", "id": "densidad_ppg", "editable": True, "type": "numeric"},
                            ],
                            data=data_anulares,
                            editable=True,
                            row_deletable=True,
                            
                            # --- CONFIGURACIÓN DEL DROPDOWN ---
                            dropdown={
                                # Aquí vinculamos la columna 'fluido' con la lista de opciones
                                "fluido": {"options": opciones_fluidos},
                                "outer_string": {"options": []}, 
                                "inner_string": {"options": []}, 
                            }, 
                            # ----------------------------------
                            
                            fixed_rows={'headers': True},
                            style_table={"overflowX": "auto", "maxHeight": "90vh", "minWidth": "100%"},
                            style_cell={"textAlign": "left", "padding": "5px", "fontSize": 12, "color": "black", "fontFamily": "sans-serif"},
                            style_header={"backgroundColor": "#fff3cd", "fontWeight": "bold", "color": "black", "fontSize": 12},
                        ),
                        className="p-0"
                    ),
                ],
                className="mt-3 shadow-sm",
            ),
        ],
        fluid=True, className="p-0"
    )


# ==========================================================
# 4.5 · Layout Accesorios (VERSIÓN ÚNICA Y CORREGIDA)
# ==========================================================
def layout_tab_accesorios(data_accesorios=None):
    if data_accesorios is None: data_accesorios = []

    # 1. Definir opciones de Nombres
    opciones_nombres = []
    if 'ACCESORIOS_LIB' in globals() and not ACCESORIOS_LIB.empty:
        col_nom = "Nombre_base" if "Nombre_base" in ACCESORIOS_LIB.columns else ACCESORIOS_LIB.columns[0]
        opciones_nombres = [{"label": str(x), "value": str(x)} for x in ACCESORIOS_LIB[col_nom].dropna().unique()]

    # 2. DEFINIR LA LISTA DE TIPOS
    opciones_tipo_fijas = [
        {"label": "Empacador (Packer)", "value": "empacador"}, 
        {"label": "Válvula (SSSV / GL)", "value": "valvula"}, 
        {"label": "Sensor de Fondo (PDG)", "value": "sensor"},
        {"label": "Camisa de Circulación (SSD)", "value": "camisa"},
        {"label": "Zapata de Tubing (Mule Shoe)", "value": "mule_shoe"},
        {"label": "Tapón de Asentamiento", "value": "tapon"},
        {"label": "PBR (Polish Bore Receptacle)", "value": "pbr"},
        {"label": "Niple de Asentamiento", "value": "niple"},
        {"label": "Mandril de BN (Gas Lift)", "value": "mandril_bn"},
        {"label": "Mandril (Genérico)", "value": "mandril"}, 
        {"label": "Colgador", "value": "colgador"}, 
        {"label": "Seguridad", "value": "seguridad"}, 
        {"label": "Otros", "value": "otros"}
    ]

    return dbc.Container(
        [
            dbc.Card(
                [
                    dbc.CardHeader("Agregar Accesorio", className="fw-bold bg-light"),
                    dbc.CardBody(
                        [
                            # FILA 1
                            dbc.Row(
                                [
                                    dbc.Col([dbc.Label("Tipo"), dcc.Dropdown(id="acc-tipo", options=opciones_tipo_fijas, placeholder="Selecciona Tipo")], md=3),
                                    dbc.Col([dbc.Label("Nombre / Modelo"), dcc.Dropdown(id="acc-nombre", options=opciones_nombres, placeholder="Busca...", searchable=True)], md=3),
                                    dbc.Col([dbc.Label("Ubicación"), dcc.Dropdown(id="acc-string", options=[{"label": "Superior", "value": "Superior"}, {"label": "Media", "value": "Media"}, {"label": "Inferior", "value": "Inferior"}], value="Superior", clearable=False)], md=3),
                                    dbc.Col([dbc.Label("Profundidad (m)"), dbc.Input(id="acc-prof", type="number", placeholder="0.0", step="any")], md=3),
                                ],
                                className="mb-2"
                            ),
                            # FILA 2
                            dbc.Row(
                                [
                                    dbc.Col([dbc.Label("OD (\")"), dbc.Input(id="acc-od", type="number", placeholder="OD", step="any")], md=2),
                                    dbc.Col([dbc.Label("Figura ID"), dbc.Input(id="acc-figura", type="text", placeholder="packer_simple")], md=2),
                                    dbc.Col([dbc.Label("Notas"), dbc.Input(id="acc-notas", type="text", placeholder="Opcional")], md=2),
                                    
                                    dbc.Col([dbc.Label("Off. Fig"), dbc.Input(id="acc-fig-offset", type="number", placeholder="Dibujo", step="any")], md=2),
                                    dbc.Col([dbc.Label("Off. Lbl"), dbc.Input(id="acc-label-offset", type="number", placeholder="Texto", step="any")], md=2),

                                    dbc.Col([dbc.Label("Acción", className="invisible"), dbc.Button("Agregar", id="btn-agregar-accesorio", color="primary", className="w-100")], md=2),
                                ],
                                align="end"
                            ),
                            html.Div(id="accesorios-status", className="text-muted mt-2 small"),
                        ]
                    ),
                ],
                className="mt-2 shadow-sm",
            ),
            
            dbc.Card(
                [
                    dbc.CardHeader("Tabla de Accesorios Instalados", className="fw-bold bg-light"),
                    dbc.CardBody(
                        dash_table.DataTable(
                            id="tabla-accesorios",
                            columns=[
                                {"name": ["Datos Generales", "Nombre"], "id": "nombre", "editable": True},
                                {"name": ["Datos Generales", "Tipo"], "id": "tipo", "editable": True, "presentation": "dropdown"},
                                {"name": ["Ubicación", "String"], "id": "string", "editable": True, "presentation": "dropdown"},
                                {"name": ["Profundidad", "Prof (m)"], "id": "prof_m", "editable": True, "type": "numeric"},
                                {"name": ["Dimensiones", "OD"], "id": "od_pulg", "editable": True, "type": "numeric"},
                                {"name": ["Ajuste Visual", "Off. Fig"], "id": "fig_offset", "editable": True, "type": "numeric"},
                                {"name": ["Ajuste Visual", "Off. Lbl"], "id": "label_offset", "editable": True, "type": "numeric"},
                                {"name": ["Extra", "Notas"], "id": "notas", "editable": True},
                            ],
                            merge_duplicate_headers=True,
                            data=data_accesorios,
                            editable=True,
                            row_deletable=True,
                            dropdown={
                                "tipo": {"options": opciones_tipo_fijas},
                                "string": {"options": [{"label": "Superior", "value": "Superior"}]},
                            },
                            fixed_rows={'headers': True},
                            style_table={"overflowX": "auto", "maxHeight": "75vh", "minWidth": "100%"},
                            style_cell={"textAlign": "left", "padding": "5px", "fontSize": 12, "color": "black", "fontFamily": "sans-serif"},
                            
                            # --- CONTROL DE ANCHOS DE COLUMNA ---
                            style_cell_conditional=[
                                {'if': {'column_id': 'nombre'}, 'width': '15%'},
                                {'if': {'column_id': 'tipo'}, 'width': '20%'},
                                {'if': {'column_id': 'string'}, 'width': '10%'},
                                {'if': {'column_id': 'prof_m'}, 'width': '10%'},
                                {'if': {'column_id': 'od_pulg'}, 'width': '8%'},
                                {'if': {'column_id': 'fig_offset'}, 'width': '10%'},
                                {'if': {'column_id': 'label_offset'}, 'width': '10%'},
                                {'if': {'column_id': 'notas'}, 'width': '17%'},
                            ],
                            # ------------------------------------

                            style_header={
                                "backgroundColor": "#fff3cd", 
                                "fontWeight": "bold", 
                                "color": "black", 
                                "fontSize": 12,
                                "textAlign": "center",
                                "border": "1px solid #dee2e6"
                            },
                        ),
                        className="p-0"
                    ),
                ],
                className="mt-3 shadow-sm"
            )
        ],
        fluid=True, className="p-0"
    )


def layout_tab_disparos(data_disparos=None, data_casing=None, data_tubing=None):
    if data_disparos is None: data_disparos = []
    
    opciones_sartas = []
    # 1. Agregar Casings
    if data_casing:
        for row in data_casing:
            nom = row.get("nominal") or ""
            tipo = row.get("tipo") or "Casing"
            label = f"{tipo} {nom}".strip()
            opciones_sartas.append({"label": label, "value": nom})

    # 2. Agregar Tubings
    if data_tubing:
        for row in data_tubing:
            nom = row.get("nominal") or ""
            sarta = row.get("string") or "Primaria"
            label = f"Tubing {nom} ({sarta})".strip()
            opciones_sartas.append({"label": label, "value": nom})

    return dbc.Container(
        [
            dbc.Card(
                [
                    dbc.CardHeader("Intervenciones: Disparos y Tapones", className="fw-bold bg-light"),
                    dbc.CardBody(
                        [
                            # FILA 1: Configuración básica
                            dbc.Row(
                                [
                                    dbc.Col([
                                        dbc.Label("Tipo"),
                                        dcc.Dropdown(
                                            id="sel-tipo-intervencion",
                                            options=[
                                                {"label": "Disparos (Perforaciones)", "value": "disparo"},
                                                {"label": "Tapón de Cemento", "value": "cemento"},
                                                {"label": "Tapón Mecánico (Hierro/CIBP)", "value": "hierro"},
                                                {"label": "Puncher (Cargas)", "value": "puncher"},
                                            ],
                                            value="disparo",
                                            clearable=False
                                        )
                                    ], md=3),

                                    dbc.Col([
                                        dbc.Label("Sarta / Tubería"),
                                        dcc.Dropdown(
                                            id="sel-casing-disparo",
                                            options=opciones_sartas,
                                            placeholder="Selecciona tubería...",
                                            clearable=False
                                        )
                                    ], md=3),
                                    dbc.Col([dbc.Label("Top (m)"), dbc.Input(id="top-disparo", type="number", placeholder="0.0", step="any")], md=3),
                                    dbc.Col([dbc.Label("Bottom (m)"), dbc.Input(id="bot-disparo", type="number", placeholder="0.0", step="any")], md=3),
                                ],
                                className="mb-2",
                            ),
                            
                            # FILA 2: Offsets y Botón
                            dbc.Row(
                                [
                                    dbc.Col([dbc.Label("Mover Figura (+/- m)"), dbc.Input(id="disp-fig-offset", type="number", placeholder="0.0", step="any")], md=2),
                                    dbc.Col([dbc.Label("Mover Texto (+/- m)"), dbc.Input(id="disp-label-offset", type="number", placeholder="0.0", step="any")], md=2),
                                    
                                    dbc.Col([
                                        dbc.Label("Acción", className="invisible"),
                                        dbc.Button("Agregar", id="btn-add-disparo", color="danger", className="w-100")
                                    ], md=2),
                                ],
                                align="end"
                            ),
                            html.Div(id="disparos-status", className="text-muted mt-2 small"),
                        ]
                    ),
                ],
                className="mt-2 shadow-sm",
            ),
            
            dbc.Card(
                [
                    dbc.CardHeader("Registro de Intervenciones", className="fw-bold bg-light"),
                    dbc.CardBody(
                        dash_table.DataTable(
                            id="tabla-disparos",
                            columns=[
                                {"name": ["Datos Generales", "Tipo"], "id": "tipo_int", "presentation": "dropdown", "editable": False}, 
                                {"name": ["Datos Generales", "Sarta"], "id": "sarta", "editable": True, "presentation": "dropdown"},
                                {"name": ["Profundidad (m)", "Top"], "id": "top", "editable": True, "type": "numeric"},
                                {"name": ["Profundidad (m)", "Bottom"], "id": "bottom", "editable": True, "type": "numeric"},
                                {"name": ["Ajuste Visual (+/-)", "Mover Figura"], "id": "fig_offset", "editable": True, "type": "numeric"},
                                {"name": ["Ajuste Visual (+/-)", "Mover Texto"], "id": "label_offset", "editable": True, "type": "numeric"},
                            ],
                            merge_duplicate_headers=True,
                            data=data_disparos,
                            editable=True,
                            row_deletable=True,
                            dropdown={
                                "sarta": {"options": opciones_sartas},
                            },
                            fixed_rows={'headers': True},
                            style_table={"overflowX": "auto", "maxHeight": "75vh", "minWidth": "100%"},
                            style_cell={"textAlign": "left", "padding": "5px", "fontSize": 12, "color": "black", "fontFamily": "sans-serif"},
                            
                            # --- CONTROL DE ANCHO DE COLUMNAS ---
                            style_cell_conditional=[
                                {'if': {'column_id': 'tipo_int'}, 'width': '15%'},
                                {'if': {'column_id': 'sarta'}, 'width': '25%'},    # Reducido para dar espacio
                                {'if': {'column_id': 'top'}, 'width': '10%'},
                                {'if': {'column_id': 'bottom'}, 'width': '10%'},
                                {'if': {'column_id': 'fig_offset'}, 'width': '15%'},
                                {'if': {'column_id': 'label_offset'}, 'width': '15%'},
                            ],
                            # ------------------------------------

                            style_header={
                                "backgroundColor": "#fff3cd", 
                                "fontWeight": "bold", 
                                "color": "black", 
                                "fontSize": 12,
                                "textAlign": "center",
                                "border": "1px solid #dee2e6"
                            },
                        ),
                        className="p-0"
                    ),
                ],
                className="mt-3 shadow-sm"
            )
        ],
        fluid=True, className="p-0"
    )

# ==========================================================
# SECCIÓN VOL · Utilidades de cálculo y Callback
# ==========================================================

# Aseguramos constantes locales para evitar errores de "NameError"
from math import pi
M3_TO_BBL = 6.28981
FT_TO_M = 0.3048
M_TO_FT = 1 / FT_TO_M
PPG_TO_KGM3 = 119.826

def _fmt_num(v, nd=2):
    """Formatea un número con nd decimales; devuelve '' si es None."""
    if v is None:
        return ""
    try:
        return f"{float(v):.{nd}f}"
    except Exception:
        return ""

def _longitud_m(top, bottom, unidad_prof):
    """Devuelve la longitud en metros a partir de Top/Bottom en unidades UI."""
    try:
        t = float(top)
        b = float(bottom)
    except (TypeError, ValueError):
        return None
    
    if b <= t:
        return None
        
    L_ui = b - t
    if (unidad_prof or "m") == "ft":
        return L_ui * FT_TO_M
    return L_ui

def _build_rows_tubulares(casing_data, tubing_data, unidades_data):
    """Construye filas de capacidades internas para casing/liner y tubing."""
    unidad_prof = (unidades_data or {}).get("profundidad", "m")
    filas = []

    # ---- Casing / Liner ----
    for row in (casing_data or []):
        # Extraer datos con validación
        try:
            top = row.get("top")
            bottom = row.get("bottom")
            id_val = row.get("id_pulg")
            # Si el ID es None o vacío, saltamos
            if id_val in (None, ""): 
                continue
            id_pulg = float(id_val)
        except Exception:
            continue

        # Cálculo de longitud
        L_m = _longitud_m(top, bottom, unidad_prof)
        if L_m is None or id_pulg <= 0:
            continue

        nominal = str(row.get("nominal") or "").strip()
        tipo_raw = str(row.get("tipo") or "").strip()
        tipo = "Casing" if "casing" in tipo_raw.lower() else "Liner"
        elemento = f"{tipo} {nominal}".strip()

        # --- CÁLCULOS VOLUMÉTRICOS ---
        # Radio en metros
        r_m = (id_pulg * 0.0254) / 2.0
        area_m2 = pi * (r_m**2)

        vol_m3 = area_m2 * L_m
        vol_bbl = vol_m3 * M3_TO_BBL
        cap_bbl_m = area_m2 * M3_TO_BBL

        # --- CÁLCULO DE PESO (Estimado) ---
        peso_ton = None
        try:
            peso_lbft_val = row.get("peso_lbft")
            if peso_lbft_val not in (None, ""):
                peso_lbft = float(peso_lbft_val)
                # Longitud en pies para el peso
                if unidad_prof == "m":
                    L_ft = L_m * M_TO_FT
                else:
                    L_ft = float(bottom) - float(top)
                
                peso_lb = peso_lbft * L_ft
                peso_ton = peso_lb * 0.45359237 / 1000.0
        except Exception:
            peso_ton = None

        filas.append({
            "elemento": elemento,
            "tipo": tipo,
            "nominal": nominal,
            "id_pulg": _fmt_num(id_pulg, 3),
            "top_ui": _fmt_num(top, 1),
            "bottom_ui": _fmt_num(bottom, 1),
            "long_m": _fmt_num(L_m, 1),
            "cap_bbl_m": _fmt_num(cap_bbl_m, 4),
            "vol_bbl": _fmt_num(vol_bbl, 1),
            "vol_m3": _fmt_num(vol_m3, 2),
            "peso_ton": _fmt_num(peso_ton, 2) if peso_ton is not None else "",
        })

    # ---- Tubing ----
    for row in (tubing_data or []):
        try:
            top = row.get("top")
            bottom = row.get("bottom")
            id_val = row.get("id_pulg")
            if id_val in (None, ""): continue
            id_pulg = float(id_val)
        except Exception:
            continue

        L_m = _longitud_m(top, bottom, unidad_prof)
        if L_m is None or id_pulg <= 0:
            continue

        nominal = str(row.get("nominal") or "").strip()
        string = str(row.get("string") or "").strip()
        elemento = f"Tubing {nominal} ({string})".strip()

        r_m = (id_pulg * 0.0254) / 2.0
        area_m2 = pi * (r_m**2)

        vol_m3 = area_m2 * L_m
        vol_bbl = vol_m3 * M3_TO_BBL
        cap_bbl_m = area_m2 * M3_TO_BBL

        peso_ton = None
        try:
            peso_lbft_val = row.get("peso_lbft")
            if peso_lbft_val not in (None, ""):
                peso_lbft = float(peso_lbft_val)
                if unidad_prof == "m":
                    L_ft = L_m * M_TO_FT
                else:
                    L_ft = float(bottom) - float(top)
                peso_lb = peso_lbft * L_ft
                peso_ton = peso_lb * 0.45359237 / 1000.0
        except:
            peso_ton = None

        filas.append({
            "elemento": elemento,
            "tipo": "Tubing",
            "nominal": nominal,
            "id_pulg": _fmt_num(id_pulg, 3),
            "top_ui": _fmt_num(top, 1),
            "bottom_ui": _fmt_num(bottom, 1),
            "long_m": _fmt_num(L_m, 1),
            "cap_bbl_m": _fmt_num(cap_bbl_m, 4),
            "vol_bbl": _fmt_num(vol_bbl, 1),
            "vol_m3": _fmt_num(vol_m3, 2),
            "peso_ton": _fmt_num(peso_ton, 2) if peso_ton is not None else "",
        })

    return filas

def _build_rows_anulares(anulares_data, unidades_data):
    """Construye filas de capacidades para anulares."""
    unidad_prof = (unidades_data or {}).get("profundidad", "m")
    filas = []

    for row in (anulares_data or []):
        try:
            top = row.get("top")
            bottom = row.get("bottom")
        except: continue

        L_m = _longitud_m(top, bottom, unidad_prof)
        if L_m is None: continue

        # ... (Logica de anulares simplificada para evitar errores)
        # Recuperar valores calculados previamente si existen
        try:
            area_m2 = float(row.get("area_m2") or 0)
            cap_bbl_m = float(row.get("cap_bbl_m") or 0)
        except:
            area_m2 = 0
            cap_bbl_m = 0
        
        if cap_bbl_m <= 0 and area_m2 > 0:
            cap_bbl_m = area_m2 * M3_TO_BBL

        vol_bbl = cap_bbl_m * L_m
        vol_m3 = vol_bbl / M3_TO_BBL if M3_TO_BBL else 0

        # Masa
        masa_ton = None
        try:
            dens = float(row.get("densidad_ppg") or 0)
            if dens > 0 and vol_m3 > 0:
                dens_kgm3 = dens * PPG_TO_KGM3
                masa_ton = (dens_kgm3 * vol_m3) / 1000.0
        except: pass

        filas.append({
            "nombre": row.get("nombre", ""),
            "outer": row.get("outer_string", ""),
            "inner": row.get("inner_string", ""),
            "fluido": row.get("fluido", ""),
            "densidad_ppg": _fmt_num(row.get("densidad_ppg")),
            "top_ui": _fmt_num(top, 1),
            "bottom_ui": _fmt_num(bottom, 1),
            "long_m": _fmt_num(L_m, 1),
            "cap_bbl_m": _fmt_num(cap_bbl_m, 4),
            "vol_bbl": _fmt_num(vol_bbl, 1),
            "masa_ton": _fmt_num(masa_ton, 2) if masa_ton else "",
        })
    return filas

@app.callback(
    Output("tabla-vol-tubulares", "data"),
    Output("tabla-vol-anulares", "data"),
    Output("resumen-volumenes", "children"),
    Output("reporte-avanzado", "children"),
    # --- NUEVA SALIDA: Contenedor de GAPs al fondo ---
    Output("gap-analysis-content", "children"),
    # -------------------------------------------------
    
    Input("btn-recalcular-volumenes", "n_clicks"),
    Input("store-casing", "data"),
    Input("store-tubing", "data"),
    Input("store-anulares", "data"),
    Input("store-accesorios", "data"),
    Input("store-unidades", "data"),
)
def actualizar_volumenes(n_recalc, casing_data, tubing_data, anulares_data, accesorios_data, unidades_data):
    
    # 1. Tablas estándar
    filas_tub = _build_rows_tubulares(casing_data, tubing_data, unidades_data)
    filas_an = _build_rows_anulares(anulares_data, unidades_data)

    # 2. Resumen simple
    def _suma_col(lista_filas, col_key):
        total = 0.0
        for f in lista_filas:
            try: val = float(f.get(col_key, 0)); total += val
            except: pass
        return total

    total_int_bbl = _suma_col(filas_tub, "vol_bbl")
    total_ann_bbl = _suma_col(filas_an, "vol_bbl")
    
    resumen_simple = html.Div([
        html.Span(f"Total Sistema: {total_int_bbl + total_ann_bbl:,.1f} bbl", className="fw-bold")
    ])

    # 3. REPORTE + TABLA GAPS (Desempaquetar la tupla)
    reporte_ing, tabla_gaps = generar_resumen_ingenieria(
        casing_data, tubing_data, anulares_data, accesorios_data, unidades_data
    )

    return filas_tub, filas_an, resumen_simple, reporte_ing, tabla_gaps

def layout_esquematico_flotante():
    return dbc.Container(
        [
            html.H4(
                "Esquemático (ventana flotante)",
                style={"color": "#1B4965", "marginTop": "0.5rem"},
            ),
            dcc.Graph(
                id="graph-esquematico",
                figure=crear_figura_vacia(),
                style={"height": "90vh", "width": "100%", "margin": "0"},
                config={
                    "toImageButtonOptions": {
                        "width": 830,
                        "height": 600,
                        "scale": 1,
                        "format": "png",
                        "filename": "EasySchec_Esquematico",
                    }
                },
            ),
        ],
        fluid=True,
    )


# ==========================================================
# SECCIÓN 3.1 · Layout de validación (evita errores de IDs inexistentes)
# ==========================================================

app.validation_layout = html.Div(
    [
        # Router (misma estructura que app.layout)
        html.Div(
            [
                dcc.Location(id="url"),
                html.Div(id="page-content"),
            ]
        ),

        # Páginas completas
        layout_principal(),
        layout_esquematico_flotante(),

        # Contenidos de tabs (para que Dash conozca sus IDs,
        # aunque normalmente se montan dinámicamente)
        layout_tab_datos_pozo(),
        layout_tab_casing(),
        layout_tab_tubing(),
        layout_tab_anulares(),
        layout_tab_accesorios(),
    ]
)

# ------------------- Callbacks de layout dinámico -------------------

# 1) Toggle del panel de capas del esquemático
@app.callback(
    Output("collapse-capas", "is_open"),
    Input("btn-toggle-capas", "n_clicks"),
    State("collapse-capas", "is_open"),
)
def toggle_collapse_capas(n_clicks, is_open):
    if not n_clicks:
        return is_open
    return not is_open


# 2) Actualizar store de unidades y texto informativo
@app.callback(
    Output("store-unidades", "data", allow_duplicate=True),
    Output("unidades-info", "children"),
    Input("unidades-profundidad", "value"),
    prevent_initial_call=True,
)
def actualizar_unidades(profundidad_unit):
    if profundidad_unit not in ("m", "ft"):
        profundidad_unit = "m"
    if profundidad_unit == "m":
        txt = "Profundidad en metros (m). Los cálculos internos también se realizan en m."
    else:
        txt = (
            "Profundidad en pies (ft). Las entradas/salidas se muestran en ft, "
            "pero los cálculos internos se realizan en metros."
        )
    return {"profundidad": profundidad_unit}, txt

# ==========================================================
# SECCIÓN 4 · Callbacks de captura de datos y librerías
# ==========================================================

# ------------------- Utilidades de profundidad -------------------

def depth_to_m(valor, unidades: str) -> float | None:
    """Convierte un valor de profundidad desde unidades UI (m o ft) a metros."""
    if valor is None or valor == "":
        return None
    try:
        v = float(valor)
    except Exception:
        return None
    if unidades == "ft":
        return v * FT_TO_M
    return v  # ya viene en m


def depth_from_m(valor_m, unidades: str) -> float | None:
    """Convierte un valor de profundidad desde metros a unidades UI (m o ft)."""
    if valor_m is None:
        return None
    try:
        v = float(valor_m)
    except Exception:
        return None
    if unidades == "ft":
        return v * M_TO_FT
    return v


# ------------------------------------------------------------------
# Detección automática de anulares (incluye agujero perforado)
# ------------------------------------------------------------------
from math import pi

# Asegúrate de que M3_TO_BBL esté definido globalmente o impórtalo
# M3_TO_BBL = 6.2898  # Ejemplo

def detectar_anulares_automaticos(casing_data: list, tubing_data: list, incluir_internos: bool = False) -> list:
    """
    Versión ROBUSTA:
    1. Genera agujeros (Open Hole) donde no hay casing.
    2. Ordena capas por diámetro (Hole > Casing > Tubing).
    3. Crea pares contiguos (Outer - Inner).
    4. Calcula IDs estimados si faltan datos para asegurar que aparezca el anular.
    """
    strings = []

    # 1. Procesar Casing / Liner
    for row in casing_data or []:
        try:
            od = float(row.get("od_pulg") or 0)
            # Si falta el ID, estimamos un espesor de pared razonable (aprox 10% del OD o 0.5")
            id_val = float(row.get("id_pulg") or 0)
            if id_val <= 0 and od > 0:
                id_val = od * 0.88  # Fallback estimativo
            
            top = float(row.get("top") or 0)
            bottom = float(row.get("bottom") or 0)
            
            if od <= 0 or bottom <= top: continue

            nominal = (row.get("nominal") or "").strip()
            tipo_raw = (row.get("tipo") or "").lower()
            label = f"Casing {nominal}" if "casing" in tipo_raw else f"Liner {nominal}"
            
            strings.append({
                "kind": "casing", "label": label, "nominal": nominal,
                "od": od, "id": id_val, "top": top, "bottom": bottom
            })
        except: continue

    # 2. Procesar Tubing (y Cedazos)
    for row in tubing_data or []:
        try:
            od = float(row.get("od_pulg") or 0)
            # ID del tubing también puede estimarse si falta
            id_val = float(row.get("id_pulg") or 0)
            if id_val <= 0 and od > 0: id_val = od * 0.85

            top = float(row.get("top") or 0)
            bottom = float(row.get("bottom") or 0)
            
            if od <= 0 or bottom <= top: continue

            nominal = (row.get("nominal") or "").strip()
            label = f"Tubing {nominal}"
            
            strings.append({
                "kind": "tubing", "label": label, "nominal": nominal,
                "od": od, "id": id_val, "top": top, "bottom": bottom
            })
        except: continue

    if not strings: return []

    # 3. Generar Agujero (Hole)
    # Creamos una "malla" de profundidades para analizar cada tramo
    depths = sorted(list(set([s["top"] for s in strings] + [s["bottom"] for s in strings])))
    hole_strings = []
    
    for z0, z1 in zip(depths[:-1], depths[1:]):
        if z1 <= z0: continue
        mid = (z0 + z1) / 2
        
        # Buscar qué hay en esta profundidad
        active = [s for s in strings if s["top"] <= mid <= s["bottom"]]
        if not active: continue
        
        # El elemento más grande define el agujero necesario
        max_od_elem = max(active, key=lambda x: x["od"])
        
        # Calculamos OD del agujero (con margen)
        try:
            # Usamos la función global o un factor simple
            if 'recommended_hole_od' in globals():
                h_od = recommended_hole_od(max_od_elem["od"])
            else:
                h_od = max_od_elem["od"] * 1.2
        except:
            h_od = max_od_elem["od"] + 1.0
            
        # Añadimos el "Hole" a la lista de strings
        hole_strings.append({
            "kind": "hole", "label": "Agujero", "nominal": "Agujero",
            "od": h_od, "id": h_od, "top": z0, "bottom": z1
        })

    strings.extend(hole_strings)

    # 4. Detectar Pares (Outer -> Inner)
    # Volvemos a iterar por profundidad con todos los elementos (incluido Hole)
    depths = sorted(list(set([s["top"] for s in strings] + [s["bottom"] for s in strings])))
    resultados_temp = []

    for z0, z1 in zip(depths[:-1], depths[1:]):
        if z1 <= z0: continue
        mid = (z0 + z1) / 2
        
        # Activos en este tramo
        active = [s for s in strings if s["top"] <= mid <= s["bottom"]]
        if len(active) < 1: continue

        # ORDENAMIENTO CLAVE: Hole > Casing > Tubing
        # Si tienen OD similar, el Casing gana sobre el Tubing
        def sort_key(s):
            # Valor base: OD
            val = s["od"]
            # Bonus para asegurar jerarquía: Hole +1000, Casing +500, Tubing +0
            if s["kind"] == "hole": val += 10000
            elif s["kind"] == "casing": val += 5000
            return val
        
        active.sort(key=sort_key, reverse=True)

        # Crear pares Outer -> Inner
        pairs = []
        if len(active) >= 2:
            for i in range(len(active) - 1):
                pairs.append((active[i], active[i+1]))
        
        # Si pidieron internos, agregamos el último contra "Centro"
        if incluir_internos and active:
            innermost = active[-1]
            if innermost["id"] > 0: # Solo si es hueco
                pairs.append((innermost, {
                    "kind": "center", "label": "Centro", "nominal": "Centro",
                    "od": 0, "id": 0
                }))

        for outer, inner in pairs:
            # Calcular Volúmenes
            id_out = outer["id"]
            od_in = inner["od"]
            
            area = 0.0
            cap = 0.0
            if id_out > od_in:
                r_out = (id_out * 0.0254) / 2.0
                r_in = (od_in * 0.0254) / 2.0
                area = pi * (r_out**2 - r_in**2)
                cap = area * 6.2898 # M3_TO_BBL
            
            # Guardar resultado temporal
            resultados_temp.append({
                "outer_string": outer["nominal"],
                "inner_string": inner["nominal"],
                "nombre": f"{outer['label']} - {inner['label']}",
                "top": z0,
                "bottom": z1,
                "area": area,
                "cap": cap,
                # Info extra para debugging o filtros
                "outer_kind": outer["kind"],
                "inner_kind": inner["kind"]
            })

    # 5. Unificar Tramos Contiguos
    # Si dos tramos seguidos son iguales (mismo outer/inner), los juntamos
    if not resultados_temp: return []
    
    resultados_finales = []
    current = resultados_temp[0]
    
    for next_seg in resultados_temp[1:]:
        # ¿Es el mismo anular continuado?
        if (current["outer_string"] == next_seg["outer_string"] and 
            current["inner_string"] == next_seg["inner_string"] and
            abs(current["bottom"] - next_seg["top"]) < 0.1): # Continuidad
            
            # Extendemos el fondo
            current["bottom"] = next_seg["bottom"]
        else:
            # Guardamos el anterior y empezamos uno nuevo
            resultados_finales.append(current)
            current = next_seg
    resultados_finales.append(current)

    # 6. Formatear para la tabla y ORDENAR
    tabla_out = []
    for r in resultados_finales:
        tabla_out.append({
            "nombre": r["nombre"],
            "outer_string": r["outer_string"],
            "inner_string": r["inner_string"],
            "top": round(r["top"], 2),
            "bottom": round(r["bottom"], 2),
            "fluido": "Agua dulce", 
            "densidad_ppg": 8.34,
            "area_m2": r["area"],
            "cap_bbl_m": r["cap"],
            "espacio_radial_pulg": 0, 
            
            # Guardamos metadatos para ordenar (no visibles en tabla)
            "_sort_top": r["top"],
            "_sort_od_outer": r.get("outer_kind", 0) # Esto es un proxy, pero servirá
        })

    # Ordenar: 1ro por Profundidad (Ascendente), 2do por Nombre (Descendente - asumiendo que strings mayores tienen nombres "mayores" o usar lógica custom)
    # La mejor forma simple es confiar en el barrido de profundidad que ya hicimos.
    # Pero para forzar "Mayor Diámetro primero", el barrido actual ya lo hace (Hole > Casing > Tubing).
    
    return tabla_out

@app.callback(
    Output("seccion-marina", "style"),
    Output("seccion-terrestre", "style"),
    Input("radio-tipo-pozo", "value")
)
def toggle_tipo_pozo(tipo):
    if tipo == "marino":
        return {"display": "block"}, {"display": "none"}
    else:
        return {"display": "none"}, {"display": "block"}

@app.callback(
    Output("store-elevacion", "data"),
    Output("elevacion-status", "children"),
    Input("btn-guardar-elevacion", "n_clicks"),
    State("radio-tipo-pozo", "value"),
    # Inputs Marino
    State("input-emr-lm", "value"),
    State("input-emr-nm", "value"),
    State("input-emr-yugos-m", "value"),
    State("input-ta", "value"),
    # Inputs Terrestre
    State("input-emr-suelo", "value"),
    State("input-emr-yugos-t", "value"),
    State("input-emr-contra", "value"),
    prevent_initial_call=True
)
def guardar_elevaciones(n_clicks, tipo, emr_lm, emr_nm, emr_yugos_m, ta, emr_suelo, emr_yugos_t, emr_contra):
    if not n_clicks:
        raise PreventUpdate
    
    data = {
        "tipo_pozo": tipo,
        # Marino
        "emr_lm": emr_lm,
        "emr_nm": emr_nm,
        "emr_yugos_m": emr_yugos_m,
        "ta": ta,
        # Terrestre
        "emr_suelo": emr_suelo,
        "emr_yugos_t": emr_yugos_t,
        "emr_contra": emr_contra
    }
    
    return data, f"✅ Datos de elevación guardados ({tipo})."


# ----------------------------------------------------------
# Etiquetas para el esquemático
# ----------------------------------------------------------

def format_md(value) -> str:
    """Devuelve la profundidad con separador de miles, sin decimales (ej. 3,400)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return ""
    return f"{v:,.0f}"  # 3400 -> '3,400'

def build_label_casing_liner(row, top, bottom) -> str:
    """
    Crea leyenda tipo:
      Liner ranurado 7" 29 lb/ft
      L-80 VamTop
      2,500 - 3,000 md
    """
    tipo_raw = (row.get("tipo") or "").strip()
    tipo_lower = tipo_raw.lower()

    # 1. Determinar el TIPO exacto a mostrar
    if "ranurado" in tipo_lower:
        # Respetamos si es Casing o Liner, agregando "ranurado"
        base = "Casing" if "casing" in tipo_lower else "Liner"
        tipo = f"{base} ranurado"
    elif "descubierto" in tipo_lower:
        tipo = "Agujero descubierto"
    elif "casing" in tipo_lower:
        tipo = "Casing"
    else:
        tipo = "Liner"

    nominal = (row.get("nominal") or "").strip()
    peso = row.get("peso_lbft")
    metal = (row.get("metalurgia") or "").strip()
    rosca = (row.get("rosca") or "").strip()

    # Línea 1: Tipo + Nominal + Peso
    l1_parts = [tipo]
    if nominal:
        l1_parts.append(nominal)
    
    # El peso no aplica para agujero descubierto
    if "descubierto" not in tipo_lower and peso not in (None, "", 0):
        try:
            l1_parts.append(f"{float(peso):.1f} lb/ft")
        except Exception:
            l1_parts.append(f"{peso} lb/ft")
            
    linea1 = " ".join(l1_parts).strip()

    # Línea 2: Metalurgia y Rosca (Omitir si es agujero descubierto)
    linea2 = ""
    if "descubierto" not in tipo_lower:
        linea2 = " ".join(p for p in [metal, rosca] if p).strip()

    # Línea 3: Profundidad
    d0 = format_md(top)
    d1 = format_md(bottom)
    linea3 = f"{d0} - {d1} md" if (d0 and d1) else ""

    return "<br>".join(l for l in [linea1, linea2, linea3] if l)

def build_label_tubing(row, top, bottom) -> str:
    """
    Crea leyenda diferenciando entre Tubing, Cedazos y Tubería Ranurada.
    """
    nominal = (row.get("nominal") or "").strip()
    peso = row.get("peso_lbft")
    metal = (row.get("metalurgia") or "").strip()
    rosca = (row.get("rosca") or "").strip()
    
    # --- NUEVO: DETECTAR TIPO PARA EL ENCABEZADO ---
    tipo_raw = str(row.get("tipo", "tubing")).lower()
    
    if "screen" in tipo_raw or "cedazo" in tipo_raw:
        nombre_base = "Cedazos"  # <--- CAMBIO SOLICITADO
    elif "slotted" in tipo_raw or "ranurado" in tipo_raw:
        nombre_base = "Tubería Ranurada"
    else:
        nombre_base = "Tubing"
    # -----------------------------------------------

    # Línea 1: Tipo + Nominal + Peso
    l1_parts = [nombre_base]
    if nominal:
        l1_parts.append(nominal)
    if peso not in (None, ""):
        try:
            l1_parts.append(f"{float(peso):.1f} lb/ft")
        except Exception:
            l1_parts.append(f"{peso} lb/ft")
    linea1 = " ".join(l1_parts).strip()

    # Línea 2: Metalurgia + Rosca
    linea2 = " ".join(p for p in [metal, rosca] if p).strip()

    # Línea 3: Profundidad
    d0 = format_md(top)
    d1 = format_md(bottom)
    linea3 = f"{d0} - {d1} md" if (d0 and d1) else ""

    return "<br>".join(l for l in [linea1, linea2, linea3] if l)


def build_label_packer(acc_row, casing_row, tubing_row, y) -> str:
    """
    Crea leyenda tipo:
      Empacador 9 5/8" x 4 1/2" 15.1 lb/ft
      P110 VamTop
      3,400 md / 3,200 mv   (si se dispone de MV, si no solo md)
    """
    tipo = (acc_row.get("tipo") or "").strip().capitalize() or "Empacador"

    # Casing
    cas_nom = ""
    if casing_row:
        cas_nom = (casing_row.get("nominal") or "").strip()
        if not cas_nom and casing_row.get("od_pulg") not in (None, ""):
            cas_nom = f'{casing_row["od_pulg"]}"'

    # Tubing
    tub_nom = ""
    peso = None
    metal = ""
    rosca = ""
    if tubing_row:
        tub_nom = (tubing_row.get("nominal") or "").strip()
        if not tub_nom and tubing_row.get("od_pulg") not in (None, ""):
            tub_nom = f'{tubing_row["od_pulg"]}"'
        peso = tubing_row.get("peso_lbft")
        metal = (tubing_row.get("metalurgia") or "").strip()
        rosca = (tubing_row.get("rosca") or "").strip()

    # Línea 1
    l1_parts = [tipo]
    if cas_nom:
        l1_parts.append(cas_nom)
    if tub_nom:
        l1_parts.append("x")
        l1_parts.append(tub_nom)
    if peso not in (None, ""):
        try:
            l1_parts.append(f"{float(peso):.1f} lb/ft")
        except Exception:
            l1_parts.append(f"{peso} lb/ft")
    linea1 = " ".join(l1_parts).strip()

    # Línea 2
    linea2 = " ".join(p for p in [metal, rosca] if p).strip()

    # Línea 3: md / mv (mv opcional)
    md_txt = format_md(y)
    mv_val = acc_row.get("prof_mv") or acc_row.get("prof_tvd")  # opcional
    mv_txt = format_md(mv_val) if mv_val not in (None, "") else ""
    if md_txt and mv_txt:
        linea3 = f"{md_txt} md / {mv_txt} mv"
    elif md_txt:
        linea3 = f"{md_txt} md"
    else:
        linea3 = ""

    return "<br>".join(l for l in [linea1, linea2, linea3] if l)


# ==========================================================
# 4.1 · Datos del pozo y proyecto (Guardar)
# ==========================================================
@app.callback(
    Output("store-datos-pozo", "data", allow_duplicate=True),
    Output("datos-pozo-status", "children"),
    Input("btn-aplicar-datos-pozo", "n_clicks"),
    
    State("pozo-nombre", "value"),
    State("pozo-campo", "value"),
    State("pozo-bloque", "value"),
    State("pozo-operador", "value"),
    State("pozo-ubicacion", "value"),
    
    # --- NUEVOS CAMPOS ---
    State("pozo-utm-x", "value"),
    State("pozo-utm-y", "value"),
    State("pozo-cabezales", "value"),
    State("pozo-mav", "value"),
    # ---------------------
    
    State("pozo-taladro", "value"),
    State("pozo-profundidad-planeada", "value"),
    State("store-unidades", "data"),
    prevent_initial_call=True,
)
def aplicar_datos_pozo(
    n_clicks,
    pozo_nombre, pozo_campo, pozo_bloque, pozo_operador, pozo_ubicacion,
    utm_x, utm_y, cabezales, mav, # <--- Argumentos nuevos
    pozo_taladro, prof_planeada_ui, unidades_data,
):
    if not n_clicks:
        raise PreventUpdate

    unidad_prof = (unidades_data or {}).get("profundidad", "m")
    prof_planeada_m = depth_to_m(prof_planeada_ui, unidad_prof)

    datos = {
        "pozo_nombre": pozo_nombre or "",
        "pozo_campo": pozo_campo or "",
        "pozo_bloque": pozo_bloque or "",
        "pozo_operador": pozo_operador or "",
        "pozo_ubicacion": pozo_ubicacion or "",
        # --- GUARDAR NUEVOS ---
        "pozo_utm_x": utm_x or "",
        "pozo_utm_y": utm_y or "",
        "pozo_cabezales": cabezales or "",
        "pozo_mav": mav or "",
        # ----------------------
        "pozo_taladro": pozo_taladro or "",
        "profundidad_planeada_m": prof_planeada_m,
        "unidad_prof_original": unidad_prof,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    }

    txt = "Datos actualizados."
    if prof_planeada_m:
        txt += f" TD = {prof_planeada_m:.1f} m."

    return datos, txt

@app.callback(
    Output("pozo-nombre", "value"),
    Output("pozo-campo", "value"),
    Output("pozo-bloque", "value"),
    Output("pozo-operador", "value"),
    Output("pozo-ubicacion", "value"),
    
    # --- NUEVOS OUTPUTS ---
    Output("pozo-utm-x", "value"),
    Output("pozo-utm-y", "value"),
    Output("pozo-cabezales", "value"),
    Output("pozo-mav", "value"),
    # ----------------------

    Output("pozo-taladro", "value"),
    Output("pozo-profundidad-planeada", "value"),
    Input("store-datos-pozo", "data"),
)
def sync_inputs_desde_store(datos_pozo):
    """Sincroniza los inputs con el Store al cargar un proyecto."""
    if not datos_pozo:
        # Retornar todo vacío (11 valores en total)
        return "", "", "", "", "", "", "", "", "", "", None

    unidad_prof = datos_pozo.get("unidad_prof_original", "m")
    prof_m = datos_pozo.get("profundidad_planeada_m")
    prof_ui = depth_from_m(prof_m, unidad_prof) if prof_m is not None else None

    return (
        datos_pozo.get("pozo_nombre", ""),
        datos_pozo.get("pozo_campo", ""),
        datos_pozo.get("pozo_bloque", ""),
        datos_pozo.get("pozo_operador", ""),
        datos_pozo.get("pozo_ubicacion", ""),
        
        # --- RECUPERAR NUEVOS ---
        datos_pozo.get("pozo_utm_x", ""),
        datos_pozo.get("pozo_utm_y", ""),
        datos_pozo.get("pozo_cabezales", ""),
        datos_pozo.get("pozo_mav", ""),
        # ------------------------
        
        datos_pozo.get("pozo_taladro", ""),
        prof_ui,
    )



@app.callback(
Output("proyecto-status", "children"),
    Output("proyecto-archivo", "options"),
    Input("btn-guardar-proyecto", "n_clicks"),
    Input("btn-guardar-borrador", "n_clicks"),
    State("proyecto-nombre", "value"),
    State("store-datos-pozo", "data"),
    State("store-casing", "data"),
    State("store-tubing", "data"),
    State("store-anulares", "data"),
    State("store-accesorios", "data"),
    State("store-disparos", "data"),
    State("store-unidades", "data"),
    State("store-warnings", "data"),
    State("store-anotaciones", "data"),
    State("store-elevacion", "data"),
   
    prevent_initial_call=True,
)

def guardar_proyecto(
n_guardar,
    n_borrador,
    proyecto_nombre,
    datos_pozo,
    casing_store,
    tubing_store,
    anulares_store,
    accesorios_store,
    disparos_store,
    unidades_data,
    warnings,
    anotaciones,
    elevacion_store,
):
    # Ningún botón → no hacer nada
    if not n_guardar and not n_borrador:
        raise PreventUpdate

    # ¿Qué botón disparó?
    triggered_id = callback_context.triggered[0]["prop_id"].split(".")[0] \
        if callback_context.triggered else None
    es_borrador = (triggered_id == "btn-guardar-borrador")

    slug_base = slugify(proyecto_nombre or "proyecto")
    fecha = datetime.now().strftime("%Y%m%d_%H%M%S")

    if es_borrador:
        # Archivo fijo de autosave
        fname = f"{slug_base}_autosave.json"
    else:
        # Versión normal con timestamp
        fname = f"{slug_base}_{fecha}.json"

    ruta = os.path.join(PROJECTS_DIR, fname)

    payload = {
        "proyecto_nombre": proyecto_nombre or slug_base,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "unidades": unidades_data or {"profundidad": "m"},
        "datos_pozo": datos_pozo or {},
        "casing": casing_store or [],
        "tubing": tubing_store or [],
        "anulares": anulares_store or [],
        "accesorios": accesorios_store or [],
        "disparos": disparos_store or [],
        "elevacion": elevacion_store or {}, # <--- AQUÍ
        "anotaciones": anotaciones or [],
    }

    try:
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

        if es_borrador:
            status = f"Borrador guardado ({fname})."
            opciones = no_update  # no tocar la lista de proyectos
        else:
            status = f"Proyecto guardado como '{fname}'."
            opciones = listar_proyectos()
    except Exception as e:
        status = f"Error al guardar proyecto: {e!r}"
        opciones = no_update

    return status, opciones


# ==========================================================
# 4.2 · Casing / Liner (librería + agregar a tabla)
# ==========================================================

# ------------------------------------------------------------------
# CALLBACK 1: Nominal -> OD (fijo) y Opciones de Peso (lista)
# ------------------------------------------------------------------
@app.callback(
    Output("casing-od", "value"),
    Output("casing-peso", "options"),
    Output("casing-peso", "value"),  # Para resetear el peso si cambia el nominal
    Input("casing-nominal", "value"),
)
def actualizar_od_y_pesos(nominal_sel):
    if not nominal_sel or nominal_sel == "custom" or CASING_LIB.empty:
        return no_update, [], None

    # Filtrar librería por el nominal seleccionado
    df_filtrado = CASING_LIB[CASING_LIB["nominal_size"].astype(str) == str(nominal_sel)]
    
    if df_filtrado.empty:
        return no_update, [], None

    # 1. Obtener OD (Asumimos que el OD es constante para un mismo nominal)
    # Tomamos el primer valor válido
    try:
        od_val = float(df_filtrado.iloc[0]["od_in"])
    except:
        od_val = None

    # 2. Generar lista de pesos disponibles
    # Ordenamos y quitamos duplicados
    pesos_unicos = sorted(df_filtrado["weight_lbft"].dropna().unique())
    opciones_peso = [{"label": str(p), "value": p} for p in pesos_unicos]

    # Retornamos: OD calculado, Lista de Pesos, y None (para limpiar el peso anterior)
    return od_val, opciones_peso, None


# ------------------------------------------------------------------
# CALLBACK 2: Peso (+ Nominal) -> ID
# ------------------------------------------------------------------
@app.callback(
    Output("casing-id", "value"),
    Input("casing-peso", "value"),
    State("casing-nominal", "value"),
)
def actualizar_id_por_peso(peso_sel, nominal_sel):
    if not peso_sel or not nominal_sel or CASING_LIB.empty:
        return no_update

    # Buscar la fila exacta que coincida en Nominal y Peso
    df_match = CASING_LIB[
        (CASING_LIB["nominal_size"].astype(str) == str(nominal_sel)) & 
        (CASING_LIB["weight_lbft"] == float(peso_sel))
    ]
    
    if df_match.empty:
        return no_update

    # Obtener el ID correspondiente
    try:
        id_val = float(df_match.iloc[0]["id_in"])
        return id_val
    except:
        return no_update

@app.callback(
    Output("tabla-casing", "data", allow_duplicate=True),
    Output("store-casing", "data", allow_duplicate=True),
    Output("casing-status", "children"),
    Input("btn-agregar-casing", "n_clicks"),
    
    # 14 States de entrada (Verifica que tengas exactamente estos)
    State("casing-tipo", "value"),          # 1
    State("casing-nominal", "value"),       # 2
    State("casing-peso", "value"),          # 3
    State("casing-metalurgia", "value"),    # 4
    State("casing-rosca", "value"),         # 5
    State("casing-od", "value"),            # 6
    State("casing-id", "value"),            # 7
    State("casing-hole", "value"),          # 8
    # (casing-sarta-id ELIMINADO)
    State("casing-bottom-type", "value"),   # 9
    State("casing-top", "value"),           # 10
    State("casing-bottom", "value"),        # 11
    State("casing-label-offset", "value"),  # 12
    State("tabla-casing", "data"),          # 13
    State("store-unidades", "data"),        # 14
    prevent_initial_call=True,
)
def agregar_casing(
    n_clicks, 
    tipo, nominal, peso, metalurgia, rosca, od, idv, hole_val,  # 8 args de datos
    # (sarta_id_val ELIMINADO AQUÍ TAMBIÉN)
    bottom_type_val, top, bottom, offset_val,                   # 4 args de geometría
    data_actual, unidades_data                                  # 2 args de estado
):
    # Total argumentos en la función: 1 (n_clicks) + 14 (states) = 15. Coincide.
    
    if not n_clicks:
        raise PreventUpdate

    data_actual = data_actual or []
    
    # Validaciones
    es_open_hole = "descubierto" in (tipo or "").lower()
    errores = []
    if not tipo: errores.append("Tipo")
    if top is None: errores.append("Top")
    if bottom is None: errores.append("Bottom")

    if es_open_hole:
        if od is None: errores.append("Diámetro (OD)")
        idv = idv if idv is not None else od
        peso = 0
    else:
        if od is None: errores.append("OD")
        if idv is None: errores.append("ID")

    if errores:
        return data_actual, data_actual, "Faltan campos: " + ", ".join(errores)

    try:
        top_f = float(top)
        bottom_f = float(bottom)
        od_f = float(od)
        id_f = float(idv)
        peso_f = float(peso) if peso else None
        offset_f = float(offset_val) if offset_val is not None else 0.0
        
        if hole_val is not None and str(hole_val).strip() != "":
            hole_f = float(hole_val)
        else:
            hole_f = float(recommended_hole_od(od_f)) if not es_open_hole else None

    except Exception:
        return data_actual, data_actual, "Valores numéricos inválidos."

    nominal_clean = (nominal or "").strip()
    if nominal_clean.lower() == "custom" or not nominal_clean:
        nominal_clean = f'{od_f:.3f}"'

    nuevo = {
        "tipo": tipo,
        "sarta_id": "", # <--- Valor vacío por defecto (ya no hay input manual)
        "nominal": nominal_clean,
        "peso_lbft": peso_f,
        "metalurgia": "" if es_open_hole else (metalurgia or ""),
        "rosca": "" if es_open_hole else (rosca or ""),
        "od_pulg": od_f,
        "id_pulg": id_f,
        "hole_od_pulg": hole_f,
        "top": top_f,
        "bottom": bottom_f,
        "label_offset": offset_f,
        "bottom_type": bottom_type_val or "shoe",
    }

    data_nueva = list(data_actual)
    data_nueva.append(nuevo)
    
    unidad_prof = (unidades_data or {}).get("profundidad", "m")
    status = f"Tramo agregado: {tipo} ({top_f:.1f}–{bottom_f:.1f} {unidad_prof})."

    return data_nueva, data_nueva, status
# ------------------------------------------------------------------
# CALLBACK: Sincronizar edición de Tabla Casing -> Store -> Gráfico
# ------------------------------------------------------------------
@app.callback(
    Output("store-casing", "data", allow_duplicate=True),
    Input("tabla-casing", "data"),
    prevent_initial_call=True,
)
def sync_store_casing_table(data_table):
    """
    Si el usuario edita manualmente una celda en la tabla (ej. Offset),
    este callback guarda los cambios en el Store para que el gráfico se actualice.
    """
    return data_table or []

# ------------------------------------------------------------------
# CALLBACK: Combinar Tramos Seleccionados (Asignar mismo ID Sarta)
# ------------------------------------------------------------------
@app.callback(
    Output("tabla-casing", "data", allow_duplicate=True),
    Output("store-casing", "data", allow_duplicate=True),
    Output("casing-status", "children", allow_duplicate=True),
    Output("tabla-casing", "selected_rows"), # Para limpiar la selección
    
    Input("btn-combinar-casing", "n_clicks"),
    State("tabla-casing", "selected_rows"),
    State("tabla-casing", "data"),
    prevent_initial_call=True
)

def combinar_tramos_accion(n_clicks, selected_indices, data_actual):
    if not n_clicks or not selected_indices or not data_actual:
        raise PreventUpdate

    # 1. Generar un ID único para el grupo
    # Usamos el timestamp para asegurar que sea único cada vez
    import time
    nuevo_id_grupo = f"Sarta_{int(time.time())}"

    # 2. Actualizar los tramos seleccionados
    count = 0
    data_nueva = list(data_actual) # Copia para no modificar directo
    
    for idx in selected_indices:
        if 0 <= idx < len(data_nueva):
            # Asignar el ID de grupo a la columna 'sarta_id'
            data_nueva[idx]["sarta_id"] = nuevo_id_grupo
            count += 1

    msg = f"✅ {count} tramos combinados en el grupo '{nuevo_id_grupo}'."

    # Retornamos: Data actualizada (tabla), Data actualizada (store), Mensaje, Limpiar selección
    return data_nueva, data_nueva, msg, []
# ------------------------------------------------------------------
# CALLBACK: Actualizar Dropdown de Disparos (Casing + Tubing)
# ------------------------------------------------------------------
@app.callback(
    Output("sel-casing-disparo", "options"),
    Input("store-casing", "data"),
    Input("store-tubing", "data"),  # <--- AGREGAR ESTE INPUT
)
def actualizar_opciones_disparos(casing_data, tubing_data):
    options = []
    
    # 1. Agregar Casing
    if casing_data:
        for row in casing_data:
            nom = row.get("nominal") or f"Casing {row.get('od_pulg')}\""
            label = f"{row.get('tipo', 'Casing')} {nom}".strip()
            options.append({"label": label, "value": nom})

    # 2. Agregar Tubing
    if tubing_data:
        for row in tubing_data:
            nom = row.get("nominal") or ""
            sarta = row.get("string") or "Primaria"
            label = f"Tubing {nom} ({sarta})".strip()
            # Usamos el nominal como valor (o label si prefieres unicidad)
            options.append({"label": label, "value": nom})
            
    return options

# 2. Agregar y Borrar Disparos

# ==========================================================
# 4.3 · Tubing (librería + agregar a tabla)
# ==========================================================
@app.callback(
    Output("store-disparos", "data"),
    Output("tabla-disparos", "data"),
    Output("top-disparo", "value"),
    Output("bot-disparo", "value"),
    Input("btn-add-disparo", "n_clicks"),
    Input("tabla-disparos", "data_previous"), 
    State("sel-casing-disparo", "value"),
    State("top-disparo", "value"),
    State("bot-disparo", "value"),
    State("sel-tipo-intervencion", "value"),
    # --- NUEVOS STATES ---
    State("disp-fig-offset", "value"),
    State("disp-label-offset", "value"),
    # ---------------------
    State("store-disparos", "data"),
    State("tabla-disparos", "data"),
    prevent_initial_call=True,
)
def administrar_disparos(n_add, prev_data, sarta_sel, top, bot, tipo_int, fig_off, lbl_off, store_data, table_data):
    ctx = callback_context
    if not ctx.triggered:
        return no_update

    trigger_id = ctx.triggered[0]["prop_id"].split(".")[0]
    store_data = store_data or []

    # A) Borrar / Editar tabla directamente
    if trigger_id == "tabla-disparos":
        if prev_data is None: return no_update
        return table_data, table_data, no_update, no_update

    # B) Agregar desde formulario
    if trigger_id == "btn-add-disparo":
        if not sarta_sel or top is None:
            return no_update 
        
        bot_final = float(bot) if bot is not None else (float(top) + 1.0)
        
        label_tipo = "Disparo"
        if tipo_int == "cemento": label_tipo = "Tapón Cemento"
        elif tipo_int == "hierro": label_tipo = "Tapón Mecánico"
        elif tipo_int == "puncher": label_tipo = "Puncher"
            
        try:
            nuevo = {
                "sarta": sarta_sel,
                "top": float(top),
                "bottom": bot_final,
                "tipo_int": label_tipo,
                "raw_type": tipo_int,
                # --- GUARDAR OFFSETS ---
                "fig_offset": float(fig_off) if fig_off is not None else 0.0,
                "label_offset": float(lbl_off) if lbl_off is not None else 0.0,
            }
            store_data.append(nuevo)
            return store_data, store_data, "", "" 
        except:
            return no_update

    return store_data, store_data, no_update, no_update
    
# ------------------------------------------------------------------
# CORRECCIÓN: Manejo de Tubing con Dropdown (Opciones y Valores)
# ------------------------------------------------------------------

# 1. Cuando cambia el Nominal -> Llena las opciones de PESO y pone el OD
@app.callback(
    Output("tubing-peso", "options"), # Actualiza la lista desplegable
    Output("tubing-peso", "value"),   # Resetea el valor seleccionado
    Output("tubing-od", "value"),     # Pone el OD automático
    Input("tubing-nominal", "value"),
    prevent_initial_call=True,
)
def actualizar_opciones_tubing(nominal_sel):
    if not nominal_sel or nominal_sel == "custom" or TUBING_LIB.empty:
        # Si no hay selección, limpia todo
        return [], None, None

    # Filtrar la librería por el nominal seleccionado
    df = TUBING_LIB[TUBING_LIB["nominal_size"].astype(str) == str(nominal_sel)]
    
    if df.empty:
        return [], None, None

    # a) Crear lista de pesos únicos disponibles
    pesos = sorted(df["weight_lbft"].unique())
    opciones_peso = [{"label": str(p), "value": p} for p in pesos]

    # b) Obtener OD (tomamos el primero, ya que suele ser constante por nominal)
    try:
        od_val = float(df.iloc[0]["od_in"])
    except:
        od_val = None

    # Retorna: Opciones de peso, None (para limpiar selección previa), y el OD
    return opciones_peso, None, od_val


# 2. Cuando cambia el PESO -> Calcula el ID
@app.callback(
    Output("tubing-id", "value"),
    Input("tubing-peso", "value"),
    State("tubing-nominal", "value"),
    prevent_initial_call=True,
)
def actualizar_id_tubing(peso_sel, nominal_sel):
    if not peso_sel or not nominal_sel or TUBING_LIB.empty:
        return no_update # No hacer nada si falta info

    # Buscar la fila exacta que coincida en Nominal y Peso
    df = TUBING_LIB[
        (TUBING_LIB["nominal_size"].astype(str) == str(nominal_sel)) & 
        (TUBING_LIB["weight_lbft"] == float(peso_sel))
    ]
    
    if df.empty:
        return no_update

    try:
        # Retornar el ID correspondiente a ese peso
        return float(df.iloc[0]["id_in"])
    except:
        return no_update

@app.callback(
    Output("tabla-tubing", "data", allow_duplicate=True),
    Output("store-tubing", "data", allow_duplicate=True),
    Output("tubing-status", "children"),
    Input("btn-agregar-tubing", "n_clicks"),
    
    # --- NUEVO STATE ---
    State("tubing-tipo", "value"),
    # -------------------
    
    State("tubing-nominal", "value"),
    State("tubing-peso", "value"),
    State("tubing-metalurgia", "value"),
    State("tubing-rosca", "value"),
    State("tubing-string", "value"),
    State("tubing-od", "value"),
    State("tubing-id", "value"),
    State("tubing-top", "value"),
    State("tubing-bottom", "value"),
    State("tabla-tubing", "data"),
    State("store-tubing", "data"),
    State("store-unidades", "data"),
    prevent_initial_call=True,
)
def agregar_tubing(
    n_clicks,
    tipo_tubing_val, # <--- Recibir argumento
    nominal, peso, metalurgia, rosca, terminacion, od, idv, top, bottom,
    data_actual, store_tubing, unidades_data,
):
    if not n_clicks:
        raise PreventUpdate

    # ... (validaciones iguales) ...
    errores = []
    if od is None: errores.append("OD")
    # ...

    if errores:
        return data_actual or [], store_tubing or [], "Faltan campos: " + ", ".join(errores)

    try:
        top_f = float(top)
        bottom_f = float(bottom)
    except:
        return data_actual or [], store_tubing or [], "Top/Bottom numéricos."

    nuevo = {
        "tipo": tipo_tubing_val or "tubing", # <--- Guardar el tipo
        "nominal": nominal or "",
        "peso_lbft": float(peso) if peso is not None else None,
        "metalurgia": metalurgia or "",
        "rosca": rosca or "",
        "string": terminacion or "",
        "od_pulg": float(od),
        "id_pulg": float(idv),
        "top": top_f,
        "bottom": bottom_f,
    }

    data_nueva = list(data_actual or [])
    data_nueva.append(nuevo)
    store_nuevo = data_nueva

    unidad_prof = (unidades_data or {}).get("profundidad", "m")
    status = f"Tramo agregado: {tipo_tubing_val} ({top_f:.1f}–{bottom_f:.1f} {unidad_prof})."

    return data_nueva, store_nuevo, status

# ==========================================================
# 4.4 · Anulares / Fluidos (densidad + agregar a tabla)
# ==========================================================

@app.callback(
    Output("anular-densidad", "value"),
    Input("anular-fluido", "value"),
)
def sugerir_densidad_desde_fluido(nombre_fluido):
    """Al seleccionar un fluido, propone densidad_ref_ppg desde la librería."""
    if not nombre_fluido or FLUIDOS_LIB.empty:
        return no_update

    df = FLUIDOS_LIB[FLUIDOS_LIB["nombre_fluido"].astype(str) == str(nombre_fluido)]
    if df.empty:
        return no_update

    row = df.iloc[0]
    try:
        dens_ref = float(row["densidad_ref_ppg"])
    except Exception:
        dens_ref = None

    return dens_ref


# ==========================================================
# Router de páginas (multipágina)
# ==========================================================

@app.callback(
    Output("page-content", "children"),
    Input("url", "pathname"),
)
def mostrar_pagina(pathname):
    # Página principal (con las 3 columnas)
    if pathname in ("/", None):
        return layout_principal()

    # Página sólo esquemático, para abrir en otra ventana/pantalla
    if pathname == "/esquematico":
        return layout_esquematico_flotante()

    # Cualquier otra ruta -> redirige a principal
    return layout_principal()


# ----------------------------------------------------------
# Utilidades para conservar fluido/densidad al detectar
# de nuevo los anulares
# ----------------------------------------------------------
def _clave_anular(row: dict) -> tuple:
    """Clave lógica única de un anular: outer/inner + top/bottom."""
    def _to_float(v, default=0.0):
        try:
            return round(float(v), 2)
        except Exception:
            return default

    outer_txt = (
        row.get("outer_string")
        or row.get("outer")
        or row.get("String externo")
        or ""
    )
    inner_txt = (
        row.get("inner_string")
        or row.get("inner")
        or row.get("String interno")
        or ""
    )

    # Usamos la misma normalización que en el esquemático
    outer_key = _normalizar_txt(outer_txt)
    inner_key = _normalizar_txt(inner_txt)

    top = _to_float(row.get("top") or row.get("Top"))
    bottom = _to_float(row.get("bottom") or row.get("Bottom"))

    return (outer_key, inner_key, top, bottom)


def _mezclar_anulares(anulares_prev, anulares_auto):
    """
    Mezcla anulares detectados automáticamente con los que ya existen
    en la tabla, conservando fluido y densidad cuando el anular ya
    estaba definido por el usuario.

    - anulares_prev: lista que viene de tabla-anulares (lo actual).
    - anulares_auto: lista nueva que regresa detectar_anulares_automaticos.
    """
    anulares_prev = anulares_prev or []
    anulares_auto = anulares_auto or []

    # Indexar los existentes por clave lógica
    prev_by_key = {}
    for r in anulares_prev:
        k = _clave_anular(r)
        prev_by_key[k] = r

    usados = set()
    resultado = []

    # 1) Recorremos los auto-detectados y copiamos fluido/densidad si ya existían
    for r in anulares_auto:
        k = _clave_anular(r)
        prev = prev_by_key.get(k)

        fila = dict(r)  # copia para no modificar el original

        if prev:
            # Conservar fluido y densidad definidos por el usuario
            if prev.get("fluido"):
                fila["fluido"] = prev["fluido"]
            if prev.get("densidad_ppg") not in (None, "", 0):
                fila["densidad_ppg"] = prev["densidad_ppg"]
        else:
            # Sólo en anulares NUEVOS ponemos este default
            if not fila.get("fluido"):
                fila["fluido"] = "Agua dulce"
            if "densidad_ppg" not in fila:
                fila["densidad_ppg"] = None

        resultado.append(fila)
        usados.add(k)

    # 2) Añadir anulares manuales que no aparecen en la detección automática
    for r in anulares_prev:
        k = _clave_anular(r)
        if k not in usados:
            resultado.append(r)

    return resultado

def preservar_fluidos_usuario(anulares_viejos, anulares_nuevos):
    """
    Toma la lista de anulares recién calculados (nuevos) y busca si
    el usuario ya había configurado fluidos/densidades para esos espacios
    en la lista anterior (viejos).
    """
    if not anulares_viejos:
        return anulares_nuevos

    # 1. Crear un "mapa" de lo que el usuario tenía configurado
    # Usamos la combinación (Outer + Inner) como clave única
    config_usuario = {}
    
    for fila in anulares_viejos:
        # Clave única: String Externo + String Interno
        k_outer = str(fila.get("outer_string", "")).strip()
        k_inner = str(fila.get("inner_string", "")).strip()
        
        if k_outer and k_inner:
            clave = (k_outer, k_inner)
            config_usuario[clave] = {
                "fluido": fila.get("fluido"),
                "densidad_ppg": fila.get("densidad_ppg"),
                "nombre": fila.get("nombre") # Opcional: conservar el nombre personalizado
            }

    # 2. Aplicar esa configuración a la nueva geometría
    resultado = []
    for nuevo in anulares_nuevos:
        k_outer = str(nuevo.get("outer_string", "")).strip()
        k_inner = str(nuevo.get("inner_string", "")).strip()
        clave = (k_outer, k_inner)

        # Si existe una configuración previa para este par de tuberías...
        if clave in config_usuario:
            datos_previos = config_usuario[clave]
            
            # ... restauramos el fluido y la densidad
            nuevo["fluido"] = datos_previos["fluido"]
            nuevo["densidad_ppg"] = datos_previos["densidad_ppg"]
            
            # Si quieres conservar el nombre que le puso el usuario:
            if datos_previos["nombre"]:
                nuevo["nombre"] = datos_previos["nombre"]
        
        resultado.append(nuevo)

    return resultado
    
@app.callback(
    Output("tabla-anulares", "data", allow_duplicate=True),
    Output("anulares-status", "children"),
    Input("btn-agregar-anular", "n_clicks"),
    Input("btn-detectar-anulares", "n_clicks"),
    Input("check-incluir-internos", "value"), 
    
    State("anular-nombre", "value"),
    State("anular-externo", "value"),
    State("anular-interno", "value"),
    State("anular-top", "value"),
    State("anular-bottom", "value"),
    State("anular-fluido", "value"),
    State("anular-densidad", "value"),
    
    State("tabla-anulares", "data"), 
    State("store-unidades", "data"),
    State("store-casing", "data"),
    State("store-tubing", "data"),
    prevent_initial_call=True,
)
def manejar_anulares(
    n_agregar, n_detectar, check_internos, 
    nombre, externo, interno, top, bottom, fluido, densidad,
    data_actual, unidades_data, casing_store, tubing_store,
):
    ctx = callback_context
    if not ctx.triggered:
        raise PreventUpdate

    trigger_id = ctx.triggered[0]["prop_id"].split(".")[0]
    data_actual = data_actual or []

    # --- CASO 1: DETECCIÓN AUTOMÁTICA ---
    if trigger_id == "btn-detectar-anulares" or trigger_id == "check-incluir-internos":
        incluir_int = True if (check_internos and "si" in check_internos) else False
        
        anulares_calculados = detectar_anulares_automaticos(
            casing_store, tubing_store, incluir_internos=incluir_int
        )
        
        if not anulares_calculados:
            return [], "No se detectaron anulares."

        anulares_finales = preservar_fluidos_usuario(data_actual, anulares_calculados)

        # --- ORDENAMIENTO ROBUSTO ---
        # 1. Por Profundidad (Top)
        # 2. Para desempatar mismos Tops: Intentamos extraer el diámetro del nombre "30"", "20""
        def sort_key_anular(row):
            top = float(row.get("top", 0) or 0)
            
            # Intentar extraer número del nombre del externo para ordenar de mayor a menor
            # Ej: "Casing 30"" -> 30.0
            try:
                import re
                outer_str = str(row.get("outer_string", ""))
                nums = re.findall(r"[-+]?\d*\.\d+|\d+", outer_str)
                diam = float(nums[0]) if nums else 0
            except: diam = 0
            
            # Retorna tupla: (Top ascendente, Diámetro descendente)
            # Usamos -diam para que sea descendente
            return (top, -diam)

        anulares_finales = sorted(anulares_finales, key=sort_key_anular)
        
        msg = f"Actualizado: {len(anulares_finales)} tramos ordenados."
        return anulares_finales, msg

    # --- CASO 2: AGREGAR MANUAL ---
    if trigger_id == "btn-agregar-anular":
        # ... (código de validación igual) ...
        try:
            top_f = float(top)
            bottom_f = float(bottom)
        except: return data_actual, "Error numérico"

        nuevo = {
            "nombre": nombre,
            "outer_string": externo or "",
            "inner_string": interno or "",
            "top": top_f,
            "bottom": bottom_f,
            "fluido": fluido,
            "densidad_ppg": float(densidad) if densidad else None,
            "tipo": "manual"
        }

        data_nueva = list(data_actual)
        data_nueva.append(nuevo)
        
        # Reordenar también al agregar manual
        def sort_key_simple(r): return float(r.get("top", 0) or 0)
        data_nueva = sorted(data_nueva, key=sort_key_simple)

        return data_nueva, f"Agregado: {nombre}"

    return data_actual, ""

@app.callback(
    Output("store-anulares", "data", allow_duplicate=True),
    Input("tabla-anulares", "data"),
    prevent_initial_call=True,
)
def sync_store_anulares(data_table):
    return data_table or []


# --- CALLBACK 1: Filtrar nombres según tipo ---
@app.callback(
    Output("acc-nombre", "options"),
    Input("acc-tipo", "value"),
    prevent_initial_call=True # <--- CRÍTICO para evitar errores de carga
)
def actualizar_opciones_acc_nombre(tipo_sel):
    """Filtra la lista de accesorios si se selecciona un tipo."""
    if ACCESORIOS_LIB.empty:
        return []
    
    df = ACCESORIOS_LIB.copy()
    
    # Si hay tipo seleccionado, filtramos
    if tipo_sel and "Tipo" in df.columns:
        df = df[df["Tipo"].astype(str).str.lower() == str(tipo_sel).lower()]
    
    # Si no quedan resultados o no hay columnas, retornar vacío
    if df.empty:
        return []

    col_nom = "Nombre_base" if "Nombre_base" in df.columns else df.columns[0]
    
    # Generar lista única y ordenada
    lista = sorted(df[col_nom].dropna().astype(str).unique().tolist())
    return [{"label": x, "value": x} for x in lista]


# --- CALLBACK 2: Autocompletar OD y Figura al elegir Nombre ---
@app.callback(
    Output("acc-od", "value"),
    Output("acc-figura", "value"),
    Input("acc-nombre", "value"),
    prevent_initial_call=True # <--- CRÍTICO
)
def autocompletar_accesorio(nombre_sel):
    if not nombre_sel or ACCESORIOS_LIB.empty:
        return no_update, no_update

    col_nom = "Nombre_base" if "Nombre_base" in ACCESORIOS_LIB.columns else ACCESORIOS_LIB.columns[0]
    
    # Buscar fila exacta
    row = ACCESORIOS_LIB[ACCESORIOS_LIB[col_nom].astype(str) == str(nombre_sel)]
    if row.empty:
        return no_update, no_update
    
    # Extraer valores
    try:
        od_val = float(row.iloc[0]["OD_pulg"])
    except:
        od_val = None
        
    fig_val = str(row.iloc[0].get("Figura_id", ""))
    
    return od_val, fig_val


# --- CALLBACK 3: Botón Agregar Accesorio (CORREGIDO: Nombre Opcional) ---
@app.callback(
    Output("tabla-accesorios", "data", allow_duplicate=True),
    Output("store-accesorios", "data", allow_duplicate=True),
    Output("accesorios-status", "children"),
    
    Input("btn-agregar-accesorio", "n_clicks"),
    
    State("acc-tipo", "value"),
    State("acc-nombre", "value"),
    State("acc-string", "value"),
    State("acc-prof", "value"),
    State("acc-od", "value"),
    State("acc-figura", "value"),
    # --- NUEVO STATE ---
    State("acc-fig-offset", "value"),
    State("acc-label-offset", "value"),
    State("acc-notas", "value"),
    # -------------------
    State("tabla-accesorios", "data"),
    State("store-unidades", "data"),
    prevent_initial_call=True
)
def agregar_accesorio(
    n_clicks, 
    tipo, nombre, string, prof, od, figura, 
    fig_offset_val, lbl_offset_val, notas, # <--- Nuevos argumentos
    data_actual, unidades_data
):
    if not n_clicks:
        raise PreventUpdate

    data_actual = data_actual or []
    unidad_prof = (unidades_data or {}).get("profundidad", "m")

    if prof is None:
        return no_update, no_update, "❌ Falta la Profundidad."

    try:
        prof_f = float(prof)
        od_f = float(od) if od is not None else None
        
        # --- PROCESAR OFFSETS ---
        off_fig = float(fig_offset_val) if fig_offset_val is not None else 0.0
        off_lbl = float(lbl_offset_val) if lbl_offset_val is not None else 0.0

    except ValueError:
        return no_update, no_update, "❌ Valores numéricos inválidos."

    nombre_final = nombre if nombre else (tipo if tipo else "Accesorio")

    nuevo = {
        "nombre": nombre_final,
        "tipo": tipo or "Varios",
        "string": string or "Superior",
        "prof_m": prof_f,
        "od_pulg": od_f,
        "figura_id": figura or "",
        "fig_offset": off_fig,     # <--- Guardar Offset Figura
        "label_offset": off_lbl,   # <--- Guardar Offset Etiqueta
        "notas": notas or ""
    }

    data_nueva = list(data_actual)
    data_nueva.append(nuevo)
    
    msg = f"✅ Agregado: {nombre_final} a {prof_f} {unidad_prof}"
    return data_nueva, data_nueva, msg

@app.callback(
    Output("store-accesorios", "data", allow_duplicate=True),
    Input("tabla-accesorios", "data"),
    prevent_initial_call=True,
)
def sync_store_accesorios_from_table(data_rows):
    """Sincroniza el Store cuando se edita la tabla manualmente."""
    return data_rows or []

# ----------------------------------------------------------
# Paneles auxiliares para Guardar / Abrir documento
# ----------------------------------------------------------
def _panel_guardar(nombre_sugerido: str | None = None):
    return dbc.Alert(
        html.Div(
            [
                html.Span("Nombre del documento:", className="me-2"),
                dbc.Input(
                    id="input-doc-nombre",
                    value=nombre_sugerido or "",
                    placeholder="Ej. Mulach36_EasySchec",
                    size="sm",
                    style={
                        "maxWidth": "260px",
                        "display": "inline-block",
                        "marginRight": "0.5rem",
                    },
                ),
                dbc.Button(
                    "Guardar",
                    id="btn-doc-guardar-confirmar",
                    color="primary",
                    size="sm",
                    className="me-1",
                ),
                dbc.Button(
                    "Cancelar",
                    id="btn-doc-guardar-cancelar",
                    color="secondary",
                    outline=True,
                    size="sm",
                ),
            ],
            className="d-flex align-items-center flex-wrap",
        ),
        color="light",
        className="mt-1 mb-1 py-2",
    )


def _panel_abrir(lista_archivos):
    """Panel para seleccionar y abrir un documento existente."""
    if not lista_archivos:
        return dbc.Alert(
            "No hay documentos guardados en la carpeta de proyectos.",
            color="warning",
            className="mt-1 mb-1 py-2",
        )

    opciones = [{"label": f, "value": f} for f in lista_archivos]

    return dbc.Alert(
        html.Div(
            [
                html.Span("Selecciona un documento:", className="me-2"),
                dcc.Dropdown(
                    id="selector-doc-archivo",
                    options=opciones,
                    placeholder="Elige archivo...",
                    style={
                        "width": "260px",
                        "display": "inline-block",
                        "marginRight": "0.5rem",
                    },
                ),
                dbc.Button(
                    "Abrir",
                    id="btn-doc-abrir-confirmar",
                    color="dark",
                    size="sm",
                    className="me-1",
                ),
                dbc.Button(
                    "Cancelar",
                    id="btn-doc-abrir-cancelar",
                    color="secondary",
                    outline=True,
                    size="sm",
                ),
            ],
            className="d-flex align-items-center flex-wrap",
        ),
        color="light",
        className="mt-1 mb-1 py-2",
    )

from dash import no_update, callback_context
from dash.exceptions import PreventUpdate


# ==========================================================
# 4.x · GESTIÓN DE DOCUMENTOS (Nuevo / Abrir / Guardar) - CORREGIDO
# ==========================================================

# ---------------------------------------------------
# FUNCIONES AUXILIARES PARA GESTIÓN DE ARCHIVOS
# (Pega esto justo antes de los callbacks de la Sección 4.x)
# ---------------------------------------------------

def _listar_archivos_proyecto():
    """Devuelve una lista simple de nombres de archivo .json en la carpeta proyectos."""
    if not os.path.isdir(PROJECTS_DIR):
        return []
    return [
        f for f in os.listdir(PROJECTS_DIR)
        if f.lower().endswith(".json")
    ]

def _cargar_archivo_proyecto(nombre_archivo):
    """Carga el contenido JSON de un archivo específico."""
    ruta = os.path.join(PROJECTS_DIR, nombre_archivo)
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[EasySchec] Error al cargar {ruta}: {e}")
        return None

@app.callback(
    Output("descarga-json", "data"),
    Input("btn-exportar-json", "n_clicks"),
    
    # Estados de TODOS los datos
    State("store-datos-pozo", "data"),
    State("store-elevacion", "data"),
    State("store-casing", "data"),
    State("store-tubing", "data"),
    State("store-anulares", "data"),
    State("store-accesorios", "data"),
    State("store-disparos", "data"),
    State("store-unidades", "data"),
    State("store-warnings", "data"),
    State("store-anotaciones", "data"),
    State("store-documento", "data"),
    prevent_initial_call=True
)
def descargar_respaldo_json(n_clicks, datos_pozo, elevacion, casing, tubing, anulares, accesorios, disparos, unidades, warnings, anotaciones, doc_meta):
    if not n_clicks:
        return no_update
    
    # Obtener nombre del pozo o usar default
    nombre_base = (datos_pozo or {}).get("pozo_nombre", "Proyecto_EasySchec")
    nombre_archivo = f"{nombre_base}_Respaldo.json"

    # Reutilizamos la función constructora
    payload = _build_project_payload(
        nombre=nombre_base,
        datos_pozo=datos_pozo,
        casing=casing,
        tubing=tubing,
        anulares=anulares,
        accesorios=accesorios,
        disparos=disparos,
        unidades=unidades,
        warnings=warnings,
        anotaciones=anotaciones,
        elevacion=elevacion
    )
    
    # Convertir a string JSON y enviar
    return dict(content=json.dumps(payload, indent=2, ensure_ascii=False), filename=nombre_archivo)

# ---------------------------------------------------
# 1. Lógica para botón "NUEVO"
# ---------------------------------------------------
@app.callback(
    # Reiniciar todos los stores a vacío
    Output("store-datos-pozo", "data", allow_duplicate=True),
    Output("store-casing", "data", allow_duplicate=True),
    Output("store-tubing", "data", allow_duplicate=True),
    Output("store-anulares", "data", allow_duplicate=True),
    Output("store-accesorios", "data", allow_duplicate=True),
    Output("store-disparos", "data", allow_duplicate=True),
    Output("store-elevacion", "data", allow_duplicate=True),
    Output("store-unidades", "data", allow_duplicate=True),
    Output("store-warnings", "data", allow_duplicate=True),
    Output("store-anotaciones", "data", allow_duplicate=True),
    Output("store-documento", "data", allow_duplicate=True),
    Output("document-status", "children", allow_duplicate=True),
    
    Input("doc-menu-nuevo", "n_clicks"),
    prevent_initial_call=True
)
def nuevo_documento(n_clicks):
    if not n_clicks:
        raise PreventUpdate
    
    # Retornar estructuras vacías
    return (
            {}, # datos_pozo
            [], # casing
            [], # tubing
            [], # anulares
            [], # accesorios
            {}, # elevacion
            [], # disparos (IMPORTANTE: Enviar lista vacía)
            {"profundidad": "m"}, # unidades
            [], # warnings
            [], # anotaciones
            {"filename": None, "nombre": None}, # documento
            "Nuevo documento iniciado." # status
        )

# ---------------------------------------------------
# 2. Lógica para menú "ABRIR" (Mostrar panel)
# ---------------------------------------------------
# ---------------------------------------------------
# 2. Lógica para menú "ABRIR" (Solo mostrar panel)
# ---------------------------------------------------
@app.callback(
    # Solo controlamos la visibilidad (style), NO el contenido (children)
    Output("panel-abrir-doc", "style", allow_duplicate=True), 
    Input("doc-menu-abrir", "n_clicks"),
    prevent_initial_call=True
)
def mostrar_panel_abrir(n_clicks):
    if not n_clicks:
        raise PreventUpdate
    
    # Simplemente hacemos visible el panel que ya contiene el dcc.Upload
    return {"display": "block"}

# ---------------------------------------------------
# 3. Lógica para botón "CARGAR" (Ejecutar carga)
# ---------------------------------------------------
@app.callback(
    Output("store-datos-pozo", "data", allow_duplicate=True),
    Output("store-casing", "data", allow_duplicate=True),
    Output("store-tubing", "data", allow_duplicate=True),
    Output("store-anulares", "data", allow_duplicate=True),
    Output("store-accesorios", "data", allow_duplicate=True),
    Output("store-unidades", "data", allow_duplicate=True),
    Output("store-anotaciones", "data", allow_duplicate=True),
    Output("store-documento", "data", allow_duplicate=True),
    Output("store-disparos", "data", allow_duplicate=True),
    Output("store-elevacion", "data", allow_duplicate=True),
    Output("document-status", "children", allow_duplicate=True),
    Output("panel-abrir-doc", "style", allow_duplicate=True), # Ocultar panel
    
    # --- CAMBIO DE INPUT: Ahora es el contenido del Upload ---
    Input("upload-proyecto", "contents"),
    State("upload-proyecto", "filename"),
    # -------------------------------------------------------
    prevent_initial_call=True
)

def cargar_proyecto_accion(contents, filename):
    if not contents:
        raise PreventUpdate

    # 1. Decodificar el archivo subido
    try:
        content_type, content_string = contents.split(',')
        decoded = base64.b64decode(content_string)
        
        # Convertir bytes a diccionario Python
        data = json.loads(decoded.decode('utf-8'))
        
    except Exception as e:
        return [no_update]*10 + [f"❌ Error al procesar archivo: {e}", no_update]
    
    # 2. Extraer datos (Igual que antes)
    meta = {"filename": filename, "nombre": data.get("nombre", filename)}
    
    return (
        data.get("datos_pozo", {}),
        data.get("casing", []),
        data.get("tubing", []),
        data.get("anulares", []),
        data.get("accesorios", []),
        data.get("unidades", {"profundidad": "m"}),
        data.get("anotaciones", []),
        meta,
        data.get("disparos", []),
        data.get("elevacion", {}),
        f"✅ Proyecto cargado: {filename}",
        {"display": "none"} # Cierra el panel
    )

# ---------------------------------------------------
# 4. Lógica para menú "GUARDAR" (Decidir si guardar directo o pedir nombre)
# ---------------------------------------------------
@app.callback(
    Output("panel-guardar-doc", "children", allow_duplicate=True),
    Output("document-status", "children", allow_duplicate=True),
    Output("store-documento", "data", allow_duplicate=True),
    
    Input("doc-menu-guardar", "n_clicks"),
    State("store-documento", "data"),
    State("store-datos-pozo", "data"),
    State("store-casing", "data"),
    State("store-tubing", "data"),
    State("store-anulares", "data"),
    State("store-accesorios", "data"),
    State("store-disparos", "data"),
    State("store-unidades", "data"),
    State("store-warnings", "data"),
    State("store-anotaciones", "data"),
    State("store-elevacion", "data"),
    prevent_initial_call=True
)
def menu_guardar_logic(n_clicks, doc_meta, datos_pozo, casing, tubing, anulares, accesorios, disparos, unidades, warnings, anotaciones, elevacion_store):
    if not n_clicks:
        raise PreventUpdate
        
    doc_meta = doc_meta or {}
    filename = doc_meta.get("filename")
    
    # CASO A: Ya tiene nombre de archivo -> GUARDADO RÁPIDO
    if filename:
        payload = _build_project_payload(
            doc_meta.get("nombre", "Proyecto"), datos_pozo, casing, tubing, anulares, accesorios, disparos, unidades, warnings, anotaciones, elevacion=elevacion_store
        )
        try:
            ruta = os.path.join(PROJECTS_DIR, filename)
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            return "", f"Guardado rápido exitoso: {filename}", no_update
        except Exception as e:
            return "", f"Error al guardar: {e}", no_update

    # CASO B: No tiene nombre -> MOSTRAR PANEL DE NOMBRE Y METADATOS
    sugerencia = (datos_pozo or {}).get("pozo_nombre", "Nuevo_Proyecto")
    
    panel = dbc.Card([
        dbc.CardHeader("Guardar proyecto nuevo", className="fw-bold bg-primary text-white"),
        dbc.CardBody([
            dbc.Label("Nombre del archivo/proyecto:", className="fw-bold"),
            dbc.Input(id="input-doc-nombre", value=sugerencia, className="mb-3"),
            
            # --- AGREGAMOS LOS CAMPOS FALTANTES AQUÍ ---
            dbc.Label("Autor / Ingeniero:", className="small"),
            dbc.Input(id="input-doc-autor", placeholder="Tu nombre...", size="sm", className="mb-2"),
            
            dbc.Label("Notas de la versión:", className="small"),
            dbc.Textarea(id="input-doc-notas", placeholder="Notas iniciales...", size="sm", className="mb-3", style={"height": "80px"}),
            # -------------------------------------------

            dbc.Button("Confirmar Guardar", id="btn-confirmar-guardar", color="success", className="w-100")
        ])
    ], className="mt-2 shadow")
    
    return panel, "Esperando nombre para guardar...", no_update

# ---------------------------------------------------
# 5. Lógica para botón "CONFIRMAR GUARDAR" (Guardar Nuevo)
# ---------------------------------------------------
@app.callback(
    Output("store-documento", "data", allow_duplicate=True),
    Output("document-status", "children", allow_duplicate=True),
    Output("panel-guardar-doc", "children", allow_duplicate=True),
    
    Input("btn-confirmar-guardar", "n_clicks"),
    
    State("input-doc-nombre", "value"),
    # --- NUEVOS STATES ---
    State("input-doc-autor", "value"),
    State("input-doc-notas", "value"),
    # ---------------------
    
    State("store-datos-pozo", "data"),
    State("store-casing", "data"),
    State("store-tubing", "data"),
    State("store-anulares", "data"),
    State("store-accesorios", "data"),
    State("store-disparos", "data"),
    State("store-unidades", "data"),
    State("store-warnings", "data"),
    State("store-anotaciones", "data"),
    prevent_initial_call=True
)
def confirmar_guardar_accion(
    n_clicks, 
    nombre_input, 
    autor_val, notas_val, # <--- Argumentos nuevos
    datos_pozo, casing, tubing, anulares, accesorios, disparos, unidades, warnings, anotaciones
):
    if not n_clicks or not nombre_input:
        raise PreventUpdate

    # 1. Inyectar metadatos en 'datos_pozo' antes de guardar
    datos_pozo = datos_pozo or {}
    if autor_val:
        datos_pozo["meta_autor"] = autor_val
    if notas_val:
        datos_pozo["meta_notas"] = notas_val
    # ------------------------------------------------------

    # Generar nombre de archivo
    filename = _generar_nombre_archivo(nombre_input)
    
    # Construir payload (Pasamos el 'datos_pozo' actualizado)
    payload = _build_project_payload(
        nombre_input, datos_pozo, casing, tubing, anulares, accesorios, disparos, unidades, warnings, anotaciones, {} # (Ojo: faltaba 'elevacion' en tu versión anterior, agrégalo si ya tienes el store)
    )
    
    try:
        path = _guardar_archivo_proyecto(payload, filename)
        new_meta = {"filename": filename, "nombre": nombre_input}
        return new_meta, f"✅ Guardado como: {filename}", "" # Limpia el panel
    except Exception as e:
        return no_update, f"❌ Error: {e}", no_update
# ---------------------------------------------------
# 6. Lógica para "Guardar Como" (Con Metadatos)
# ---------------------------------------------------
@app.callback(
    Output("panel-guardar-doc", "children", allow_duplicate=True),
    Input("doc-menu-guardar-como", "n_clicks"),
    prevent_initial_call=True
)
def menu_guardar_como(n_clicks):
    if not n_clicks:
        raise PreventUpdate
        
    panel = dbc.Card([
        dbc.CardHeader("Guardar copia como...", className="fw-bold bg-info text-white"),
        dbc.CardBody([
            # Campo Nombre
            dbc.Label("Nombre del nuevo archivo:", className="fw-bold"),
            dbc.Input(id="input-doc-nombre", placeholder="Ej. PozoX_Rev1...", className="mb-3"),
            
            # --- NUEVOS CAMPOS ---
            dbc.Label("Autor / Ingeniero:", className="small"),
            dbc.Input(id="input-doc-autor", placeholder="Tu nombre...", size="sm", className="mb-2"),
            
            dbc.Label("Notas de la versión:", className="small"),
            dbc.Textarea(id="input-doc-notas", placeholder="Ej. Se cambió la profundidad de asentamiento...", size="sm", className="mb-3", style={"height": "80px"}),
            # ---------------------

            dbc.Button("Confirmar Guardar Copia", id="btn-confirmar-guardar", color="info", className="w-100")
        ])
    ], className="mt-2 shadow")
    return panel

# ---------------------------------------------------
# 7. Lógica para EXPORTAR
# ---------------------------------------------------
import io # Necesario para crear el archivo en memoria

# ==========================================================
# FIN SECCIÓN GESTIÓN DOCUMENTOS
# ==========================================================
import io

@app.callback(
    Output("descarga-excel", "data"),
    Input("btn-exportar-excel", "n_clicks"),
    State("store-datos-pozo", "data"),
    State("store-elevacion", "data"),
    State("store-casing", "data"),
    State("store-tubing", "data"),
    State("store-accesorios", "data"),
    State("store-disparos", "data"),
    State("store-anulares", "data"),
    prevent_initial_call=True
)
def generar_reporte_excel(n_clicks, datos_pozo, elevacion, casing, tubing, accesorios, disparos, anulares):
    if not n_clicks:
        return no_update

    # Crear un buffer en memoria
    output = io.BytesIO()
    
    # Usar ExcelWriter
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        
        # --- HOJA 1: RESUMEN POZO ---
        # Combinamos datos generales y elevación
        datos_grales = datos_pozo or {}
        datos_elev = elevacion or {}
        
        # Convertimos diccionario a DataFrame vertical
        resumen = {**datos_grales, **datos_elev}
        df_resumen = pd.DataFrame(list(resumen.items()), columns=["Variable", "Valor"])
        df_resumen.to_excel(writer, sheet_name='Datos Generales', index=False)
        
        # --- HOJA 2: ESTADO MECÁNICO ---
        if casing:
            df_casing = pd.DataFrame(casing)
            # Seleccionar columnas útiles
            cols_c = ["tipo", "nominal", "od_pulg", "id_pulg", "peso_lbft", "metalurgia", "rosca", "top", "bottom", "sarta_id"]
            # Filtrar solo las que existan en los datos
            cols_existentes = [c for c in cols_c if c in df_casing.columns]
            df_casing[cols_existentes].to_excel(writer, sheet_name='Casing_Liner', index=False)
            
        if tubing:
            df_tubing = pd.DataFrame(tubing)
            cols_t = ["nominal", "od_pulg", "id_pulg", "peso_lbft", "metalurgia", "rosca", "top", "bottom", "string"]
            cols_existentes = [c for c in cols_t if c in df_tubing.columns]
            df_tubing[cols_existentes].to_excel(writer, sheet_name='Tubing', index=False)

        # --- HOJA 3: ACCESORIOS E INTERVENCIONES ---
        if accesorios:
            df_acc = pd.DataFrame(accesorios)
            cols_a = ["nombre", "tipo", "od_pulg", "prof_m", "string", "notas"]
            cols_existentes = [c for c in cols_a if c in df_acc.columns]
            df_acc[cols_existentes].to_excel(writer, sheet_name='Accesorios', index=False)

        if disparos:
            df_disp = pd.DataFrame(disparos)
            cols_d = ["tipo_int", "sarta", "top", "bottom"]
            cols_existentes = [c for c in cols_d if c in df_disp.columns]
            df_disp[cols_existentes].to_excel(writer, sheet_name='Intervenciones', index=False)

        # --- HOJA 4: VOLÚMENES ---
        if anulares:
            df_vol = pd.DataFrame(anulares)
            cols_v = ["nombre", "outer_string", "inner_string", "top", "bottom", "fluido", "densidad_ppg", "vol_bbl"]
            # Nota: vol_bbl puede no estar en el store si se calcula al vuelo en la tabla, 
            # si quieres recalcularlo aquí deberías replicar la lógica de volumen. 
            # Por simplicidad exportamos lo que hay en el store.
            cols_existentes = [c for c in cols_v if c in df_vol.columns]
            df_vol[cols_existentes].to_excel(writer, sheet_name='Anulares_Fluidos', index=False)

    # Preparar descarga
    val = output.getvalue()
    nombre_archivo = f"Reporte_EasySchec_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    
    return dcc.send_bytes(val, nombre_archivo)

# ==========================================================
# Callback de anotaciones
# ==========================================================

@app.callback(
    Output("tabla-anotaciones", "data", allow_duplicate=True),
    Output("annot-status", "children"),
    Input("btn-agregar-annot", "n_clicks"),
    State("annot-tipo", "value"),
    State("annot-prof", "value"),
    State("annot-texto", "value"),
    State("tabla-anotaciones", "data"),
    State("store-unidades", "data"),
    prevent_initial_call=True,
)
def agregar_anotacion(
    n_clicks,
    tipo,
    prof,
    texto,
    data_actual,
    unidades_data,
):
    if not n_clicks:
        raise PreventUpdate

    if prof is None:
        return data_actual or [], "Debe indicar la profundidad."

    try:
        prof_f = float(prof)
    except Exception:
        return data_actual or [], "La profundidad debe ser numérica."

    tipo = (tipo or "texto").lower()
    texto = (texto or "").strip()

    nueva = {
        "tipo": tipo,
        "prof": prof_f,
        "texto": texto,
    }

    data_nueva = list(data_actual or [])
    data_nueva.append(nueva)

    unidad_prof = (unidades_data or {}).get("profundidad", "m")
    msg = f"Anotación '{tipo}' agregada a {prof_f:.1f} {unidad_prof}."
    return data_nueva, msg


@app.callback(
    Output("store-anotaciones", "data", allow_duplicate=True),
    Input("tabla-anotaciones", "data"),
    prevent_initial_call=True,
)
def sync_store_anotaciones(data_table):
    return data_table or []

@app.callback(
    Output("tabla-anulares", "dropdown"),
    Output("anular-externo", "options"),
    Output("anular-interno", "options"),
    Input("store-casing", "data"),
    Input("store-tubing", "data"),
    Input("store-anulares", "data"),
)
def actualizar_dropdown_anulares(casing_store, tubing_store, anulares_store):
    
    # 1. Generar lista de Fluidos (Igual que en el layout)
    if 'NOMBRES_FLUIDOS' in globals() and NOMBRES_FLUIDOS:
        lista_base = NOMBRES_FLUIDOS
    else:
        lista_base = ["Agua dulce", "Agua salada", "Lodo base agua", "Lodo base aceite", "Diesel", "Nitrogeno", "Espuma", "Cemento"]
    
    opciones_fluidos = [{"label": str(f), "value": str(f)} for f in sorted(lista_base)]

    # 2. Construir opciones de Sartas (Casing + Tubing + Agujero)
    opciones_pairs = []

    # A) AGUJERO
    opciones_pairs.append(("Agujero (Open Hole)", "Agujero"))

    # B) CASING / LINER
    for row in (casing_store or []):
        nominal = str(row.get("nominal") or "").strip()
        tipo = str(row.get("tipo") or "").strip().capitalize()
        if nominal:
            # Opción Nueva
            full_label = f"{tipo} {nominal}" if tipo else nominal
            opciones_pairs.append((full_label, full_label))
            # Opción Vieja (para compatibilidad)
            if full_label != nominal:
                opciones_pairs.append((f"{nominal} (Nominal)", nominal))

    # C) TUBING
    for row in (tubing_store or []):
        nominal = str(row.get("nominal") or "").strip()
        string = str(row.get("string") or "").strip().capitalize()
        if nominal:
            label_full = f"Tubing {nominal} ({string})" if string else f"Tubing {nominal}"
            opciones_pairs.append((label_full, label_full))
            if label_full != nominal:
                opciones_pairs.append((f"{nominal} (Nominal)", nominal))

    # Eliminar duplicados manteniendo el orden
    unique_options = {}
    for label, val in opciones_pairs:
        unique_options[val] = label 

    opciones_sartas = [{"label": lbl, "value": val} for val, lbl in unique_options.items()]
    opciones_sartas = sorted(opciones_sartas, key=lambda x: x["label"])

    # 3. Construir el mapa de dropdowns para la tabla
    dropdown_map = {
        # --- AQUÍ ESTÁ LA CLAVE: Pasamos las opciones de fluidos ---
        "fluido": {"options": opciones_fluidos},
        # -----------------------------------------------------------
        "outer_string": {"options": opciones_sartas},
        "inner_string": {"options": opciones_sartas},
    }

    return dropdown_map, opciones_sartas, opciones_sartas



# ==========================================================
# 4.6 · Advertencias básicas (coherencia de profundidades)
# ==========================================================

@app.callback(
    Output("panel-warnings", "children"),
    Input("store-casing", "data"),
    Input("store-tubing", "data"),
    Input("store-anulares", "data"),
    Input("store-accesorios", "data"),
    State("store-unidades", "data"),
)
def actualizar_warnings(casing_data, tubing_data, anulares_data, accesorios_data, unidades_data):
    """Genera advertencias de coherencia (Top < Bottom, solapes, etc.)."""
    unidad_prof = (unidades_data or {}).get("profundidad", "m")
    warnings = []

    # Asegurar listas
    casing_data = casing_data or []
    tubing_data = tubing_data or []
    anulares_data = anulares_data or []
    accesorios_data = accesorios_data or []

    # --- Top < Bottom básicos ---
    for i, row in enumerate(casing_data):
        try:
            top = float(row.get("top", 0))
            bottom = float(row.get("bottom", 0))
        except Exception:
            continue
        if top >= bottom:
            warnings.append(
                f"[Casing/Liner fila {i+1}] Top ({top:.1f} {unidad_prof}) "
                f"no es menor que Bottom ({bottom:.1f} {unidad_prof})."
            )

    for i, row in enumerate(tubing_data):
        try:
            top = float(row.get("top", 0))
            bottom = float(row.get("bottom", 0))
        except Exception:
            continue
        if top >= bottom:
            warnings.append(
                f"[Tubing fila {i+1}] Top ({top:.1f} {unidad_prof}) "
                f"no es menor que Bottom ({bottom:.1f} {unidad_prof})."
            )

    for i, row in enumerate(anulares_data):
        try:
            top = float(row.get("top", 0))
            bottom = float(row.get("bottom", 0))
        except Exception:
            continue
        if top >= bottom:
            warnings.append(
                f"[Anular fila {i+1}] Top ({top:.1f} {unidad_prof}) "
                f"no es menor que Bottom ({bottom:.1f} {unidad_prof})."
            )

    # --- Solapes por diámetro / string ---
    warnings.extend(
        add_overlap_warnings(
            casing_data,
            lambda r: (
                (r.get("tipo") or "").strip(),
                (r.get("nominal") or "").strip(),
            ),
            "Casing/Liner",
            unidad_prof,
        )
    )

    warnings.extend(
        add_overlap_warnings(
            tubing_data,
            lambda r: (
                (r.get("string") or "").strip(),
                (r.get("nominal") or "").strip(),
            ),
            "Tubing",
            unidad_prof,
        )
    )

    if not warnings:
        return dbc.Alert(
            "Sin advertencias de coherencia básicas.",
            color="success",
            dismissable=False,
            style={"fontSize": "0.8rem", "padding": "0.35rem 0.5rem"},
        )

    return dbc.Alert(
        [
            html.Strong("Advertencias de coherencia:"), html.Br(),
            html.Ul([html.Li(w) for w in warnings], style={"marginBottom": 0}),
        ],
        color="warning",
        dismissable=True,
        style={"fontSize": "0.8rem", "padding": "0.35rem 0.5rem"},
    )

@app.callback(
    Output("modal-exportar", "is_open"),
    Input("doc-menu-exportar", "n_clicks"),
    Input("btn-cerrar-exportar", "n_clicks"),
    State("modal-exportar", "is_open"),
)
def toggle_modal_exportar(n1, n2, is_open):
    if n1 or n2:
        return not is_open
    return is_open


def add_overlap_warnings(tramos, key_getter, label_prefix, unidad_prof):
    """
    Detecta solapes entre tramos que comparten la misma clave lógica
    (por ejemplo: mismo tipo+nominal para casing/liner o mismo string+nominal para tubing).
    """
    msgs = []

    grupos = {}
    # Agrupar por clave
    for idx, row in enumerate(tramos):
        try:
            top = float(row.get("top", 0))
            bottom = float(row.get("bottom", 0))
        except Exception:
            continue
        if top >= bottom:
            continue  # ya lo avisa la regla básica

        key = key_getter(row)
        if not key:
            continue
        grupos.setdefault(key, []).append((top, bottom, idx))

    # Revisar solapes dentro de cada grupo
    for key, lista in grupos.items():
        lista = sorted(lista, key=lambda x: x[0])  # ordenar por Top
        for (t1, b1, i1), (t2, b2, i2) in zip(lista, lista[1:]):
            if t2 < b1:  # hay intervalo común
                desc = " ".join(str(k) for k in key if k)
                msgs.append(
                    f"[{label_prefix} {desc}] solapamiento entre filas {i1+1} y {i2+1} "
                    f"({t2:.1f}–{b1:.1f} {unidad_prof})."
                )

    return msgs

# ==========================================================
# SECCIÓN 5 · Esquemático (actualizar gráfica)
# ==========================================================

import unicodedata
import plotly.graph_objects as go

# ----------------------------------------------------------
# Fallback de constantes / utilidades (por si no existen)
# ----------------------------------------------------------
try:
    ESCALA_X
except NameError:
    ESCALA_X = 0.18  # ancho relativo (pulg -> eje X)

try:
    COLOR_CASING
except NameError:
    COLOR_CASING = "#1B4965"

try:
    COLOR_TUBING
except NameError:
    COLOR_TUBING = "#333333"

try:
    COLOR_PACKER_BODY
except NameError:
    COLOR_PACKER_BODY = "#D0D0D0"

try:
    COLOR_PACKER_SLIP
except NameError:
    COLOR_PACKER_SLIP = "#A0A0A0"

try:
    COLOR_PACKER_BAND
except NameError:
    COLOR_PACKER_BAND = "#000000"

try:
    HOLE_MARGIN_MIN
except NameError:
    HOLE_MARGIN_MIN = 0.5  # pulg adicionales mínimo entre casing y agujero

try:
    recommended_hole_od
except NameError:
    def recommended_hole_od(od_pulg: float) -> float:
        """Diámetro de agujero recomendado si no viene en la tabla."""
        try:
            od = float(od_pulg)
        except Exception:
            od = 0.0
        # Margen típico: +1-1/8"
        return max(0.0, od + 1.125)

try:
    get_color_fluido
except NameError:
    def get_color_fluido(nombre: str) -> str:
        """Color básico por tipo de fluido (fallback simple)."""
        nombre = (nombre or "").strip().lower()
        if "cement" in nombre or "cemento" in nombre:
            return "rgba(180,180,180,0.70)"
        if "agua" in nombre or "water" in nombre:
            return "rgba(80,150,255,0.55)"
        if "aceite" in nombre or "oil" in nombre:
            return "rgba(255,200,0,0.55)"
        if "gas" in nombre:
            return "rgba(200,255,200,0.55)"
        if "lodo" in nombre or "mud" in nombre:
            return "rgba(150,120,80,0.55)"
        return "rgba(200,200,200,0.1)"
        
try:
    crear_figura_vacia
except NameError:
    def crear_figura_vacia() -> go.Figure:
        """Figura vacía estándar para el esquemático."""
        fig = go.Figure()
        fig.update_layout(
            template="plotly_white",
            plot_bgcolor="#87CEEB",
            paper_bgcolor="#ffffff",
            margin=dict(l=0, r=0, t=10, b=0),
        )
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)
        return fig

try:
    build_label_casing_liner
except NameError:
    def build_label_casing_liner(row, y0, y1) -> str:
        desc = (row.get("nominal") or "").strip()
        tipo = (row.get("tipo") or "").strip()
        peso = row.get("peso_lbft") or row.get("peso") or ""
        grado = (row.get("grado") or "").strip()
        text = f"{tipo} {desc}".strip()
        if grado:
            text += f" {grado}"
        if peso:
            text += f" {peso} lb/ft"
        return text

try:
    build_label_tubing
except NameError:
    def build_label_tubing(row, y0, y1) -> str:
        desc = (row.get("nominal") or "").strip()
        string = (row.get("string") or "").strip()
        peso = row.get("peso_lbft") or row.get("peso") or ""
        grado = (row.get("grado") or "").strip()
        text = f"{string} {desc}".strip()
        if grado:
            text += f" {grado}"
        if peso:
            text += f" {peso} lb/ft"
        return text

try:
    build_label_packer
except NameError:
    def build_label_packer(acc_row, casing_row, tubing_row, y) -> str:
        nombre = (acc_row.get("nombre") or acc_row.get("tipo") or "Packer").strip()
        return nombre

# ----------------------------------------------------------
# Utilidades para ANULARES
# ----------------------------------------------------------

def _normalizar_txt_anular(s: str) -> str:
    """
    Normaliza texto para matchear strings de anulares / sartas.
    CORRECCIÓN: Unifica cualquier variante de 'Agujero' o 'Hole' en una sola clave.
    """
    if s is None:
        return ""
    s = str(s).strip().lower()

    # --- CORRECCIÓN INTELIGENTE ---
    # Si el texto contiene "agujero" o "hole" (ej. "Agujero (Open Hole)"),
    # devolvemos inmediatamente una clave estándar única.
    if "agujero" in s or "hole" in s:
        return "agujero_std_key"
    # ------------------------------

    # Si no es agujero, procedemos con la limpieza estándar
    for token in [
        "casing", "liner", "tubing", "tbg", "csg",
        "empacador", "packer", "string", "anular", "annulus",
        "-", "_",
    ]:
        s = s.replace(token, "")

    # Quitar acentos, comillas y espacios
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("utf-8")
    s = s.replace('"', "").replace(" ", "")
    
    return s

def _segmentar_anulares(casing_geom, tubing_geom, hole_geom, packers, anulares_data):
    """
    Calcula las coordenadas rectangulares para dibujar los fluidos.
    CORRECCIÓN COMBINADA: Rellena 'Centro' y evita fantasmas vacíos.
    """
    # 1. Mapear geometría existente
    geom_by_key = {}
    # Sumamos hole_geom para que también busque el agujero
    for g in (casing_geom or []) + (tubing_geom or []) + (hole_geom or []):
        base_list = [g.get("label"), g.get("nominal"), g.get("id_string")]
        for base in base_list:
            if base:
                # AQUÍ SE USA LA FUNCIÓN QUE FALTABA
                key = _normalizar_txt_anular(str(base))
                if key: 
                    geom_by_key.setdefault(key, []).append(g)

    segmentos = []

    for row in anulares_data or []:
        try:
            z_top = float(row.get("top") or 0)
            z_bot = float(row.get("bottom") or 0)
        except: continue
        
        if z_bot <= z_top: continue

        # --- 1. VALIDAR FLUIDO (Evita azules fantasmas) ---
        raw_fluido = row.get("fluido")
        if not raw_fluido or str(raw_fluido).strip() == "":
            continue 
        fluido = str(raw_fluido)
        # --------------------------------------------------

        outer_txt = row.get("outer_string") or ""
        inner_txt = row.get("inner_string") or ""
        
        outer_key = _normalizar_txt_anular(outer_txt)
        inner_key = _normalizar_txt_anular(inner_txt)
        
        # Buscar geometría externa
        outers = geom_by_key.get(outer_key) or []
        
        # --- 2. MANEJO DE "CENTRO" (Relleno interno) ---
        inners = []
        if "centro" in inner_key or "center" in inner_key:
            # Geometría virtual en X=0 para rellenar el tubo
            inners = [{"x0": 0.0, "x1": 0.0, "y0": -99999, "y1": 99999}]
        else:
            inners = geom_by_key.get(inner_key) or []
        # -----------------------------------------------

        if not outers or not inners: continue

        # Calcular intersecciones
        for g_outer in outers:
            y0_outer, y1_outer = float(g_outer["y0"]), float(g_outer["y1"])
            o0, o1 = sorted([y0_outer, y1_outer])

            for g_inner in inners:
                y0_inner, y1_inner = float(g_inner["y0"]), float(g_inner["y1"])
                i0, i1 = sorted([y0_inner, y1_inner])

                z0 = max(z_top, o0, i0)
                z1 = min(z_bot, o1, i1)
                
                if z1 <= z0: continue

                x0_outer, x1_outer = sorted([g_outer["x0"], g_outer["x1"]])
                x0_inner, x1_inner = sorted([g_inner["x0"], g_inner["x1"]])

                x_pairs = []
                
                # Lógica de pares para rellenar espacios
                if x0_outer < x0_inner: 
                    x_pairs.append((x0_outer, x0_inner)) 
                
                if x1_inner < x1_outer: 
                    x_pairs.append((x1_inner, x1_outer))

                # Fallback: si no se detectaron pares claros pero hay coincidencia
                if not x_pairs and "centro" not in inner_key:
                     x_pairs = [(x0_outer, x1_outer)]

                for x_left, x_right in x_pairs:
                    segmentos.append({
                        "x0": x_left, "x1": x_right,
                        "y0": z0, "y1": z1,
                        "fluido": fluido
                    })
                    
    return segmentos



    
# ----------------------------------------------------------
# Constructor principal de la figura (FINAL: Respeta Top de Casing)
# ----------------------------------------------------------
def construir_figura_esquematico(
    casing_data,
    tubing_data,
    anulares_data,
    disparos_data,
    accesorios_data,
    capas_visibles,
    unidades_data,
    x_range=None,
    annot_options=None,
    custom_annots=None,
    datos_pozo=None,
    bg_color="white",
    elevacion_data=None
):
    """
    Construye la figura del esquemático.
    Corrección: El Casing ahora respeta el Top ingresado en la tabla (no fuerza 0).
    """

    # 1. Normalización
    casing_data = casing_data or []
    tubing_data = tubing_data or []
    anulares_data = anulares_data or []
    disparos_data = disparos_data or []
    accesorios_data = accesorios_data or []
    custom_annots = custom_annots or []
    datos_pozo = datos_pozo or {}

    capas_visibles = set(capas_visibles or [])
    annot_options = set(annot_options or [])
    mostrar_acc_markers = ("acc-markers" in annot_options) or (not annot_options)
    mostrar_acc_labels = "acc-labels" in annot_options
    mostrar_casing_labels = ("casing-labels" in annot_options) or (not annot_options)

    unidad_prof = (unidades_data or {}).get("profundidad", "m")

    if not (casing_data or tubing_data or accesorios_data or custom_annots or disparos_data):
        return crear_figura_vacia()

    fig = go.Figure()
    shapes = []      
    traces = []
    annotations = []
    profundidades = []

    casing_labels = []
    tubing_labels = []
    casing_geom = []
    tubing_geom = []
    tubing_raw = []
    
    packers, valves, sensors, sleeves = [], [], [], []
    
    casing_shoes_by_key = {}
    liner_tops_by_key = {}
    hole_segments, hole_geom = [], []
    
    sh_anulares, sh_casing, sh_tubing, sh_acc = [], [], [], []

    # --- A.0 PRE-CÁLCULO ---
    min_top_by_sarta = {}
    if "casing" in capas_visibles:
        for row in casing_data:
            sid = str(row.get("sarta_id") or "").strip()
            if not sid: continue
            try: t = float(row.get("top", 0)); min_top_by_sarta[sid] = min(min_top_by_sarta.get(sid, t), t)
            except: continue

    # -----------------------------------------------------------
    # DIBUJAR ENTORNO (MARINO O TERRESTRE)
    # -----------------------------------------------------------
    if elevacion_data:
        tipo_pozo = elevacion_data.get("tipo_pozo", "marino")
        x_infinito = 50.0 

        # --- CASO MARINO ---
        if tipo_pozo == "marino":
            try:
                emr_lm = float(elevacion_data.get("emr_lm") or 0)
                emr_nm = float(elevacion_data.get("emr_nm") or 0)
                
                if emr_lm > emr_nm:
                    # Relleno de agua
                    shapes.append(dict(
                        type="rect", x0=-x_infinito, x1=x_infinito, y0=emr_nm, y1=emr_lm,
                        fillcolor="rgba(0, 119, 190, 0.15)", line=dict(width=0), layer="below"
                    ))
                    # Línea Nivel del Mar (Azul Continua Fina)
                    shapes.append(dict(
                        type="line", x0=-x_infinito, x1=x_infinito, y0=emr_nm, y1=emr_nm,
                        line=dict(color="#0077BE", width=1), layer="below"
                    ))
                    annotations.append(dict(
                        x=2.5, y=emr_nm, text="Nivel del Mar", showarrow=False, 
                        xanchor="left", yanchor="bottom", font=dict(size=9, color="#0077BE"), bgcolor="rgba(255,255,255,0.7)"
                    ))
                    # Línea Lecho Marino (Café)
                    shapes.append(dict(
                        type="line", x0=-x_infinito, x1=x_infinito, y0=emr_lm, y1=emr_lm,
                        line=dict(color="#8B4513", width=1), layer="below"
                    ))
                    annotations.append(dict(
                        x=2.5, y=emr_lm, text="Lecho Marino", showarrow=False, 
                        xanchor="left", yanchor="bottom", font=dict(size=9, color="#8B4513"), bgcolor="rgba(255,255,255,0.7)"
                    ))
            except: pass

        # --- CASO TERRESTRE ---
        elif tipo_pozo == "terrestre":
            try:
                emr_suelo = float(elevacion_data.get("emr_suelo") or 0)
                emr_contra = float(elevacion_data.get("emr_contra") or 0)

                # 1. Línea de Suelo / Terreno (Sólida, Café)
                shapes.append(dict(
                    type="line", x0=-x_infinito, x1=x_infinito, y0=emr_suelo, y1=emr_suelo,
                    line=dict(color="#5D4037", width=2), # Café Tierra
                    layer="below"
                ))
                annotations.append(dict(
                    x=2.5, y=emr_suelo, text="Nivel de Terreno", showarrow=False, 
                    xanchor="left", yanchor="bottom", font=dict(size=9, color="#5D4037"), bgcolor="rgba(255,255,255,0.7)"
                ))

                # 2. Línea de Contrapozo (Si es más profundo que el suelo)
                if emr_contra > emr_suelo:
                    shapes.append(dict(
                        type="line", x0=-x_infinito, x1=x_infinito, y0=emr_contra, y1=emr_contra,
                        line=dict(color="#3E2723", width=1, dash="dot"), # Café oscuro punteado
                        layer="below"
                    ))
                    annotations.append(dict(
                        x=2.5, y=emr_contra, text="Fondo Contrapozo", showarrow=False, 
                        xanchor="left", yanchor="bottom", font=dict(size=8, color="#3E2723"), bgcolor="rgba(255,255,255,0.7)"
                    ))
            except: pass

  
    # --- A.1 CASING ---
    if "casing" in capas_visibles:
        casing_data_sorted = sorted(casing_data, key=lambda r: float(r.get("top", 0)))
        sartas_groups = {} 

        for row in casing_data_sorted:
            try: 
                top, bottom = float(row.get("top", 0)), float(row.get("bottom", 0))
                od_pulg = float(row.get("od_pulg"))
            except: continue
            
            tipo_raw = (row.get("tipo") or "").strip()
            tipo_lower = tipo_raw.lower()
            nominal = (row.get("nominal") or "").strip()
            sarta_id = str(row.get("sarta_id") or "").strip()
            fondo_tipo = str(row.get("bottom_type", "shoe"))
            es_open_hole = "descubierto" in tipo_lower
            
            # --- CORRECCIÓN: Generar etiqueta para match con Anulares ---
            # Debe coincidir con la lógica de detectar_anulares_automaticos
            if "casing" in tipo_lower:
                label_match = f"Casing {nominal}"
            elif "liner" in tipo_lower:
                label_match = f"Liner {nominal}"
            else:
                label_match = f"{tipo_raw} {nominal}"
            # ------------------------------------------------------------

            if es_open_hole: style_l, col_l = "dot", "gray"
            elif "ranurado" in tipo_lower: style_l, col_l = "dash", COLOR_CASING
            else: style_l, col_l = "solid", COLOR_CASING

            y0, y1 = min(top, bottom), max(top, bottom)
            profundidades.extend([y0, y1])
            
            ancho_x = od_pulg * ESCALA_X
            x0, x1 = -ancho_x / 2.0, ancho_x / 2.0

            # Guardamos geometría CON LA ETIQUETA CORRECTA
            casing_geom.append({
                "id_string": f"csg_{tipo_raw}_{nominal}_{od_pulg}", 
                "tipo": tipo_raw, 
                "nominal": nominal, 
                "label": label_match,  # <--- ESTO ES LO QUE FALTABA
                "od": od_pulg, 
                "x0": x0, "x1": x1, "y0": y0, "y1": y1, 
                "row": row, 
                "hole_od": (row.get("hole_od_pulg") or row.get("Agujero / Bit (pulg)") or row.get("hole"))
            })

            # ... (resto del código de dibujo de líneas, zapatas y etiquetas sigue igual) ...
            if not es_open_hole:
                group_key = f"ID_{sarta_id}" if sarta_id else f"NOM_{nominal}_{od_pulg}" 
                prev_shoe = casing_shoes_by_key.get(group_key)
                if (prev_shoe is None) or (y1 > prev_shoe["y"]):
                    casing_shoes_by_key[group_key] = {"x0": x0, "x1": x1, "y": y1, "od": od_pulg, "type": fondo_tipo}
                if group_key not in sartas_groups: sartas_groups[group_key] = []
                sartas_groups[group_key].append({"x0": x0, "x1": x1, "y0": y0, "y1": y1, "od": od_pulg})

            if "liner" in tipo_lower:
                dibujar_tope = True
                if sarta_id and sarta_id in min_top_by_sarta and y0 > (min_top_by_sarta[sarta_id] + 0.1): dibujar_tope = False 
                if dibujar_tope:
                    k_liner = f"{sarta_id}_{nominal}" if sarta_id else f"{nominal}_{od_pulg}"
                    prev = liner_tops_by_key.get(k_liner)
                    if (prev is None) or (y0 < prev["y"]): liner_tops_by_key[k_liner] = {"od": od_pulg, "y": y0, "x0": x0, "x1": x1}

            sh_casing.append(dict(type="line", x0=x0, y0=y0, x1=x0, y1=y1, line=dict(color=col_l, width=2, dash=style_l), layer="above"))
            sh_casing.append(dict(type="line", x0=x1, y0=y0, x1=x1, y1=y1, line=dict(color=col_l, width=2, dash=style_l), layer="above"))

            try: off = float(row.get("label_offset", 0))
            except: off = 0
            casing_labels.append({"y_mid": 0.5*(y0+y1)+off, "texto": build_label_casing_liner(row, y0, y1), "x_right": x1})
   
    
    
    
    # --- A.2 TUBING ---
    if "tubing" in capas_visibles:
        # Ordenamos por profundidad para detectar cambios de OD si quisiéramos (opcional)
        tubing_data_sorted = sorted(tubing_data, key=lambda r: float(r.get("top", 0)))
        
        for i, row in enumerate(tubing_data_sorted):
            try: 
                top, bottom = float(row.get("top", 0)), float(row.get("bottom", 0))
                od_pulg = float(row.get("od_pulg"))
            except: 
                continue

            # Detectar tipo de tramo
            tipo_tramo = str(row.get("tipo", "tubing")).lower()
            es_cedazo = "screen" in tipo_tramo or "cedazo" in tipo_tramo
            es_ranurado = "slotted" in tipo_tramo or "ranurado" in tipo_tramo        
                       
           # ... (dentro del bucle for i, row in enumerate(tubing_data_sorted): ) ...

            y0, y1 = min(top, bottom), max(top, bottom)
            profundidades.extend([y0, y1])
            
            # Factor visual para que el tubing no se vea tan ancho comparado con el casing
            FACTOR_VISUAL = 0.7 
            
            # Dimensiones Externas (OD)
            ancho_x = od_pulg * ESCALA_X * FACTOR_VISUAL
            x0, x1 = -ancho_x / 2.0, ancho_x / 2.0
            
            # Dimensiones Internas (ID) - Para crear las paredes
            try:
                id_pulg = float(row.get("id_pulg") or 0)
            except: id_pulg = 0
            
            # Si no tiene ID, estimamos una pared del 15%
            if id_pulg <= 0: id_pulg = od_pulg * 0.85
            
            ancho_id = id_pulg * ESCALA_X * FACTOR_VISUAL
            xi0, xi1 = -ancho_id / 2.0, ancho_id / 2.0

            # --- CORRECCIÓN: Generar etiqueta ---
            nom_t = str(row.get("nominal") or "").strip()
            sarta_t = str(row.get("string") or "").strip()
            label_match = f"Tubing {nom_t} ({sarta_t})" if sarta_t else f"Tubing {nom_t}"
            
            tubing_raw.append({"x0": x0, "x1": x1, "y0": y0, "y1": y1, "row": row, "od": od_pulg})
            
            # Guardamos geometría (IMPORTANTE: label para el fluido)
            tubing_geom.append({
                "id_string": f"tbg_{od_pulg}", "od": od_pulg, 
                "x0": x0, "x1": x1, "y0": y0, "y1": y1,
                "label": label_match, "nominal": nom_t
            })
            
            # --- DIBUJO DE TUBING (PAREDES) ---
            # En lugar de un rectangulo solido, dibujamos dos rectangulos (paredes)
            # para que el centro quede transparente y se vea el fluido.

            # Definir estilo (Cedazo vs Tubing Normal)
            color_relleno = "#F0E68C" if es_cedazo else COLOR_TUBING
            
            # Pared Izquierda
            sh_tubing.append(dict(
                type="rect", x0=x0, y0=y0, x1=xi0, y1=y1, 
                line=dict(width=0), fillcolor=color_relleno, layer="above"
            ))
            # Pared Derecha
            sh_tubing.append(dict(
                type="rect", x0=xi1, y0=y0, x1=x1, y1=y1, 
                line=dict(width=0), fillcolor=color_relleno, layer="above"
            ))

            # Líneas de borde (Pared externa e interna)
            # Externa
            sh_tubing.append(dict(type="line", x0=x0, y0=y0, x1=x0, y1=y1, line=dict(color="black", width=1), layer="above"))
            sh_tubing.append(dict(type="line", x0=x1, y0=y0, x1=x1, y1=y1, line=dict(color="black", width=1), layer="above"))
            # Interna (Opcional, le da más detalle)
            sh_tubing.append(dict(type="line", x0=xi0, y0=y0, x1=xi0, y1=y1, line=dict(color="black", width=0.5), layer="above"))
            sh_tubing.append(dict(type="line", x0=xi1, y0=y0, x1=xi1, y1=y1, line=dict(color="black", width=0.5), layer="above"))

            # --- Detalles extra (Cedazo / Ranurado) ---
            if es_cedazo:
                gap = 5.0; cy = y0 + gap
                while cy < y1:
                    # Dibujamos línea en pared izq y pared der
                    sh_tubing.append(dict(type="line", x0=x0, y0=cy, x1=xi0, y1=cy, line=dict(color="rgba(0,0,0,0.4)", width=1), layer="above"))
                    sh_tubing.append(dict(type="line", x0=xi1, y0=cy, x1=x1, y1=cy, line=dict(color="rgba(0,0,0,0.4)", width=1), layer="above"))
                    cy += gap
            
            elif es_ranurado:
                # Líneas punteadas blancas sobre las paredes
                sh_tubing.append(dict(type="line", x0=(x0+xi0)/2, y0=y0, x1=(x0+xi0)/2, y1=y1, line=dict(color="rgba(255,255,255,0.6)", width=1, dash="dot"), layer="above"))
                sh_tubing.append(dict(type="line", x0=(x1+xi1)/2, y0=y0, x1=(x1+xi1)/2, y1=y1, line=dict(color="rgba(255,255,255,0.6)", width=1, dash="dot"), layer="above"))

            # Etiquetas
            tubing_labels.append({"y_mid": 0.5*(y0+y1), "texto": build_label_tubing(row, y0, y1)})
            
    # --- A.4 ACCESORIOS ---
    acc_y, acc_text = [], []
    packers, valves, sensors, sleeves, mule_shoes, plugs, pbrs, nipples, mandrels_bn = [], [], [], [], [], [], [], [], []

    # --- NUEVO: CÁLCULO DE ALINEACIÓN UNIFICADA ---
    # Buscamos el diámetro más grande en todo el pozo para alinear las etiquetas fuera de él
    all_geoms = casing_geom + tubing_geom
    max_od_pozo = max((g["od"] for g in all_geoms), default=7.0)
    
    # Definimos la coordenada X fija para todas las etiquetas (Lado Izquierdo)
    # Fórmula: -(Radio Máximo) - Margen Fijo
    x_label_align = -(max_od_pozo * ESCALA_X / 2.0) - 0.2
    # ----------------------------------------------
    
    if "accesorios" in capas_visibles:
        for row in accesorios_data:
            tipo = (row.get("tipo") or "").strip().lower()
            nombre = (row.get("nombre") or "").strip().lower()
            
            try: y = float(row.get("prof_m") or row.get("profundidad") or 0)
            except: continue
            
            profundidades.append(y)
            
            # Buscar tubing asociado en esa profundidad
            t_sel = next((t for t in tubing_raw if t["y0"] <= y <= t["y1"]), None)

            # --- CLASIFICACIÓN ---
            if ("pack" in tipo) or ("pack" in nombre) or ("empacador" in tipo):
                c_sel = None
                cands = [c for c in casing_geom if c["y0"] <= y <= c["y1"]]
                if cands:
                    if t_sel: c_sel = min((c for c in cands if c["od"] > t_sel["od"]), key=lambda x: x["od"], default=None)
                    else: c_sel = min(cands, key=lambda x: x["od"])
                packers.append({"y": y, "nombre": row.get("nombre"), "tubing": t_sel, "casing": c_sel, "row": row})
            
            elif ("valvula" in tipo) or ("valve" in tipo) or ("sssv" in nombre):
                valves.append({"y": y, "nombre": row.get("nombre"), "tubing": t_sel, "row": row})
            
            elif ("sensor" in tipo) or ("gauge" in nombre) or ("presion" in tipo) or ("pdg" in nombre):
                sensors.append({"y": y, "nombre": row.get("nombre"), "tubing": t_sel, "row": row})
            
            elif ("camisa" in tipo) or ("sleeve" in tipo) or ("ssd" in nombre) or ("circulacion" in tipo):
                sleeves.append({"y": y, "nombre": row.get("nombre"), "tubing": t_sel, "row": row})
            
            # --- AQUÍ AGREGAMOS LA ZAPATA DE TUBING ---
            elif ("mule" in tipo) or ("shoe" in tipo) or ("zapata" in tipo) or ("bisel" in tipo):
                mule_shoes.append({"y": y, "nombre": row.get("nombre"), "tubing": t_sel, "row": row})
            # ------------------------------------------
            elif ("tapon" in tipo) or ("plug" in tipo) or ("asentamiento" in tipo) or ("landing" in nombre):
                plugs.append({"y": y, "nombre": row.get("nombre"), "tubing": t_sel, "row": row})   
            elif ("pbr" in tipo) or ("polish" in tipo) or ("receptacle" in nombre):
                pbrs.append({"y": y, "nombre": row.get("nombre"), "tubing": t_sel, "row": row})
            elif ("niple" in tipo) or ("nipple" in tipo) or ("perfil" in nombre) or ("landing" in tipo):
                nipples.append({"y": y, "nombre": row.get("nombre"), "tubing": t_sel, "row": row})
            elif ("mandril_bn" in tipo) or ("bn" in tipo) or ("gas lift" in tipo) or ("glv" in nombre) or ("bolsa" in tipo) or ("side" in tipo):
                mandrels_bn.append({"y": y, "nombre": row.get("nombre"), "tubing": t_sel, "row": row})


            else:
                if mostrar_acc_markers: 
                    acc_y.append(y)
                    acc_text.append(row.get("nombre"))
                    
    if acc_y and mostrar_acc_markers:
        traces.append(go.Scatter(x=[0]*len(acc_y), y=acc_y, mode="markers+text" if mostrar_acc_labels else "markers", marker=dict(size=10, symbol="diamond", color="#333333"), text=acc_text, textposition="middle right", showlegend=False))

    # ==============================================================================
    # A.3 OPEN HOLE (Agrupado para evitar etiquetas repetidas)
    # ==============================================================================
    if casing_geom:
        depth_points_hole = set()
        for g in casing_geom:
            try: depth_points_hole.update([float(g["y0"]), float(g["y1"])])
            except: continue
        
        depth_list_hole = sorted(d for d in depth_points_hole if d is not None)
        
        # Lista temporal para guardar segmentos crudos
        raw_hole_segments = []

        if len(depth_list_hole) >= 2:
            for i in range(len(depth_list_hole) - 1):
                z0, z1 = depth_list_hole[i], depth_list_hole[i+1]
                if z1 <= z0: continue
                
                mid = 0.5 * (z0 + z1)
                activos = [g for g in casing_geom if g["y0"] <= mid <= g["y1"]]
                if not activos: continue
                
                outer = max(activos, key=lambda g: g["od"])
                
                if "descubierto" not in str(outer.get("tipo","")).lower():
                    h_od = float(outer.get("hole_od") or recommended_hole_od(outer["od"]))
                    if h_od <= outer["od"]: h_od = outer["od"] + HOLE_MARGIN_MIN
                    
                    ancho_x_h = h_od * ESCALA_X
                    x0_h, x1_h = -ancho_x_h / 2.0, ancho_x_h / 2.0
                    
                    # Guardar para dibujo y anulares
                    raw_hole_segments.append({
                        "z0": z0, "z1": z1, 
                        "x0": x0_h, "x1": x1_h, 
                        "od": h_od
                    })
                    
                    hole_segments.append((x0_h, x1_h, z0, z1))
                    profundidades.extend([z0, z1])
                    
                    hole_geom.append({
                        "id_string": f"Hole {h_od}", 
                        "label": "Agujero", 
                        "od": h_od, 
                        "x0": x0_h, "x1": x1_h, 
                        "y0": z0, "y1": z1
                    })

        # --- DIBUJO Y ETIQUETADO INTELIGENTE ---
        # Agrupar segmentos contiguos con mismo OD
        if raw_hole_segments:
            # Ordenar por profundidad
            raw_hole_segments.sort(key=lambda x: x["z0"])
            
            grouped_holes = []
            if raw_hole_segments:
                current = raw_hole_segments[0].copy()
                
                for next_seg in raw_hole_segments[1:]:
                    # Si es el mismo OD y es contiguo (z1 == z0 del siguiente)
                    if abs(current["od"] - next_seg["od"]) < 0.01 and abs(current["z1"] - next_seg["z0"]) < 0.1:
                        current["z1"] = next_seg["z1"] # Extender
                    else:
                        grouped_holes.append(current)
                        current = next_seg.copy()
                grouped_holes.append(current)

            # Ahora dibujamos líneas y etiquetas por GRUPO
            for grp in grouped_holes:
                gx0, gx1 = grp["x0"], grp["x1"]
                gz0, gz1 = grp["z0"], grp["z1"]
                god = grp["od"]
                
                # Líneas (Izquierda y Derecha)
                shapes.append(dict(type="line", x0=gx0, y0=gz0, x1=gx0, y1=gz1, line=dict(color="gray", width=1, dash="dot"), layer="below"))
                shapes.append(dict(type="line", x0=gx1, y0=gz0, x1=gx1, y1=gz1, line=dict(color="gray", width=1, dash="dot"), layer="below"))
                
                # ETIQUETA ÚNICA EN EL CENTRO DEL GRUPO
                z_mid = (gz0 + gz1) / 2
                txt_ap = f"A.P.: {god:.2f}\""
                
                annotations.append(dict(
                    x=gx0 - 0.025,  
                    y=z_mid,
                    text=txt_ap,
                    showarrow=False,
                    xanchor="right", 
                    yanchor="middle",
                    textangle=-90,
                    font=dict(size=9, color="#555"),
                    bgcolor="rgba(0,0,0,0)"
                ))
                    
    # --- B) ENSAMBLAJE DE CAPAS ---
    if "anulares" in capas_visibles and (casing_geom or tubing_geom):
        segs = _segmentar_anulares(casing_geom, tubing_geom, hole_geom, packers, anulares_data)
        for s in segs:
            if s["y1"] > s["y0"]: sh_anulares.append(dict(type="rect", x0=s["x0"], x1=s["x1"], y0=s["y0"], y1=s["y1"], line=dict(width=0), fillcolor=get_color_fluido(s["fluido"]), layer="above"))

    # --- ACCESORIOS ---
    if liner_tops_by_key and casing_geom:
        casing_sorted = sorted(casing_geom, key=lambda s: s["od"])
        for key, info in liner_tops_by_key.items():
            y, od, x0, x1 = info["y"], info["od"], info["x0"], info["x1"]
            parent = next((c for c in casing_sorted if c["od"] > od and c["y0"] <= y <= c["y1"]), None)
            if parent:
                shapes.append(dict(type="line", x0=x0, y0=y, x1=parent["x0"], y1=y, line=dict(color=COLOR_CASING, width=2), layer="above"))
                shapes.append(dict(type="line", x0=x1, y0=y, x1=parent["x1"], y1=y, line=dict(color=COLOR_CASING, width=2), layer="above"))
            else:
                shapes.append(dict(type="line", x0=x0, y0=y, x1=x0-0.5, y1=y, line=dict(color=COLOR_CASING, width=2), layer="above"))
                shapes.append(dict(type="line", x0=x1, y0=y, x1=x1+0.5, y1=y, line=dict(color=COLOR_CASING, width=2), layer="above"))

    h_tri = max((max(profundidades) if profundidades else 1000) * 0.015, 10.0)
    if h_tri > 150: h_tri = 150
    ref_od = 7.0; dx_fixed = (ref_od * ESCALA_X) * 0.30; h_tri_fixed = 60.0 
    # -----------------------------------------------------------
    # DIBUJAR ZAPATAS (Solo si no es Tieback/Espiga)
    # -----------------------------------------------------------
    h_tri = max((max(profundidades) if profundidades else 1000) * 0.015, 10.0)
    if h_tri > 150: h_tri = 150
    
    # Parámetros fijos para la zapata (triángulos negros)
    ref_od = 7.0
    dx_fixed = (ref_od * ESCALA_X) * 0.30
    h_tri_fixed = 60.0 

    for s in casing_shoes_by_key.values():
        x0, x1, y, tipo_fondo = s["x0"], s["x1"], s["y"], s.get("type", "shoe")
        
        # --- CAMBIO: Si es "tieback" (Espiga), NO dibujamos nada ---
        if tipo_fondo == "tieback":
            continue
            
        # --- Si es zapata normal (shoe), dibujamos los triángulos ---
        else:
            # Triángulo Izquierdo
            shapes.append(dict(
                type="path", 
                path=f"M {x0},{y-h_tri_fixed} L {x0},{y} L {x0-dx_fixed},{y} Z", 
                fillcolor="black", 
                line_width=0, 
                layer="above"
            ))
            # Triángulo Derecho
            shapes.append(dict(
                type="path", 
                path=f"M {x1},{y-h_tri_fixed} L {x1},{y} L {x1+dx_fixed},{y} Z", 
                fillcolor="black", 
                line_width=0, 
                layer="above"
            ))
    for p in packers:
        y, c, t = p["y"], p["casing"], p["tubing"]
        
        # --- NUEVO: Calcular Y Visual (con offset de figura) ---
        offset_fig = float(p["row"].get("fig_offset") or 0)
        y_visual = y + offset_fig
        # -----------------------------------------------------

        # Cálculos geométricos (usando la geometría original de casing/tubing)
        if c: 
            try: x_out_izq, x_out_der = (-(float(c["row"]["id_pulg"])*ESCALA_X)/2, (float(c["row"]["id_pulg"])*ESCALA_X)/2) if float(c["row"].get("id_pulg",0))>0 else (c["x0"]*0.9, c["x1"]*0.9)
            except: x_out_izq, x_out_der = c["x0"], c["x1"]
        else: x_out_izq, x_out_der = -3.0, 3.0
        
        if t: x_in_izq, x_in_der = t["x0"], t["x1"]
        else: x_in_izq, x_in_der = -0.2, 0.2
        
        # --- Dibujo usando 'y_visual' ---
        h_tot, h_gom = 50.0, 50.0*0.33
        y_t, y_b = y_visual - h_tot/2, y_visual + h_tot/2     # <--- USAR y_visual
        y_gt, y_gb = y_visual - h_gom/2, y_visual + h_gom/2   # <--- USAR y_visual
        m_met = (x_out_der - x_out_izq) * 0.05
        
        sh_acc.append(dict(type="rect", x0=x_out_izq+m_met, y0=y_t, x1=x_out_der-m_met, y1=y_gt, line=dict(width=1,color="black"), fillcolor="#7F8690", layer="above"))
        sh_acc.append(dict(type="rect", x0=x_out_izq, y0=y_gt, x1=x_out_der, y1=y_gb, line=dict(width=1,color="black"), fillcolor="#111111", layer="above"))
        sh_acc.append(dict(type="rect", x0=x_out_izq+m_met, y0=y_gb, x1=x_out_der-m_met, y1=y_b, line=dict(width=1,color="black"), fillcolor="#7F8690", layer="above"))
        
        if mostrar_acc_labels:
            offset_lbl = float(p["row"].get("label_offset") or 0)
            
            od_c = f'{c["od"]}"' if c else '?'
            od_t = f'{t["od"]}"' if t else '?'
            # NOTA: En el texto usamos 'y' (real), pero la posición es 'y_visual'
            txt = f"Packer {od_c} x {od_t} {p['nombre']}<br>{t['row'].get('peso_lbft','')} lb/ft {p['row'].get('metalurgia','')}<br>{y:,.0f} md"
            
            annotations.append(dict(
                x=x_label_align, 
                y=y_visual + offset_lbl, # <--- Posición base visual + ajuste etiqueta
                text=txt, 
                showarrow=False, xanchor="right", align="right", 
                font=dict(size=9, color="black"), bgcolor="rgba(0,0,0,0)"
            ))
    for v in valves:
        y, t = v["y"], v["tubing"]
        
        # --- NUEVO: Calcular Y Visual ---
        offset_fig = float(v["row"].get("fig_offset") or 0)
        y_visual = y + offset_fig
        # --------------------------------

        if t: x_t_izq, x_t_der = t["x0"], t["x1"]; w_t = x_t_der - x_t_izq
        else: w_t = 0.4; x_t_izq = -0.2; x_t_der = 0.2
        
        h_v, h_taper = 60.0, 4.0; w_v, w_boss = w_t * 1.9, w_t * 0.15
        xi, xd = x_t_izq - (w_v - w_t)/2, x_t_izq + w_t + (w_v - w_t)/2
        
        # Usamos y_visual para dibujar
        yt, yb = y_visual - h_v/2, y_visual + h_v/2 
        ybt, ybb = yt + h_taper, yb - h_taper
        ybst, ybsb = yt + h_v*0.2, yt + h_v*0.45
        x_boss = xd + w_boss
        
        path = f"M {x_t_izq},{yt} L {xi},{ybt} L {xi},{ybb} L {x_t_izq},{yb} L {x_t_der},{yb} L {xd},{ybb} L {xd},{ybsb} L {x_boss},{ybsb} L {x_boss},{ybst} L {xd},{ybst} L {xd},{ybt} L {x_t_der},{yt} Z"
        sh_acc.append(dict(type="path", path=path, fillcolor="#FFC107", line_width=1, layer="above"))
        sh_acc.append(dict(type="line", x0=x_boss, y0=ybst, x1=x_boss, y1=0, line=dict(color="#FFC107", width=2), layer="above")) # Línea control
        sh_acc.append(dict(type="line", x0=x_t_izq, y0=yt, x1=x_t_izq, y1=yb, line=dict(color="black", width=1, dash="dot"), layer="above"))
        sh_acc.append(dict(type="line", x0=x_t_der, y0=yt, x1=x_t_der, y1=yb, line=dict(color="black", width=1, dash="dot"), layer="above"))
        
        if mostrar_acc_labels:
            offset_lbl = float(v["row"].get("label_offset") or 0)
            
            od_t_txt = f'{t["od"]}"' if t else '?'
            nombre_txt = v["nombre"]
            peso_txt = f"{float(t['row'].get('peso_lbft')):.1f} lb/ft" if t and t['row'].get('peso_lbft') else ""
            meta_txt = v["row"].get("metalurgia") or v["row"].get("notas") or ""
            prof_txt = f"{y:,.0f} md" # Texto real
            
            lbl = f"Válvula {od_t_txt} {nombre_txt}<br>{peso_txt} {meta_txt}<br>{prof_txt}"
            
            annotations.append(dict(
                x=x_label_align, 
                y=y_visual + offset_lbl, # Posición visual
                text=lbl, 
                showarrow=False, xanchor="right", align="right", 
                font=dict(size=9, color="black"), bgcolor="rgba(0,0,0,0)"
            ))  
    for s in sensors:
        y, t = s["y"], s["tubing"]
        
        # --- NUEVO: Calcular Y Visual ---
        offset_fig = float(s["row"].get("fig_offset") or 0)
        y_visual = y + offset_fig
        # --------------------------------
        
        if t: w_t = t["x1"] - t["x0"]; x_t_izq = t["x0"]
        else: w_t = 0.4; x_t_izq = -0.2; x_t_der = 0.2
        
        h_v, h_taper = 40.0, 3.0; w_v, w_boss = w_t * 2.0, w_t * 0.25
        xi, xd = x_t_izq - (w_v - w_t)/2, x_t_izq + w_t + (w_v - w_t)/2
        
        yt, yb = y_visual - h_v/2, y_visual + h_v/2
        y_bt, y_bb = yt + h_taper, yb - h_taper
        ybst, ybsb = yt + h_v*0.3, yt + h_v*0.6
        x_boss = xi - w_boss
        
        path = f"M {x_t_izq},{yt} L {xi},{y_bt} L {xi},{ybst} L {x_boss},{ybst} L {x_boss},{ybsb} L {xi},{ybsb} L {xi},{y_bb} L {x_t_izq},{yb} L {x_t_der},{yb} L {xd},{y_bb} L {xd},{y_bt} L {x_t_der},{yt} Z"
        sh_acc.append(dict(type="path", path=path, fillcolor="#A9A9A9", line_width=1, layer="above"))
        x_sens = x_boss + (w_boss * 0.5)
        sh_acc.append(dict(type="line", x0=x_sens, y0=ybst+1, x1=x_sens, y1=ybsb-1, line=dict(color="green", width=2), layer="above"))
        sh_acc.append(dict(type="line", x0=x_sens, y0=ybst, x1=x_sens, y1=0.0, line=dict(color="green", width=1), layer="above"))
        
        if mostrar_acc_labels:
            offset_lbl = float(s["row"].get("label_offset") or 0)
            
            od_t_txt = f'{t["od"]}"' if t else '?'
            nombre_txt = s["nombre"]
            peso_txt = f"{float(t['row'].get('peso_lbft')):.1f} lb/ft" if t and t['row'].get('peso_lbft') else ""
            meta_txt = s["row"].get("metalurgia") or s["row"].get("notas") or ""
            prof_txt = f"{y:,.0f} md"
            
            lbl = f"Sensor {od_t_txt} {nombre_txt}<br>{peso_txt} {meta_txt}<br>{prof_txt}"
            
            annotations.append(dict(
                x=x_label_align,
                y=y_visual + offset_lbl, 
                text=lbl, 
                showarrow=False, xanchor="right", align="right", 
                font=dict(size=9, color="black"), bgcolor="rgba(0,0,0,0)"
            ))

    for s in sleeves:
        y, t = s["y"], s["tubing"]
        
        # --- NUEVO: Calcular Y Visual ---
        offset_fig = float(s["row"].get("fig_offset") or 0)
        y_visual = y + offset_fig
        # --------------------------------
        
        if t: x_t_izq, x_t_der = t["x0"], t["x1"]; w_t = x_t_der - x_t_izq
        else: w_t = 0.4; x_t_izq = -0.2; x_t_der = 0.2
        
        h_v, h_taper = 50.0, 2.0; w_v = w_t * 1.6
        xi, xd = x_t_izq - (w_v - w_t)/2, x_t_izq + w_t + (w_v - w_t)/2
        
        yt, yb = y_visual - h_v/2, y_visual + h_v/2
        ybt, ybb = yt + h_taper, yb - h_taper
        
        path = f"M {x_t_izq},{yt} L {xi},{ybt} L {xi},{ybb} L {x_t_izq},{yb} L {x_t_der},{yb} L {xd},{ybb} L {xd},{ybt} L {x_t_der},{yt} Z"
        sh_acc.append(dict(type="path", path=path, fillcolor="#B0C4DE", line=dict(color="black", width=1), layer="above"))
        
        h_line, lw = h_v * 0.25, 4
        yl0, yl1 = y_visual - h_line/2, y_visual + h_line/2
        xc_izq = (xi + x_t_izq)/2; sh_acc.append(dict(type="line", x0=xc_izq, y0=yl0, x1=xc_izq, y1=yl1, line=dict(color="black", width=lw), layer="above"))
        xc_der = (xd + x_t_der)/2; sh_acc.append(dict(type="line", x0=xc_der, y0=yl0, x1=xc_der, y1=yl1, line=dict(color="black", width=lw), layer="above"))
        xc_cen = (x_t_izq + x_t_der)/2; sh_acc.append(dict(type="line", x0=xc_cen, y0=yl0, x1=xc_cen, y1=yl1, line=dict(color="black", width=lw), layer="above"))
        
        if mostrar_acc_labels:
            offset_lbl = float(s["row"].get("label_offset") or 0)
            
            od_t_txt = f'{t["od"]}"' if t else '?'
            nombre_txt = s["nombre"]
            peso_txt = f"{float(t['row'].get('peso_lbft')):.1f} lb/ft" if t and t['row'].get('peso_lbft') else ""
            meta_txt = s["row"].get("metalurgia") or s["row"].get("notas") or ""
            prof_txt = f"{y:,.0f} md"
            
            lbl = f"Camisa {od_t_txt} {nombre_txt}<br>{peso_txt} {meta_txt}<br>{prof_txt}"
            
            annotations.append(dict(
                x=x_label_align,
                y=y_visual + offset_lbl, 
                text=lbl, 
                showarrow=False, xanchor="right", align="right", 
                font=dict(size=9, color="black"), bgcolor="rgba(0,0,0,0)"
            ))

    for ms in mule_shoes:
        y, t = ms["y"], ms["tubing"]
        
        # 1. Recuperar geometría del tubing en ese punto
        if t: 
            x_izq, x_der = t["x0"], t["x1"]
        else: 
            # Fallback visual si no encuentra tubing
            w_def = 3.5 * ESCALA_X * 0.7
            x_izq, x_der = -w_def/2, w_def/2
        
        # 2. Configuración de la figura
        # Altura de la zapata
        h_shoe = 20.0 
        
        # Calcular coordenadas para el bisel (corte diagonal)
        # El corte va desde y (punta larga) hasta y - h_shoe (base recta)
        # Ojo: 'y' es la profundidad ingresada. Asumiremos que 'y' es la punta de abajo (el final).
        
        offset_fig = float(ms["row"].get("fig_offset") or 0)
        y_tip = y + offset_fig          # Punta inferior (lado largo)
        y_top = y_tip - h_shoe          # Tope superior (conexión con tubing)
        
        # El bisel sube un poco en el lado corto
        h_bevel = h_shoe * 0.4          # Qué tanto sube el corte diagonal
        y_short = y_tip - h_bevel       # Punta inferior (lado corto)

        # 3. Dibujar el Polígono (Mule Shoe)
        # Forma: Rectángulo arriba + corte diagonal abajo
        # Puntos: (x_izq, y_top) -> (x_der, y_top) -> (x_der, y_short) -> (x_izq, y_tip) -> cerrar
        
        path = f"M {x_izq},{y_top} L {x_der},{y_top} L {x_der},{y_short} L {x_izq},{y_tip} Z"
        
        # Relleno del mismo color que el tubing, borde negro más grueso
        sh_acc.append(dict(
            type="path", 
            path=path, 
            fillcolor="#1B4F72", # Azul oscuro sólido
            line=dict(color="black", width=2), 
            layer="above"
        ))

        # 4. Etiqueta (CORREGIDO: Lado Izquierdo)
        if mostrar_acc_labels:
            offset_lbl = float(ms["row"].get("label_offset") or 0)
            
            od_t_txt = f'{t["od"]}"' if t else '?'
            nombre_txt = ms["nombre"]
            prof_txt = f"{y:,.0f} md"
            
            lbl = f"Zapata {od_t_txt} {nombre_txt}<br>{prof_txt}"
            
            annotations.append(dict(
                # --- CAMBIOS PARA EL LADO IZQUIERDO ---
                x=x_label_align,       # Posición: Borde izquierdo menos margen
                y=y_tip + offset_lbl - (h_shoe/2), 
                text=lbl, 
                showarrow=False, 
                xanchor="right",      # Anclar texto a la derecha (crece hacia la izquierda)
                align="right",        # Alinear texto a la derecha
                # --------------------------------------
                font=dict(size=9, color="black"), 
                bgcolor="rgba(0,0,0,0)"
            ))
    for p in plugs:
        y, t = p["y"], p["tubing"]
        
        # Calcular posición visual (Y)
        offset_fig = float(p["row"].get("fig_offset") or 0)
        y_visual = y + offset_fig
        
        # Geometría: Dentro del Tubing
        if t: 
            # El tapón va por dentro, usamos x0 y x1 del tubing
            x_izq, x_der = t["x0"], t["x1"]
        else: 
            w_def = 2.0 * ESCALA_X
            x_izq, x_der = -w_def/2, w_def/2
        
        # Dimensiones del tapón
        h_plug = 15.0  # Altura del tapón
        yt, yb = y_visual - h_plug/2, y_visual + h_plug/2
        
        # Dibujo: Rectángulo sólido con borde
        # Usamos un color distintivo (ej. Rojo Oscuro o Gris Plomo)
        sh_acc.append(dict(
            type="rect", 
            x0=x_izq, y0=yt, x1=x_der, y1=yb, 
            line=dict(color="black", width=1), 
            fillcolor="#8B0000", # Rojo oscuro (DarkRed) para indicar bloqueo
            layer="above"
        ))

        # Etiqueta (Alineada a la derecha igual que los demás)
        if mostrar_acc_labels:
            offset_lbl = float(p["row"].get("label_offset") or 0)
            
            od_t_txt = f'{t["od"]}"' if t else '?'
            nombre_txt = p["nombre"]
            prof_txt = f"{y:,.0f} md"
            
            lbl = f"Tapón {od_t_txt} {nombre_txt}<br>{prof_txt}"
            
            annotations.append(dict(
                x=x_label_align,  # Usando la variable unificada derecha
                y=y_visual + offset_lbl, 
                text=lbl, 
                showarrow=False, 
                xanchor="right", 
                align="right", 
                font=dict(size=9, color="black"), 
                bgcolor="rgba(0,0,0,0)"
            ))

    for p in pbrs:
        y, t = p["y"], p["tubing"]
        
        # Calcular posición visual (Y)
        offset_fig = float(p["row"].get("fig_offset") or 0)
        y_visual = y + offset_fig
        
        # Geometría
        if t: 
            # Usamos el ancho del tubing como base
            w_t = t["x1"] - t["x0"]
            xc = (t["x1"] + t["x0"]) / 2
        else: 
            w_t = 3.5 * ESCALA_X * 0.7
            xc = 0
        
        # El PBR se dibuja un poco más ancho que el tubing (ej. 20% más)
        w_pbr = w_t * 1.2
        x_izq, x_der = xc - w_pbr/2, xc + w_pbr/2
        
        # Altura del PBR (ej. 40 unidades)
        h_pbr = 40.0
        yt, yb = y_visual - h_pbr/2, y_visual + h_pbr/2
        
        # Dibujo: Cilindro Gris Metálico
        sh_acc.append(dict(
            type="rect", 
            x0=x_izq, y0=yt, x1=x_der, y1=yb, 
            line=dict(color="black", width=1), 
            fillcolor="#708090", # SlateGray (Gris metálico)
            layer="above"
        ))
        
        # Decoración: Líneas verticales internas para simular brillo/pulido
        w_inner = w_pbr * 0.6
        xi_in, xd_in = xc - w_inner/2, xc + w_inner/2
        sh_acc.append(dict(type="line", x0=xi_in, y0=yt, x1=xi_in, y1=yb, line=dict(color="#D3D3D3", width=1), layer="above"))
        sh_acc.append(dict(type="line", x0=xd_in, y0=yt, x1=xd_in, y1=yb, line=dict(color="#D3D3D3", width=1), layer="above"))

        # Etiqueta (Usando la alineación unificada)
        if mostrar_acc_labels:
            offset_lbl = float(p["row"].get("label_offset") or 0)
            
            od_t_txt = f'{t["od"]}"' if t else '?'
            nombre_txt = p["nombre"]
            prof_txt = f"{y:,.0f} md"
            
            lbl = f"PBR {od_t_txt} {nombre_txt}<br>{prof_txt}"
            
            annotations.append(dict(
                x=x_label_align,  # Variable unificada (se ajusta a izq o der según configures arriba)
                y=y_visual + offset_lbl, 
                text=lbl, 
                showarrow=False, 
                # Ajusta estos anchor según si tus etiquetas están a la Izquierda o Derecha
                xanchor="right",  # "right" para etiquetas a la izquierda del pozo
                align="right",    
                font=dict(size=9, color="black"), 
                bgcolor="rgba(0,0,0,0)"
            ))
    # -----------------------------------------------------------
    # DIBUJAR NIPLES DE ASENTAMIENTO (LANDING NIPPLES)
    # -----------------------------------------------------------
    for n in nipples:
        y, t = n["y"], n["tubing"]
        
        # Calcular posición visual (Y)
        offset_fig = float(n["row"].get("fig_offset") or 0)
        y_visual = y + offset_fig
        
        # Geometría
        if t: 
            w_t = t["x1"] - t["x0"]
            xc = (t["x1"] + t["x0"]) / 2
        else: 
            w_t = 3.5 * ESCALA_X * 0.7
            xc = 0
        
        # El Niple es ligeramente más ancho que el tubing (ej. 15%)
        w_nip = w_t * 1.15
        x_izq, x_der = xc - w_nip/2, xc + w_nip/2
        
        # Altura del Niple (corto, ej. 12 unidades)
        h_nip = 12.0
        yt, yb = y_visual - h_nip/2, y_visual + h_nip/2
        
        # Dibujo: Rectángulo Gris Oscuro
        sh_acc.append(dict(
            type="rect", 
            x0=x_izq, y0=yt, x1=x_der, y1=yb, 
            line=dict(color="black", width=1), 
            fillcolor="#696969", # DimGray
            layer="above"
        ))
        
        # Decoración: Pequeñas muescas internas para indicar perfil
        # Dos líneas horizontales pequeñas dentro del niple
        sh_acc.append(dict(type="line", x0=x_izq, y0=y_visual-2, x1=x_der, y1=y_visual-2, line=dict(color="black", width=1), layer="above"))
        sh_acc.append(dict(type="line", x0=x_izq, y0=y_visual+2, x1=x_der, y1=y_visual+2, line=dict(color="black", width=1), layer="above"))

        # Etiqueta (Usando la alineación unificada)
        if mostrar_acc_labels:
            offset_lbl = float(n["row"].get("label_offset") or 0)
            
            od_t_txt = f'{t["od"]}"' if t else '?'
            nombre_txt = n["nombre"]
            prof_txt = f"{y:,.0f} md"
            
            lbl = f"Niple {od_t_txt} {nombre_txt}<br>{prof_txt}"
            
            annotations.append(dict(
                x=x_label_align,  # Variable unificada
                y=y_visual + offset_lbl, 
                text=lbl, 
                showarrow=False, 
                # Ajusta estos anchor según tu configuración actual (Left o Right)
                # Si tus etiquetas están a la IZQUIERDA del pozo:
                xanchor="right",  
                align="right",
                # Si las moviste a la DERECHA del pozo, usa xanchor="left", align="left"
                
                font=dict(size=9, color="black"), 
                bgcolor="rgba(0,0,0,0)"
            ))
    # -----------------------------------------------------------
    # DIBUJAR MANDRILES DE BN (SIDE POCKET MANDRELS)
    # -----------------------------------------------------------
    for m in mandrels_bn:
        y, t = m["y"], m["tubing"]
        
        # Calcular posición visual (Y)
        offset_fig = float(m["row"].get("fig_offset") or 0)
        y_visual = y + offset_fig
        
        # Geometría base
        if t: 
            w_t = t["x1"] - t["x0"]
            xc = (t["x1"] + t["x0"]) / 2
        else: 
            w_t = 3.5 * ESCALA_X * 0.7
            xc = 0
        
        w_man = w_t * 1.8
        x_izq, x_der = xc - w_man/2, xc + w_man/2
        h_man = 35.0
        yt, yb = y_visual - h_man/2, y_visual + h_man/2
        
        # Dibujo: OVALO
        path_oval = f"M {xc},{yt} Q {x_der},{yt} {x_der},{y_visual} Q {x_der},{yb} {xc},{yb} Q {x_izq},{yb} {x_izq},{y_visual} Q {x_izq},{yt} {xc},{yt} Z"

        sh_acc.append(dict(
            type="path", 
            path=path_oval, 
            line=dict(color="black", width=1), 
            fillcolor="#778899", 
            layer="above"
        ))
        
        # Detalle: Bolsa (Pocket)
        r_pkt = w_man * 0.15
        x_pkt = xc + (w_man * 0.25)
        sh_acc.append(dict(
            type="circle",
            x0=x_pkt - r_pkt, y0=y_visual - r_pkt,
            x1=x_pkt + r_pkt, y1=y_visual + r_pkt,
            line=dict(color="black", width=1),
            fillcolor="white",
            layer="above"
        ))

        # Etiqueta (CORREGIDA PARA ALINEACIÓN UNIFICADA)
        if mostrar_acc_labels:
            offset_lbl = float(m["row"].get("label_offset") or 0)
            
            od_t_txt = f'{t["od"]}"' if t else '?'
            nombre_txt = m["nombre"]
            prof_txt = f"{y:,.0f} md"
            
            lbl = f"Mandril BN {od_t_txt} {nombre_txt}<br>{prof_txt}"
            
            annotations.append(dict(
                # 1. Usar la misma X que los demás accesorios
                x=x_label_align,  
                
                y=y_visual + offset_lbl, 
                text=lbl, 
                showarrow=False, 
                
                # 2. Alinear a la derecha (para etiquetas que están del lado izquierdo del pozo)
                xanchor="right",
                align="right",
                
                font=dict(size=9, color="black"), 
                bgcolor="rgba(0,0,0,0)"
            ))

    # -----------------------------------------------------------
    # DIBUJAR INTERVENCIONES (Soporta Casing y Tubing con escala correcta)
    # -----------------------------------------------------------
    if disparos_data:
        sh_cemento = []
        sh_metal = []

        for disp in disparos_data:
            try:
                sarta_nom = str(disp.get("sarta", "")).strip()
                top_orig = float(disp.get("top", 0))
                bot_orig = float(disp.get("bottom", 0))
                
                # --- LEER OFFSETS ---
                off_fig = float(disp.get("fig_offset") or 0)
                off_lbl = float(disp.get("label_offset") or 0)

                # Calcular profundidades VISUALES (para el dibujo)
                top_d = top_orig + off_fig
                bot_d = bot_orig + off_fig
                
                raw_type = disp.get("raw_type", "disparo")
                # Fallback tipos
                if not raw_type:
                    val_tipo = str(disp.get("tipo_int", "")).lower()
                    if "cemento" in val_tipo: raw_type = "cemento"
                    elif "mec" in val_tipo or "hierro" in val_tipo: raw_type = "hierro"
                    elif "punch" in val_tipo: raw_type = "puncher"
                    else: raw_type = "disparo"
            except: continue
            
            if bot_d < top_d: top_d, bot_d = bot_d, top_d
            profundidades.extend([top_d, bot_d])

            # 1. BUSCAR GEOMETRÍA Y TIPO DE TUBO
            target_od = 0.0
            target_id = 0.0
            es_tubing = False 
            
            # A) Buscar en Casing
            for c in casing_data:
                if str(c.get("nominal", "")).strip() == sarta_nom:
                    target_od = float(c.get("od_pulg", 0))
                    target_id = float(c.get("id_pulg", 0))
                    es_tubing = False
                    break
            
            # B) Buscar en Tubing
            if target_od <= 0:
                for t in tubing_data:
                    if str(t.get("nominal", "")).strip() == sarta_nom:
                        target_od = float(t.get("od_pulg", 0))
                        target_id = float(t.get("id_pulg", 0))
                        es_tubing = True
                        break

            # C) Búsqueda Geométrica (Si falla el nombre)
            if target_od <= 0:
                mid_d = (top_d + bot_d) / 2
                # 1. Prioridad Tubing
                t_cands = [g for g in tubing_geom if g["y0"] <= mid_d <= g["y1"]]
                if t_cands:
                    best = min(t_cands, key=lambda x: x["od"])
                    target_od = best["od"]
                    target_id = target_od * 0.85
                    es_tubing = True
                
                # 2. Si no, Casing
                if target_od <= 0:
                    c_cands = [g for g in casing_geom if g["y0"] <= mid_d <= g["y1"]]
                    if c_cands:
                        best = min(c_cands, key=lambda x: x["od"])
                        target_od = best["od"]
                        try: target_id = float(best["row"].get("id_pulg", 0))
                        except: target_id = target_od * 0.88
                        es_tubing = False

            if target_od <= 0: target_od = 7.0
            if target_id <= 0: target_id = target_od * 0.85

            # Factor de escala visual (solo afecta tubing para que coincida con el gráfico)
            factor_visual = 0.7 if es_tubing else 1.0 
            
            # 2. DIBUJAR SEGÚN TIPO
            
            # D) PUNCHER (Líneas Naranjas - SIN USO DE path_l)
            if raw_type == "puncher":
                altura_min_visual = 50.0 
                if (bot_d - top_d) < altura_min_visual:
                    centro = (top_d + bot_d) / 2
                    top_d = centro - (altura_min_visual / 2)
                    bot_d = centro + (altura_min_visual / 2)

                radio_x = (target_od * ESCALA_X * factor_visual) / 2.0 
                
                # Línea Izquierda
                sh_metal.append(dict(
                    type="line", 
                    x0=-radio_x, x1=-radio_x, 
                    y0=top_d, y1=bot_d, 
                    line=dict(color="#FF8C00", width=4, dash="dash"), 
                    layer="above"
                ))
                # Línea Derecha
                sh_metal.append(dict(
                    type="line", 
                    x0=radio_x, x1=radio_x, 
                    y0=top_d, y1=bot_d, 
                    line=dict(color="#FF8C00", width=4, dash="dash"), 
                    layer="above"
                ))

            # A) DISPAROS (Triángulos Rojos)
            elif raw_type == "disparo":
                radio_x = (target_od * ESCALA_X * factor_visual) / 2.0
                dx = 5.0 * ESCALA_X; dy = 2.0; paso = 15.0          
                z_curr = top_d
                # Asegurar dibujo
                if bot_d <= top_d: bot_d = top_d + 0.5
                
                while z_curr <= bot_d:
                    # Izquierda (Hacia afuera)
                    xl = -radio_x
                    path_l = f"M {xl},{z_curr - 1.0} L {xl - dx},{z_curr} L {xl},{z_curr + 1.0} Z"
                    # Derecha (Hacia afuera)
                    xr = radio_x
                    path_r = f"M {xr},{z_curr - 1.0} L {xr + dx},{z_curr} L {xr},{z_curr + 1.0} Z"
                    
                    sh_metal.append(dict(type="path", path=path_l, fillcolor="red", line=dict(width=0), layer="above"))
                    sh_metal.append(dict(type="path", path=path_r, fillcolor="red", line=dict(width=0), layer="above"))
                    z_curr += paso

            # B) TAPÓN CEMENTO
            elif raw_type == "cemento":
                ancho_tap = target_id * ESCALA_X * factor_visual 
                x0_tap, x1_tap = -ancho_tap / 2.0, ancho_tap / 2.0
                sh_cemento.append(dict(type="rect", x0=x0_tap, x1=x1_tap, y0=top_d, y1=bot_d, fillcolor="rgba(128, 128, 128, 0.8)", line=dict(color="black", width=1), layer="above"))
                zp = top_d; h_patron = 5.0
                while zp < bot_d:
                    sh_cemento.append(dict(type="line", x0=x0_tap, y0=zp, x1=x1_tap, y1=zp+2, line=dict(color="rgba(255,255,255,0.3)", width=1), layer="above"))
                    zp += h_patron

            # C) TAPÓN HIERRO
            elif raw_type == "hierro":
                altura_min = 50.0 
                if (bot_d - top_d) < altura_min: bot_d = top_d + altura_min
                h_total = bot_d - top_d
                
                w_id = target_id * ESCALA_X * factor_visual 
                w_body = w_id * 0.80             
                x_izq, x_der = -w_id/2, w_id/2
                xb_izq, xb_der = -w_body/2, w_body/2 
                
                # Cuerpo
                sh_metal.append(dict(type="rect", x0=xb_izq, x1=xb_der, y0=top_d, y1=bot_d, fillcolor="#495057", line=dict(color="black", width=1), layer="above"))
                # Sello
                h_sello = h_total * 0.40
                y_sello_top = top_d + (h_total/2) - (h_sello/2)
                y_sello_bot = top_d + (h_total/2) + (h_sello/2)
                sh_metal.append(dict(type="rect", x0=x_izq, x1=x_der, y0=y_sello_top, y1=y_sello_bot, fillcolor="black", line=dict(width=0), layer="above"))
                # Cuñas
                h_slip = h_total * 0.20
                yt_slip = top_d; yb_slip = yt_slip + h_slip
                sh_metal.append(dict(type="path", path=f"M {xb_izq},{yb_slip} L {x_izq},{yt_slip} L {x_izq},{yb_slip} Z", fillcolor="#333", line_width=1, layer="above"))
                sh_metal.append(dict(type="path", path=f"M {xb_der},{yb_slip} L {x_der},{yt_slip} L {x_der},{yb_slip} Z", fillcolor="#333", line_width=1, layer="above"))
                yb_slip_b = bot_d; yt_slip_b = yb_slip_b - h_slip
                sh_metal.append(dict(type="path", path=f"M {xb_izq},{yt_slip_b} L {x_izq},{yb_slip_b} L {x_izq},{yt_slip_b} Z", fillcolor="#333", line_width=1, layer="above"))
                sh_metal.append(dict(type="path", path=f"M {xb_der},{yt_slip_b} L {x_der},{yb_slip_b} L {x_der},{yt_slip_b} Z", fillcolor="#333", line_width=1, layer="above"))

            # --- 4. ETIQUETA ---
            if mostrar_acc_labels:
                lbl_name = raw_type.capitalize()
                if raw_type == "cemento": lbl_name = "Tapón Cemento"
                elif raw_type == "hierro": lbl_name = "Tapón Mecánico"
                elif raw_type == "puncher": lbl_name = "Puncher"
                
                rango = f"{top_orig:,.0f} - {bot_orig:,.0f}" if raw_type != "disparo" else f"{top_orig:,.0f} - {bot_orig:,.0f}"
                txt_lbl = f"{lbl_name} {target_od}\"<br>{rango} md"
                
                y_lbl = ((top_d + bot_d) / 2) + off_lbl

                annotations.append(dict(
                    x=x_label_align,
                    y=y_lbl,
                    text=txt_lbl,
                    showarrow=False,
                    xanchor="right",
                    align="right",
                    font=dict(size=9, color="black"),
                    bgcolor="rgba(0,0,0,0)"
                ))
        
        # Orden de dibujo: Cemento abajo, Metal (tapones, disparos, puncher) arriba
        sh_acc.extend(sh_cemento)
        sh_acc.extend(sh_metal)


    
    
    shapes.extend(sh_anulares)
    shapes.extend(sh_casing)
    shapes.extend(sh_tubing)
    shapes.extend(sh_acc)


    if mostrar_casing_labels:
        for lbl in casing_labels:
            annotations.append(dict(
                x=lbl["x_right"] + 0.2, 
                y=lbl["y_mid"], 
                text=lbl["texto"], 
                showarrow=False, 
                xanchor="left", 
                align="left", 
                # --- CAMBIOS AQUÍ ---
                # 1. Quitamos 'weight': 'bold' y ajustamos tamaño a 10 (igual que tubing)
                font=dict(size=10, color="black"), 
                # 2. Cambiamos el fondo a totalmente transparente
                bgcolor="rgba(0,0,0,0)" 
            ))
    if "tubing-labels" in annot_options:
        max_od = max((g["od"] for g in casing_geom + tubing_geom), default=5.0)
        for lbl in tubing_labels:
            annotations.append(dict(x=-(max_od*ESCALA_X/2)-0.4, y=lbl["y_mid"], text=lbl["texto"], showarrow=False, xanchor="right", align="right", font=dict(size=10), bgcolor="rgba(0,0,0,0)"))

    if acc_y and mostrar_acc_markers:
        traces.append(go.Scatter(x=[0]*len(acc_y), y=acc_y, mode="markers+text" if mostrar_acc_labels else "markers", marker=dict(size=10, symbol="diamond", color="#333333"), text=acc_text, textposition="middle right", showlegend=False))

    y_max_elements = max(profundidades) if profundidades else 0
    y_planned = 0
    unit_ui = (unidades_data or {}).get("profundidad", "m")

    if datos_pozo:
        pm = datos_pozo.get("profundidad_planeada_m")
        if pm is not None:
            try:
                y_planned = float(pm) * 3.28084 if unit_ui == "ft" else float(pm)
            except: pass
    
    margin = 100.0 if unit_ui == "m" else 328.0 
    y_max = y_planned + margin if y_planned > 0 else (y_max_elements + margin if y_max_elements > 0 else (1000 if unit_ui == "m" else 3280))
    
    if casing_geom:
        d_h = sorted(list(set([g["y0"] for g in casing_geom] + [g["y1"] for g in casing_geom])))
        for i in range(len(d_h)-1):
            z0, z1 = d_h[i], d_h[i+1]
            activos = [g for g in casing_geom if g["y0"] <= (z0+z1)/2 <= g["y1"]]
            if activos:
                outer = max(activos, key=lambda g: g["od"])
                if "descubierto" not in str(outer.get("tipo","")).lower():
                    h_od = float(outer.get("hole_od") or recommended_hole_od(outer["od"]))
                    if h_od <= outer["od"]: h_od = outer["od"] + HOLE_MARGIN_MIN
                    x_h = (h_od * ESCALA_X) / 2
                    shapes.append(dict(type="line", x0=-x_h, y0=z0, x1=-x_h, y1=z1, line=dict(color="gray", width=1, dash="dot"), layer="below"))
                    shapes.append(dict(type="line", x0=x_h, y0=z0, x1=x_h, y1=z1, line=dict(color="gray", width=1, dash="dot"), layer="below"))

    # -----------------------------------------------------------
    # DIBUJAR TABLA DE ELEVACIONES (Esquina Superior Izquierda)
    # -----------------------------------------------------------
    if elevacion_data:
        tipo_pozo = elevacion_data.get("tipo_pozo", "marino")
        filas_texto = []
        
        titulo = "<b>DATOS DE ELEVACIÓN</b>"
        filas_texto.append(titulo)
        
        def add_line(label, key):
            val = elevacion_data.get(key)
            if val is not None and str(val).strip() != "":
                filas_texto.append(f"{label}: {val} m")

        if tipo_pozo == "marino":
            filas_texto.append("<i>(Pozo Marino)</i>")
            add_line("EMR - Lecho Marino", "emr_lm")
            add_line("EMR - Nivel Mar", "emr_nm")
            add_line("EMR - Yugos", "emr_yugos_m")
            add_line("Tirante Agua (TA)", "ta")
        else:
            filas_texto.append("<i>(Pozo Terrestre)</i>")
            add_line("EMR - Suelo", "emr_suelo")
            add_line("EMR - Yugos", "emr_yugos_t")
            add_line("EMR - Contrapozo", "emr_contra")

        if len(filas_texto) > 1:
            texto_tabla = "<br>".join(filas_texto)
            
            annotations.append(dict(
                x=0.01,
                y=0.97,
                xref="paper", 
                yref="paper",
                text=texto_tabla,
                showarrow=False,
                align="left",
                font=dict(size=10, color="black", family="Arial"),
                
                # --- CAMBIO AQUÍ: Fondo Transparente ---
                bgcolor="rgba(0,0,0,0)",  # Transparente
                bordercolor="black",
                borderwidth=0,
                borderpad=0
                # ---------------------------------------
            )) 

    fig.update_xaxes(showgrid=False, zeroline=False, showticklabels=False, range=[-3, 3] if not x_range else x_range, fixedrange=False)
    fig.update_yaxes(autorange="reversed", showgrid=True, zeroline=False, title=f"Profundidad ({unidad_prof}d)", range=[y_max, -50])
    fig.update_layout(
        template="plotly_white", 
        plot_bgcolor=bg_color,      # <--- USAR LA VARIABLE AQUÍ
        paper_bgcolor="#ffffff", 
        margin=dict(l=60, r=20, t=10, b=0), 
        shapes=shapes, 
        annotations=annotations
    )
    
    for tr in traces: fig.add_trace(tr)
    return fig
# ----------------------------------------------------------
# Callback de actualización del esquemático
# ----------------------------------------------------------
@app.callback(
    Output("graph-esquematico", "figure"),
    Input("store-casing", "data"),
    Input("store-tubing", "data"),
    Input("store-anulares", "data"),
    Input("store-disparos", "data"),
    Input("store-accesorios", "data"),
    Input("layers-checklist", "value"),
    Input("x-range", "value"),
    Input("annot-options", "value"),
    Input("store-anotaciones", "data"),
    Input("store-datos-pozo", "data"), 
    Input("bg-color-selector", "value"),
    Input("store-elevacion", "data"),
    State("store-unidades", "data"),
    Input("tabs-datos", "value"),
)
def actualizar_grafica_esquematico(
    casing_store,
    tubing_store,
    anulares_store,
    disparos_store,
    accesorios_store,
    capas_visibles,
    x_range,
    annot_options,
    custom_annots,
    datos_pozo,
    bg_color,
    elevacion_data,
    unidades_data,
    active_tab,
):
    return construir_figura_esquematico(
        casing_store,
        tubing_store,
        anulares_store,
        disparos_store,
        accesorios_store,
        capas_visibles,
        unidades_data,
        x_range,
        annot_options,
        custom_annots,
        datos_pozo,
        bg_color,
        elevacion_data
    )

# =============================================================================
# CALLBACK UNIFICADO: CONTROL DE PESTAÑAS (TABS)
# =============================================================================
@app.callback(
    Output("tabs-content", "children"),
    [
        Input("tabs-datos", "value"),
        Input("store-casing", "data"),
        Input("store-tubing", "data"),
        Input("store-anulares", "data"),
        Input("store-accesorios", "data"),
        Input("store-disparos", "data"),
        Input("store-elevacion", "data"),
        # -------------------
    ]
)

def render_tabs_content(tab_value, casing_data, tubing_data, anulares_data, accesorios_data, disparos_data, elevacion_data):
    
    if tab_value == "tab-datos-pozo":
        return layout_tab_datos_pozo()

    elif tab_value == "tab-elevacion":
        return layout_tab_elevacion(elevacion_data)      
    
    elif tab_value == "tab-casing":
        return layout_tab_casing(casing_data)
    
    elif tab_value == "tab-tubing":
        return layout_tab_tubing(tubing_data)
    
    # --- NUEVA LÓGICA PARA DISPAROS ---
    elif tab_value == "tab-disparos":
        return layout_tab_disparos(disparos_data, casing_data, tubing_data)
    # ----------------------------------

    elif tab_value == "tab-anulares":
        return layout_tab_anulares(anulares_data)
    
    elif tab_value == "tab-accesorios":
        return layout_tab_accesorios(accesorios_data)

app.layout = layout_principal()

if __name__ == "__main__":
    print("[EasySchec] Iniciando servidor Dash en http://127.0.0.1:8051/ ...")
    app.run(debug=True, port=8051)