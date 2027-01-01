"""
EQUIPO DE DISEÑO DE PORTADAS (Agentes 38, 39 y 40)
==================================================
Nace del pedido del usuario (28-ago-2026): "cuando la portada es muy
llamativa atrae mucho a activarla así el título no sea lo que está
buscando". Se hizo una investigación EXCLUSIVA de portadas:

EVIDENCIA REAL (no teoría) — análisis de las miniaturas descargadas de los
151 videos ganadores del estudio de 1.630 videos (canales <5K subs con
1K+ vistas en 15 días), comparadas con las de nuestro propio canal:

  1) Los mega-ganadores del nicho salud usan TEXTO GIGANTE en bloques de
     color: amarillo sobre negro/rojo ("STOP Taking Magnesium..." 248K,
     "SÓ 1 COLHER NO CAFÉ" 58K, "AÑADE ESTO A TU AGUA" 55K,
     "107 AÑOS ELIMINA CUALQUIER DOLOR" 152K). El texto ocupa 40-60% de
     la imagen y se lee PERFECTO a tamaño de celular (168x94 px).
  2) Rostro NO es obligatorio (solo 44% de ganadores lo tienen; el
     aguacate en macro hizo 1.26M): lo que SÍ es constante es UN solo
     sujeto protagonista (alimento en macro o persona mayor feliz) +
     bloque de texto + saturación alta. Los mega-ganadores (top 20)
     tienen saturación medida 116 vs 101 del resto.
  3) Nuestras portadas actuales (verificadas bajando las 15 del canal):
     texto pequeño, gris, fondos oscuros apagados → exactamente lo
     contrario de los ganadores. Es el eslabón más débil del canal.
  4) Investigación externa 2026 coincide: texto 3-4 palabras máx, fuente
     bold 700+, contraste alto, un solo elemento director (flecha/círculo),
     diseñar para 168x94, y probar variantes (A/B).

EL EQUIPO:
  - Agente 38 DIRECTOR DE PORTADA: usa la cascada LLM para diseñar el
    CONCEPTO (estilo, palabras exactas, qué mostrar en el fondo) siguiendo
    los patrones validados. Devuelve 2 conceptos distintos (variantes).
  - Agente 39 FÁBRICA DE PORTADA: renderiza cada concepto: fondo IA
    (Pollinations flux → respaldo Cloudflare FLUX → respaldo fotograma),
    tipografía Anton (la misma familia visual de los canales virales),
    bloques amarillo/negro/rojo, cifra gigante, saturación reforzada,
    marca del canal.
  - Agente 40 AUDITOR DE PORTADA: mira las 2 variantes con Gemini
    flash-lite VISION (cuota separada, verificado) con una rúbrica de CTR
    y elige la ganadora; si no hay visión disponible, decide con métricas
    locales (saturación/viveza medidas con la misma técnica del estudio).

Si TODO el equipo falla, se cae con gracia a la miniatura clásica
(agents/thumbnail.py), así que nunca se queda un video sin portada.
"""
import base64
import json
import os
import random
import re
import time
import urllib.parse

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from agents.utils import log, load_config, load_state, save_state
from agents.control_calidad_idioma import normalizar_lineas_portada

TAMANO = (1280, 720)

AMARILLO = (255, 214, 0)
ROJO = (222, 30, 30)
NEGRO = (12, 12, 12)
BLANCO = (255, 255, 255)

_PALABRAS_PORTADA_QUEMADAS = {
    "ALTO", "ERROR", "NUNCA", "MITO", "SECRETO", "VERDAD", "CUIDADO", "STOP",
    # AUDITORÍA 31-dic-2026: "ALERTA"/"RIESGO" se repitieron en casi todas
    # las portadas recientes ("PIERNA EN ALERTA", "PIERNA EN RIESGO",
    # "ALERTA PIERNA", "60 ALERTA NOCHE") y pierden fuerza + se ven plantilla.
    "ALERTA", "RIESGO"
}
_APERTURAS_TITULO_QUEMADAS = [
    "el error",
    "la verdad sobre",
    "remedio natural para",
    "nunca hagas",
    "hábitos",
    "habitos",
]


# ---------------------------------------------------------------------------
# Utilidades compartidas
# ---------------------------------------------------------------------------

def _ruta_fuente_titulo():
    """Anton: tipografía condensada ultra-negra, la misma familia visual que
    usan las miniaturas ganadoras analizadas. Viaja con el proyecto."""
    aqui = os.path.dirname(os.path.abspath(__file__))
    candidatos = [
        os.path.join(aqui, "..", "assets", "fonts", "Anton-Regular.ttf"),
        os.path.join(aqui, "..", "assets", "fonts", "ArchivoBlack-Regular.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for c in candidatos:
        if os.path.exists(c):
            return c
    return None


def _fuente(tam):
    ruta = _ruta_fuente_titulo()
    if ruta:
        return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default()


def _prompt_tematica_base(titulo: str, keyword: str) -> str:
    """Prompt de fondo con prioridad al TEMA, no a un rostro genérico.

    Regla pedida por el usuario el 03-sep-2026: la portada debe mostrar algo
    claramente relacionado con el tema y de alto impacto. Si aparece una
    persona, debe reforzar el tema, no sustituirlo."""
    texto = f"{keyword} {titulo}".lower()
    if any(x in texto for x in ["seta", "setas", "hongo", "hongos", "ostra", "mushroom"]):
        return ("extreme macro professional photo of fresh oyster mushrooms, single mushroom cluster as the main subject, "
                "dramatic warm side lighting, dark clean background on the left, vivid saturated colors, appetizing texture, no text, no watermark")
    if any(x in texto for x in ["magnesio", "magnesium"]):
        return ("close-up professional photo of magnesium capsules and magnesium powder on a spoon next to a glass of water, "
                "supplement as the main subject on the right half of the frame, dark clean background on the left, vivid saturated colors, no text, no watermark")
    if any(x in texto for x in ["intestino", "intestinal", "digest", "microbioma"]):
        return ("close-up professional photo of yogurt kefir oats berries and chia seeds in a bowl, digestive health concept, "
                "bowl as the main subject on the right half of the frame, dark clean background on the left, vivid saturated colors, appetizing natural lighting, no text, no watermark")
    if any(x in texto for x in ["pierna", "piernas", "circul", "remolacha", "beet", "jengibre", "ginger"]):
        return ("professional photo of a vivid beet or ginger drink in the foreground with older adult legs walking in soft focus behind it, "
                "drink as the main subject on the right half of the frame, dark clean background on the left, vivid saturated colors, no text, no watermark")
    if any(x in texto for x in ["cortisol", "dormir", "sueño", "sueno", "insomnio"]):
        return ("dramatic professional photo of a glowing digital alarm clock showing 3:00 AM on a bedside table, sleepless older adult blurred in bed behind it, "
                "alarm clock as the main subject on the right half of the frame, dark clean background on the left, vivid saturated colors, no text, no watermark")
    if any(x in texto for x in ["música", "musica", "frecuencia", "frecuencias", "sonido", "sonidos", "estrés", "estres", "relajante"]):
        return ("professional photo of large headphones and a smartphone with a calm audio interface on a bedside table, older adult resting in soft focus behind, "
                "headphones as the main subject on the right half of the frame, dark clean background on the left, vivid saturated colors, no text, no watermark")
    if any(x in texto for x in ["ojo", "ojos", "visión", "vision", "vista"]):
        return ("professional photo of colorful vegetables rich in carotenoids beside a sharp close-up eye reflection, "
                "vegetables as the main subject, dark clean background, vivid saturated colors, no text, no watermark")
    if any(x in texto for x in ["miel", "honey", "ajo", "garlic", "cúrcuma", "curcuma", "té", "infusión", "infusion", "bebida", "jugo", "drink"]):
        return (f"extreme close-up professional photo clearly showing {keyword or titulo}, food or drink as the single main subject, "
                "dark clean background, vivid saturated colors, appetizing detail, no text, no watermark")
    return (f"professional photo clearly representing {keyword or titulo}, main topic element as the single hero subject, "
            "optional older adult only as secondary support, dark clean background, vivid saturated colors, high contrast, no text, no watermark")


def _fusionar_prompt_fondo(prompt_llm: str, titulo: str, keyword: str) -> str:
    base = _prompt_tematica_base(titulo, keyword)
    extra = (prompt_llm or "").strip()
    if not extra:
        return base
    return (f"{base}. {extra}. IMPORTANT: the main visible subject must be the topic element, "
            f"never a generic face-only portrait. Human optional and secondary.")


def _titulos_recientes_publicados(limite: int = 8) -> list[str]:
    try:
        estado = load_state()
        videos = estado.get("videos_publicados", []) or []
        titulos = [str(v.get("titulo", "")).strip() for v in videos if str(v.get("titulo", "")).strip()]
        return titulos[-limite:]
    except Exception:
        return []



def _ganchos_portada_recientes(limite: int = 8) -> list[str]:
    try:
        estado = load_state()
        historial = estado.get("ultimos_ganchos_portada", []) or []
        return [str(x).strip().upper() for x in historial if str(x).strip()][-limite:]
    except Exception:
        return []



def _bloque_variedad_portadas() -> str:
    titulos = _titulos_recientes_publicados(8)
    ganchos = _ganchos_portada_recientes(10)
    aperturas = []
    for t in titulos[-6:]:
        aperturas.append(" ".join(t.split()[:3]).lower())
    repetidas = []
    for base in _APERTURAS_TITULO_QUEMADAS:
        if sum(1 for a in aperturas if a.startswith(base)) >= 1:
            repetidas.append(base.title())
    quemadas = sorted({g.split()[0] for g in ganchos if g.split() and g.split()[0] in _PALABRAS_PORTADA_QUEMADAS})
    error_reciente = sum(1 for t in titulos[-5:] if "error" in t.lower())
    partes = [
        "VARIEDAD OBLIGATORIA DEL CANAL:",
        "- Evita portadas gemelas o con sensación de plantilla.",
        "- Ideal: 2 líneas y solo 2 a 4 palabras en total.",
        "- El texto debe dejar respirar la imagen: en horizontal puede ocupar hasta ~48% del ancho útil (antes 28% quedaba tan pequeño que era ilegible en el celular).",
        "- NUNCA inventes una cifra: solo puedes mostrar un número o % si ese número exacto aparece en el título del video.",
        "- No repitas como gancho ALERTA ni RIESGO: úsalos solo si el tema es una urgencia real y ya no se usaron en las últimas portadas.",
        "- La imagen protagonista debe ganar a simple vista; el texto acompaña, no domina.",
        "- Prefiere consecuencia, acción o señal concreta del tema antes que muletillas genéricas.",
    ]
    if repetidas:
        partes.append(f"- No abras con estas fórmulas ya repetidas en títulos recientes: {', '.join(repetidas)}.")
    if quemadas:
        partes.append(f"- No abras la portada con estas palabras ya gastadas: {', '.join(quemadas)}.")
    if error_reciente >= 2:
        partes.append("- La palabra ERROR está sobreusada en el canal reciente: PROHIBIDO usarla en esta portada.")
    return "\n".join(partes)



def _tema_portada_base(titulo: str, keyword: str) -> str:
    bruto = (keyword or titulo or "este tema")
    bruto = re.sub(r"(?i)\b(el|la|los|las|un|una|de|del|para|con|y|que|como|cómo|más|este|esta|estos|estas|error|mito|verdad|secreto|nunca|alto|stop|remedio|natural|causa|solución|solucion|mejor|peoriza)\b", " ", bruto)
    bruto = re.sub(r"\s+", " ", bruto).strip()
    palabras = [p.upper() for p in re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ0-9%]+", bruto) if len(p) > 2]
    if not palabras:
        palabras = [p.upper() for p in re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ0-9%]+", titulo or keyword or "") if len(p) > 2]
    if not palabras:
        return "ESTE TEMA"
    return " ".join(palabras[:2])



def _lineas_locales_mas_variadas(titulo: str, keyword: str) -> list[str]:
    tema = _tema_portada_base(titulo, keyword)
    texto = f"{titulo} {keyword}".lower()
    candidatos = []
    if any(x in texto for x in ["inflam", "antiinflam"]):
        candidatos = [tema, "LA ALIMENTA"]
    elif any(x in texto for x in ["fatiga", "energ"]):
        candidatos = [tema, "TE AGOTA"]
    elif any(x in texto for x in ["cortisol"]):
        candidatos = [tema, "SUBE DE NOCHE"]
    elif any(x in texto for x in ["dormir", "sueño", "sueno", "insomnio"]):
        candidatos = [tema, "PEOR DE NOCHE"]
    elif any(x in texto for x in ["magnesio"]):
        candidatos = [tema, "ASÍ NO"]
    elif any(x in texto for x in ["hábito", "habito", "rutina"]):
        candidatos = [tema, "CAMBIA HOY"]
    elif any(x in texto for x in ["circul", "piernas"]):
        candidatos = [tema, "MUEVE MÁS"]
    elif any(x in texto for x in ["música", "musica", "frecuencia", "frecuencias"]):
        candidatos = [tema, "CUÁNDO AYUDA"]
    else:
        candidatos = [tema, "MIRA ESTO"]
    # AUDITORÍA 31-dic-2026: antes cada tema fijo devolvía SIEMPRE el mismo
    # segundo gancho ("MUEVE MÁS", "PEOR DE NOCHE"...). Si ese gancho ya se
    # usó en una portada reciente, se rota a un sinónimo para no repetir
    # plantilla video tras video.
    try:
        recientes = _ganchos_portada_recientes(10)
        gancho_actual = " ".join(candidatos[:2]).upper()
        if gancho_actual in recientes and len(candidatos) > 1:
            sinónimos = {
                "LA ALIMENTA": ["LA SUBE", "SIN DARTE CUENTA"],
                "TE AGOTA": ["ASI CANSA", "TODO EL DÍA"],
                "SUBE DE NOCHE": ["DE NOCHE SUBE", "NO TE DEJA DORMIR"],
                "PEOR DE NOCHE": ["DE NOCHE PEOR", "AL ACOSTARTE"],
                "ASÍ NO": ["ASI NO ES", "ERROR FRECUENTE"],
                "CAMBIA HOY": ["HAZLO HOY", "DESDE HOY"],
                "MUEVE MÁS": ["CAMINA MÁS", "SEÑAL CLAVE"],
                "CUÁNDO AYUDA": ["CUANDO SIRVE", "MIRA CUÁNDO"],
                "MIRA ESTO": ["OBSERVA ESTO", "FÍJATE EN ESTO"],
            }
            opciones = sinónimos.get(candidatos[1].upper(), ["MIRA ESTO", "OBSERVA ESTO"])
            candidatos[1] = opciones[len(recientes) % len(opciones)]
    except Exception:
        pass
    limpias = normalizar_lineas_portada(candidatos[:2])
    if not limpias:
        limpias = [tema]
    return limpias[:2]



def _recordar_gancho_portada(lineas: list[str]):
    try:
        gancho = " ".join((lineas or [])[:2]).strip().upper()
        if not gancho:
            return
        estado = load_state()
        hist = estado.get("ultimos_ganchos_portada", []) or []
        hist.append(gancho)
        estado["ultimos_ganchos_portada"] = hist[-12:]
        save_state(estado)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# AGENTE 38: DIRECTOR DE PORTADA
# ---------------------------------------------------------------------------
AGENT_DIRECTOR = "DirectorPortada"

_PROMPT_DIRECTOR = """Eres el director de arte de miniaturas de un canal de YouTube de salud natural en español para adultos mayores de 50 años. Diseñas portadas que compiten con las de los canales virales del nicho.

PATRONES VALIDADOS CON DATOS REALES (estudio 28-ago-2026 de 151 videos ganadores de canales pequeños):
- Texto GIGANTE pero compacto: ideal 2 a 4 palabras TOTALES repartidas en 2 líneas cortas (máx 2 palabras por línea en lo posible).
- Las palabras deben abrir CURIOSIDAD sin repetir el título, pero sin caer siempre en la misma muletilla. Alterna entre consecuencia, acción, comparación, señal o causa.
- AUDITORÍA REAL DEL CANAL (14-sep-2026): se detectó sobreuso visual de ERROR, STOP, NUNCA HAGAS y frases largas que tapan la imagen. Por eso aquí están PROHIBIDAS esas fórmulas salvo que sean totalmente inevitables.
- TODO el texto visible de la portada debe estar 100% en español. PROHIBIDO usar palabras en inglés como STOP, SLEEP, STRESS, SOUND o similares.
- Si el tema tiene una CIFRA potente (edad, %, cantidad), destácala.
- El fondo muestra UN SOLO protagonista y debe estar claramente relacionado con el tema.
- Si el tema menciona un alimento, bebida, suplemento, parte del cuerpo u objeto concreto, ESE elemento debe ser el protagonista del fondo. Una persona puede aparecer solo como apoyo secundario, nunca como retrato genérico único.
- PROHIBIDO: frases genéricas ("salud natural", "bienestar"), más de 7 palabras, revelar toda la respuesta, o portadas de solo rostro cuando el tema permite mostrar algo más concreto.

TITULO DEL VIDEO: "{titulo}"
TEMA/PALABRA CLAVE: "{keyword}"

{bloque_variedad}

Devuelve SOLO un JSON válido (sin markdown, sin explicación) con 2 variantes distintas:
{{"variantes": [
 {{"estilo": "bloque_amarillo", "lineas": ["LINEA 1", "LINEA 2", "LINEA 3"], "linea_destacada": 1, "cifra": "", "prompt_fondo": "descripcion en INGLES de la foto de fondo, un solo sujeto, subject positioned on the right half of the frame, dark simple background on the left half, vivid saturated colors, professional photography"}},
 {{"estilo": "cifra_gigante" o "alerta_roja", "lineas": [...], "linea_destacada": 0, "cifra": "60" o "", "prompt_fondo": "..."}}
]}}

Reglas del JSON:
- "lineas": idealmente 2 líneas, cada una de 1 a 2 palabras, EN MAYÚSCULAS, español.
- "linea_destacada": índice (0-based) de la línea que va en bloque amarillo.
- "cifra": solo si el estilo es cifra_gigante (un número corto, ej "60", "90%", "1"). Si no, "".
- "prompt_fondo": en inglés, foto realista, sujeto a la DERECHA del encuadre, fondo simple oscuro a la izquierda, colores vivos, sin texto, persona completamente vestida si aparece alguien, apto para todo público.
- En "prompt_fondo" el protagonista debe ser el ELEMENTO DEL TEMA; una persona sola no basta si el tema permite mostrar un objeto, alimento, bebida, suplemento o parte del cuerpo."""


def _extraer_json(texto: str):
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?", "", texto).strip()
    texto = re.sub(r"```$", "", texto).strip()
    ini, fin = texto.find("{"), texto.rfind("}")
    if ini < 0 or fin <= ini:
        raise ValueError("sin JSON")
    return json.loads(texto[ini:fin + 1])


def _concepto_local(titulo: str, keyword: str):
    """Respaldo sin LLM: concepto decente construido con reglas locales."""
    conectores = {"de", "del", "la", "el", "los", "las", "para", "con", "en", "y",
                  "a", "un", "una", "que", "tu", "su", "al", "como", "cómo", "más",
                  "sin", "este", "esta", "estos", "estas", "lo", "te", "se", "si"}
    palabras = [p for p in re.findall(r"[\wÁÉÍÓÚÑáéíóúñ%]+", titulo)
                if p.lower() not in conectores and not p.isdigit()]
    vistas, fuertes = set(), []
    for p in palabras:
        if p.lower() in vistas:
            continue
        vistas.add(p.lower())
        fuertes.append(p.upper())
    fuertes = [f for f in fuertes if f not in _PALABRAS_PORTADA_QUEMADAS][:4]
    lineas = _lineas_locales_mas_variadas(titulo, keyword)
    if not lineas:
        if fuertes:
            lineas = [fuertes[0], " ".join(fuertes[1:3]).strip()]
        else:
            lineas = ["ESTE TEMA"]
    lineas = _quitar_cifras_no_reales([l for l in lineas if l.strip()][:2], titulo)
    lineas = normalizar_lineas_portada(lineas[:2])
    if not lineas:
        lineas = ["ESTE TEMA"]
    m = re.search(r"\b(\d{1,3}%?)\b", titulo)
    prompt_fondo = _prompt_tematica_base(titulo, keyword)
    variantes = [
        {"estilo": "bloque_amarillo", "lineas": lineas,
         "linea_destacada": min(1, len(lineas) - 1), "cifra": "",
         "prompt_fondo": prompt_fondo},
        {"estilo": "cifra_gigante" if m else "alerta_roja", "lineas": lineas,
         "linea_destacada": 0, "cifra": _cifra_es_real(m.group(1), titulo) if m else "",
         "prompt_fondo": prompt_fondo},
    ]
    return {"variantes": variantes}


def disenar_conceptos(titulo: str, keyword: str) -> dict:
    """Agente 38: pide a la cascada LLM 2 conceptos de portada según los
    patrones validados. Si la cascada falla, concepto local por reglas."""
    try:
        from agents.llm_cascada import llamar_llm
        respuesta = llamar_llm(
            _PROMPT_DIRECTOR.format(titulo=titulo, keyword=keyword or titulo,
                                   bloque_variedad=_bloque_variedad_portadas()),
            temperatura=0.9,
        )
        data = _extraer_json(respuesta)
        variantes = data.get("variantes") or []
        limpias = []
        for v in variantes[:2]:
            lineas = [str(l).strip().upper() for l in (v.get("lineas") or []) if str(l).strip()]
            # regla dura reforzada (14-sep-2026): ideal 2 líneas, máx 2 palabras por línea,
            # máx 4 palabras totales para que la imagen siga siendo la protagonista.
            lineas = [" ".join(l.split()[:2]) for l in lineas][:2]
            total = 0
            recortadas = []
            for l in lineas:
                pal = l.split()
                pal = pal[:max(0, 4 - total)]
                total += len(pal)
                if pal:
                    recortadas.append(" ".join(pal))
            # AUDITORÍA 31-dic-2026: fuera cifras inventadas también dentro
            # de las líneas ("70% CALAMBRES") y en el campo cifra ("120").
            recortadas = _quitar_cifras_no_reales(recortadas, titulo)
            recortadas = normalizar_lineas_portada(recortadas)
            if not recortadas:
                continue
            cifra_ok = _cifra_es_real(str(v.get("cifra", "") or "")[:4], titulo)
            estilo_ok = v.get("estilo", "bloque_amarillo")
            if estilo_ok == "cifra_gigante" and not cifra_ok:
                estilo_ok = "bloque_amarillo"
            limpias.append({
                "estilo": estilo_ok,
                "lineas": recortadas,
                "linea_destacada": min(int(v.get("linea_destacada", 0) or 0), len(recortadas) - 1),
                "cifra": cifra_ok,
                "prompt_fondo": _fusionar_prompt_fondo(str(v.get("prompt_fondo", "") or "")[:600], titulo, keyword),
            })
        if limpias:
            log(AGENT_DIRECTOR, f"{len(limpias)} concepto(s) diseñados por la cascada LLM.")
            while len(limpias) < 2:
                limpias.append(dict(limpias[0], estilo="alerta_roja"))
            return {"variantes": limpias[:2]}
    except Exception as e:
        log(AGENT_DIRECTOR, f"Cascada LLM no disponible para el concepto ({type(e).__name__}); "
                            f"uso el diseñador local por reglas.")
    return _concepto_local(titulo, keyword)


# ---------------------------------------------------------------------------
# AGENTE 39: FÁBRICA DE PORTADA
# ---------------------------------------------------------------------------
AGENT_FABRICA = "FabricaPortada"


def _fondo_pollinations(prompt_fondo: str, destino: str, tamano=TAMANO) -> bool:
    seguro = (prompt_fondo + ", photorealistic, no text, no watermark, fully "
              "clothed if person, family friendly, safe for work")
    codificado = urllib.parse.quote(seguro)
    for _ in range(2):
        semilla = random.randint(1, 999999)
        url = (f"https://image.pollinations.ai/prompt/{codificado}"
               f"?width={tamano[0]}&height={tamano[1]}&nologo=true&seed={semilla}"
               f"&safe=true&model=flux")
        try:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
            if len(r.content) < 5000:
                continue
            with open(destino, "wb") as f:
                f.write(r.content)
            try:
                from agents.visuals import _imagen_es_segura_gemini
                if not _imagen_es_segura_gemini(destino):
                    os.remove(destino)
                    continue
            except Exception:
                pass  # sin verificador disponible: el prompt ya es estricto
            # AUDITORÍA 31-dic-2026: antes solo se miraba el tamaño en KB.
            # Un error disfrazado, una imagen plana o una tarjeta de texto
            # pasaban como "fondo bueno" y producían portadas verdes o con
            # letras cortadas. Ahora se abre, se normaliza al tamaño pedido
            # y se valida JUSTO ANTES de aceptarla.
            try:
                with Image.open(destino) as img:
                    img.convert("RGB").resize(tamano).save(destino, quality=92)
            except Exception:
                try:
                    os.remove(destino)
                except OSError:
                    pass
                continue
            if not _fondo_es_aceptable(destino):
                try:
                    os.remove(destino)
                except OSError:
                    pass
                continue
            return True
        except Exception:
            continue
    return False


def _fondo_cloudflare(prompt_fondo: str, destino: str, tamano=TAMANO) -> bool:
    """Respaldo: FLUX-1 schnell de Cloudflare Workers AI (gratis)."""
    try:
        cfg = load_config()["apis"]
        token = cfg.get("cloudflare_api_token", "")
        cuenta = cfg.get("cloudflare_account_id", "")
        if not token or not cuenta or "OBTENER" in token:
            return False
        url = (f"https://api.cloudflare.com/client/v4/accounts/{cuenta}"
               f"/ai/run/@cf/black-forest-labs/flux-1-schnell")
        r = requests.post(url, headers={"Authorization": f"Bearer {token}"},
                          json={"prompt": prompt_fondo + ", photorealistic, no text"},
                          timeout=60)
        r.raise_for_status()
        b64 = r.json()["result"]["image"]
        img = Image.open(__import__("io").BytesIO(base64.b64decode(b64))).convert("RGB")
        # FLUX de Cloudflare solo entrega 1024x1024: recortar a 16:9
        w, h = img.size
        if tamano[0] >= tamano[1]:  # horizontal: recortar franjas arriba/abajo
            alto = int(w * tamano[1] / tamano[0])
            arriba = max(0, (h - alto) // 2)
            img = img.crop((0, arriba, w, min(h, arriba + alto)))
        else:  # vertical: recortar los costados
            ancho = int(h * tamano[0] / tamano[1])
            izq = max(0, (w - ancho) // 2)
            img = img.crop((izq, 0, min(w, izq + ancho), h))
        img = img.resize(tamano)
        img.save(destino, quality=92)
        # Misma validación que en Pollinations (auditoría 31-dic-2026).
        if not _fondo_es_aceptable(destino):
            try:
                os.remove(destino)
            except OSError:
                pass
            return False
        return True
    except Exception:
        return False


def _fondo_desde_frame(imagen_base: str, destino: str, tamano=TAMANO) -> bool:
    try:
        if imagen_base and imagen_base.lower().endswith((".mp4", ".mov", ".webm", ".mkv")):
            from moviepy import VideoFileClip
            with VideoFileClip(imagen_base) as clip:
                frame = clip.get_frame(min(1.0, clip.duration / 2))
            Image.fromarray(frame).convert("RGB").resize(tamano).save(destino, quality=92)
            return _fondo_es_aceptable(destino)
        if imagen_base and os.path.exists(imagen_base):
            Image.open(imagen_base).convert("RGB").resize(tamano).save(destino, quality=92)
            return _fondo_es_aceptable(destino)
    except Exception:
        pass
    return False


def _fondo_es_aceptable(ruta: str) -> bool:
    """AUDITORÍA 31-dic-2026: rechaza fondos que arruinan la portada.

    1) Fondos planos (el verde sólido (18,40,34) cuando fallan todos los
       generadores de imagen) -> portada de solo texto, sin foto del tema.
    2) Fondos que YA contienen letras gigantes recortadas en los bordes
       (ocurre cuando el respaldo usa una tarjeta de texto del propio video
       como imagen base): se detecta amarillo dominante junto a los bordes.
    """
    try:
        with Image.open(ruta) as img:
            pequena = img.convert("RGB").resize((160, 90))
        pixeles = list(pequena.getdata())
        if not pixeles:
            return False
        # Variación de color sin depender de numpy: un fondo plano (verde
        # sólido de respaldo) tiene desviación mínima entre píxeles.
        n = len(pixeles)
        medias = [sum(p[c] for p in pixeles) / n for c in range(3)]
        varianza = sum(sum((p[c] - medias[c]) ** 2 for c in range(3)) for p in pixeles) / (3 * n)
        if varianza ** 0.5 < 18.0:
            return False
        # Letras amarillas gigantes tocando los bordes izquierdo/derecho
        # (tarjeta de texto del video usada como fondo: se ve "70%" o
        # "PIE" cortado en el borde). Se revisan las franjas extremas.
        ancho, alto = pequena.size
        borde_total = 0
        borde_amarillo = 0
        for y in range(alto):
            for x in list(range(0, 22)) + list(range(ancho - 22, ancho)):
                r, g, b = pequena.getpixel((x, y))
                borde_total += 1
                if r > 190 and g > 140 and b < 90:
                    borde_amarillo += 1
        if borde_total and (borde_amarillo / borde_total) > 0.015:
            return False
        return True
    except Exception:
        return False


def _fondo_stock_por_tema(prompt_fondo: str, destino: str, tamano=TAMANO) -> bool:
    """Respaldo fotográfico real (Pexels / Pixabay) cuando falla la IA."""
    try:
        from agents.visuals import _buscar_pexels_foto, _buscar_pixabay_foto, _descargar
        cfg = load_config()["apis"]
        palabras = re.sub(r"[^A-Za-z0-9 ,]", " ", (prompt_fondo or "").split(",")[0])
        query = " ".join(palabras.split()[:5]).strip() or "health"
        candidatos = []
        pexels = cfg.get("pexels_api_key", "")
        if pexels and "OBTENER" not in pexels:
            candidatos.extend(_buscar_pexels_foto(query, pexels, por_pagina=5))
        pixabay = cfg.get("pixabay_api_key", "")
        if pixabay and "OBTENER" not in pixabay:
            candidatos.extend(_buscar_pixabay_foto(query, pixabay))
        for url, _meta in candidatos[:5]:
            try:
                _descargar(url, destino)
                with Image.open(destino) as img:
                    img.convert("RGB").resize(tamano).save(destino, quality=92)
                if _fondo_es_aceptable(destino):
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def _cifra_es_real(cifra: str, titulo: str) -> str:
    """AUDITORÍA 31-dic-2026: prohibe cifras inventadas en la portada.

    Antes el director podía inventar '70%' o '120' aunque el título no los
    mencionara (se vio en 7 de las 9 últimas portadas: '70% CALAMBRES',
    '70% FATIGA MENOPAUSA', '120 TU PRESIÓN REAL'). Eso es dato falso y
    además se repetía de video en video. Solo se permite la cifra si el
    número aparece literalmente en el título del video.
    """
    cifra = (cifra or "").strip()
    if not cifra:
        return ""
    numero = re.sub(r"[^0-9]", "", cifra)
    if not numero or numero not in re.sub(r"[^0-9]", "", titulo or ""):
        return ""
    return cifra


def _quitar_cifras_no_reales(lineas: list[str], titulo: str) -> list[str]:
    """Quita de las líneas cualquier número/% que NO esté en el título.

    Complementa a _cifra_es_real: antes el número inventado también se
    colaba dentro del texto de la portada ("70% CALAMBRES"), no solo en
    el campo cifra. Si una línea queda vacía, se descarta.
    """
    numeros_titulo = set(re.findall(r"\d+", titulo or ""))
    limpias = []
    for linea in lineas or []:
        palabras = []
        for palabra in str(linea).split():
            numeros = re.findall(r"\d+", palabra)
            if numeros and any(n not in numeros_titulo for n in numeros):
                continue
            palabras.append(palabra)
        if palabras:
            limpias.append(" ".join(palabras))
    return limpias


def _preparar_lienzo(fondo_path: str, tamano=TAMANO) -> Image.Image:
    """Fondo + refuerzo de saturación (los mega-ganadores miden saturación
    116 vs 101: la viveza ES parte de la fórmula) + gradiente oscuro a la
    izquierda para que el texto explote."""
    if fondo_path and os.path.exists(fondo_path) and _fondo_es_aceptable(fondo_path):
        base = Image.open(fondo_path).convert("RGB").resize(tamano)
    else:
        # AUDITORÍA 31-dic-2026: NUNCA más el verde plano (18,40,34) que
        # llenó las últimas portadas. Último recurso = degradado de marca
        # del canal con halos suaves (mismo estilo que video_editor), para
        # que aun sin foto la portada se vea diseñada y no "en blanco".
        if fondo_path and os.path.exists(fondo_path):
            log(AGENT_FABRICA, "Fondo recibido rechazado por pasar la validación; "
                               "se usa el fondo de marca degradado.")
        try:
            from agents.video_editor import _fondo_respaldo_simple
            import tempfile
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                ruta_marca = tf.name
            _fondo_respaldo_simple(ruta_marca, tamano)
            base = Image.open(ruta_marca).convert("RGB").resize(tamano)
            try:
                os.remove(ruta_marca)
            except OSError:
                pass
        except Exception:
            base = Image.new("RGB", tamano, (16, 74, 52))
            dr = ImageDraw.Draw(base)
            w0, h0 = tamano
            dr.ellipse([w0 * 0.68, h0 * 0.08, w0 * 0.95, h0 * 0.55], fill=(28, 110, 78))
            dr.ellipse([w0 * 0.05, h0 * 0.55, w0 * 0.35, h0 * 1.05], fill=(22, 92, 64))
    base = ImageEnhance.Color(base).enhance(1.35)
    base = ImageEnhance.Contrast(base).enhance(1.15)
    base = ImageEnhance.Sharpness(base).enhance(1.3)
    if tamano[0] >= tamano[1]:
        # horizontal: gradiente izquierda oscura (zona de texto), derecha libre
        grad = Image.new("L", (tamano[0], 1), 0)
        for x in range(tamano[0]):
            t = max(0.0, 1.0 - x / (tamano[0] * 0.48))
            grad.putpixel((x, 0), int(190 * t))
    else:
        # vertical (Short): gradiente abajo oscuro (el texto va en el tercio
        # inferior, lejos de la interfaz de Shorts que tapa la parte baja
        # extrema y el costado derecho)
        grad = Image.new("L", (1, tamano[1]), 0)
        for y in range(tamano[1]):
            t = max(0.0, (y / tamano[1] - 0.45) / 0.55)
            grad.putpixel((0, y), int(190 * t))
    grad = grad.resize(tamano)
    negro = Image.new("RGB", tamano, (0, 0, 0))
    base = Image.composite(negro, base, grad)
    return base


def _ajustar_tamano_fuente(lineas, max_ancho, tam_inicial=190, tam_minimo=70):
    """Busca el tamaño de fuente más grande donde TODAS las líneas caben."""
    tam = tam_inicial
    dibujo = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    while tam > tam_minimo:
        f = _fuente(tam)
        if all(dibujo.textlength(l, font=f) <= max_ancho for l in lineas):
            return tam
        tam -= 8
    return tam_minimo


def _dibujar_bloques_texto(base, lineas, idx_destacada, color_bloque=AMARILLO,
                            color_texto_bloque=NEGRO, y_inicio=None, x=46,
                            max_ancho=None):
    """El corazón del estilo ganador: cada línea sobre su propio bloque de
    color (destacada: texto negro sobre amarillo, o blanco sobre rojo; resto:
    texto blanco sobre bloque negro). Texto gigante, legible a 168x94."""
    W, H = base.size
    if max_ancho is None:
        # AUDITORÍA 31-dic-2026: 0.28 dejaba el texto ilegible y cortaba
        # palabras ("PIE", "ALER", "DES"). Horizontal pasa a 0.48 del ancho
        # (sigue dejando la mitad derecha libre para la foto).
        max_ancho = int(W * 0.48) if W >= H else int(W * 0.72)
    tam = _ajustar_tamano_fuente(lineas, max_ancho, tam_inicial=150 if W >= H else 138)
    f = _fuente(tam)
    dr = ImageDraw.Draw(base)
    interlinea = int(tam * 1.22)
    pad = max(8, tam // 10)
    alto_total = (interlinea + pad) * len(lineas)
    if y_inicio is not None:
        y = y_inicio
    elif W >= H:
        y = max(20, (H - alto_total) // 2)
    else:
        # vertical: tercio inferior, sin tocar el 12% final (interfaz Shorts)
        y = max(20, int(H * 0.86) - alto_total)
    for i, linea in enumerate(lineas):
        # bbox REAL del texto (la fuente Anton dibuja por debajo de y+tam;
        # con el bbox el bloque de color siempre cubre el texto completo)
        bx0, by0, bx1, by1 = dr.textbbox((x, y), linea, font=f)
        rect = [bx0 - pad, by0 - pad // 2, bx1 + pad, by1 + pad // 2]
        if i == idx_destacada:
            dr.rectangle(rect, fill=color_bloque)
            dr.text((x, y), linea, font=f, fill=color_texto_bloque)
        else:
            dr.rectangle(rect, fill=(0, 0, 0))
            dr.text((x, y), linea, font=f, fill=BLANCO,
                    stroke_width=max(2, tam // 40), stroke_fill=(0, 0, 0))
        y += interlinea + pad
    return base, y


def _dibujar_marca(base):
    """Distintivo pequeño del canal (reconocimiento de marca, esquina
    superior izquierda, sin chocar con el texto principal)."""
    marca = "SALUD NATURAL DIARIA"
    try:
        marca = load_config()["canal"].get("nombre", marca).upper()
    except Exception:
        pass
    W, H = base.size
    tam_m = 26 if W >= H else 30
    f = _fuente(tam_m)
    dr = ImageDraw.Draw(base)
    tw = dr.textlength(marca, font=f)
    dr.rounded_rectangle([18, 16, 18 + tw + 22, 16 + tam_m + 16], radius=8,
                         fill=(0, 0, 0))
    dr.text((29, 24), marca, font=f, fill=(120, 230, 170))
    return base


def _componer(concepto: dict, fondo_path: str, salida: str, tamano=TAMANO) -> str:
    estilo = concepto.get("estilo", "bloque_amarillo")
    lineas = concepto.get("lineas") or ["SALUD"]
    idx = concepto.get("linea_destacada", 0)
    base = _preparar_lienzo(fondo_path, tamano)

    if estilo == "cifra_gigante" and concepto.get("cifra"):
        # Estilo "107 AÑOS" (152K vistas): número descomunal amarillo arriba
        cifra = concepto["cifra"]
        W, H = base.size
        tam_cifra = int(H * 0.42)
        f_cifra = _fuente(tam_cifra)
        dr = ImageDraw.Draw(base)
        # BUG corregido (29-ago-2026, detectado en la renovación masiva): la
        # cifra "75%" se salía del borde en vertical. Ahora se reduce el
        # tamaño hasta que quepa entera con margen.
        # AUDITORÍA 31-dic-2026: 0.85*W + x=46 + stroke dejaba la cifra
        # pegada al borde y se cortaba a la derecha ("70%" duplicado y
        # recortado). Ahora el ancho útil real es W menos márgenes laterales,
        # y se baja hasta 40px si hace falta para que SIEMPRE quepa entera.
        max_ancho_cifra = max(120, W - 92 - 24)
        while tam_cifra > 40 and dr.textlength(cifra, font=f_cifra) > max_ancho_cifra:
            tam_cifra -= 12
            f_cifra = _fuente(tam_cifra)
        if W >= H:
            dr.text((46, 8), cifra, font=f_cifra, fill=AMARILLO,
                    stroke_width=10, stroke_fill=(0, 0, 0))
            base, _ = _dibujar_bloques_texto(base, lineas, idx_destacada=-1,
                                             y_inicio=int(tam_cifra * 1.12))
        else:
            # vertical: cifra arriba centrada, texto en el tercio inferior
            tw_c = dr.textlength(cifra, font=f_cifra)
            dr.text(((W - tw_c) / 2, int(H * 0.10)), cifra, font=f_cifra,
                    fill=AMARILLO, stroke_width=10, stroke_fill=(0, 0, 0))
            base, _ = _dibujar_bloques_texto(base, lineas, idx_destacada=-1)
    elif estilo == "alerta_roja":
        # Estilo "STOP/NUNCA" (248K vistas): línea destacada en bloque ROJO
        # con texto blanco (misma combinación del mega-ganador del nicho)
        base, _ = _dibujar_bloques_texto(base, lineas, idx_destacada=idx,
                                         color_bloque=ROJO,
                                         color_texto_bloque=BLANCO)
    else:  # bloque_amarillo (estilo por defecto, el más repetido en ganadores)
        base, _ = _dibujar_bloques_texto(base, lineas, idx_destacada=idx)

    base = _dibujar_marca(base)
    os.makedirs(os.path.dirname(salida) or ".", exist_ok=True)
    base.save(salida, quality=95)
    return salida


def fabricar_variante(concepto: dict, imagen_base: str, salida: str, tamano=TAMANO) -> str:
    """Agente 39: genera el fondo (IA → respaldos) y compone la portada."""
    fondo_tmp = salida + "_fondo.jpg"
    ok = _fondo_pollinations(concepto.get("prompt_fondo", ""), fondo_tmp, tamano)
    if not ok:
        ok = _fondo_cloudflare(concepto.get("prompt_fondo", ""), fondo_tmp, tamano)
        if ok:
            log(AGENT_FABRICA, "Fondo generado con Cloudflare FLUX (respaldo).")
    else:
        log(AGENT_FABRICA, "Fondo generado con Pollinations flux.")
    if not ok:
        ok = _fondo_desde_frame(imagen_base, fondo_tmp, tamano)
        if ok:
            log(AGENT_FABRICA, "Fondo tomado de un fotograma real del video (respaldo).")
    if not ok:
        # AUDITORÍA 31-dic-2026: último respaldo con foto REAL del tema
        # (Pexels/Pixabay) antes de rendirse. Antes, si fallaba la IA, la
        # portada salía sobre verde plano sin ninguna foto del tema.
        ok = _fondo_stock_por_tema(concepto.get("prompt_fondo", ""), fondo_tmp, tamano)
        if ok:
            log(AGENT_FABRICA, "Fondo fotográfico real (stock) por tema (respaldo).")
    if not ok:
        # QA dura: mejor que falle esta variante (y el orquestador use la
        # miniatura clásica) a publicar una portada sobre fondo plano/roto.
        raise RuntimeError("sin fondo aceptable para la portada "
                           "(IA, fotograma y stock fallaron o fueron rechazados)")
    ruta = _componer(concepto, fondo_tmp, salida, tamano)
    try:
        if os.path.exists(fondo_tmp):
            os.remove(fondo_tmp)
    except OSError:
        pass
    return ruta


# ---------------------------------------------------------------------------
# AGENTE 40: AUDITOR DE PORTADA (elige la variante ganadora)
# ---------------------------------------------------------------------------
AGENT_AUDITOR = "AuditorPortada"


def _score_local(ruta: str) -> float:
    """Métrica local (misma técnica del estudio de miniaturas ganadoras):
    saturación media + % de píxeles vivos. Sirve de desempate sin visión."""
    try:
        import numpy as np
        img = Image.open(ruta).convert("HSV").resize((320, 180))
        a = np.asarray(img).astype("float32")
        sat = a[:, :, 1].mean()
        vivid = float(((a[:, :, 1] > 150) & (a[:, :, 2] > 150)).mean())
        return sat / 255.0 + vivid * 2.0
    except Exception:
        return 0.0


def _auditar_con_vision(rutas, titulo: str):
    """Una sola llamada a gemini-flash-lite (cuota separada verificada) con
    las 2 variantes: rúbrica de CTR según los criterios validados."""
    cfg = load_config()["apis"]
    key = cfg.get("gemini_api_key", "")
    if not key or "OBTENER" in key:
        return None
    partes = [{"text": (
        f"Eres auditor experto de miniaturas de YouTube para el nicho salud "
        f"50+. Video: \"{titulo}\". Te muestro 2 miniaturas (A y B). "
        f"Evalúa cada una de 0 a 10 según: (1) ¿el texto se leería en un "
        f"celular a tamaño pequeño?, (2) contraste y colores vivos, "
        f"(3) un solo protagonista claro y apetitoso/emotivo, (4) abre "
        f"curiosidad sin ser engañosa, (5) parece de canal grande y "
        f"profesional. Responde SOLO: GANADORA:<A o B>|CTR_A:<n>|CTR_B:<n>"
    )}]
    for ruta in rutas:
        with open(ruta, "rb") as f:
            partes.append({"inline_data": {"mime_type": "image/png",
                                           "data": base64.b64encode(f.read()).decode()}})
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           f"gemini-flash-lite-latest:generateContent?key={key}")
    for intento in range(3):
        try:
            r = requests.post(url, json={"contents": [{"parts": partes}]}, timeout=60)
            if r.status_code in (429, 500, 503) and intento < 2:
                time.sleep(10 * (intento + 1))
                continue
            r.raise_for_status()
            texto = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip().upper()
            m = re.search(r"GANADORA\s*:?\s*([AB])", texto)
            sa = re.search(r"CTR_A\s*:?\s*(\d{1,2})", texto)
            sb = re.search(r"CTR_B\s*:?\s*(\d{1,2})", texto)
            if m:
                return {"ganadora": 0 if m.group(1) == "A" else 1,
                        "score_a": int(sa.group(1)) if sa else -1,
                        "score_b": int(sb.group(1)) if sb else -1}
        except Exception:
            break
    return None


def elegir_ganadora(rutas, titulo: str) -> str:
    """Agente 40: decide qué variante se publica."""
    rutas = [r for r in rutas if r and os.path.exists(r)]
    if not rutas:
        raise RuntimeError("ninguna variante de portada existe")
    if len(rutas) == 1:
        return rutas[0]
    veredicto = _auditar_con_vision(rutas[:2], titulo)
    if veredicto:
        idx = veredicto["ganadora"]
        log(AGENT_AUDITOR, f"Visión IA eligió la variante {'A' if idx == 0 else 'B'} "
                           f"(CTR estimado A={veredicto['score_a']}, B={veredicto['score_b']}).")
        return rutas[idx]
    scores = [_score_local(r) for r in rutas]
    idx = scores.index(max(scores))
    log(AGENT_AUDITOR, f"Sin visión disponible: elegida variante {'A' if idx == 0 else 'B'} "
                       f"por métricas locales de viveza ({scores[0]:.2f} vs {scores[1]:.2f}).")
    return rutas[idx]


# ---------------------------------------------------------------------------
# ENTRADA PRINCIPAL DEL EQUIPO
# ---------------------------------------------------------------------------

def generar_portada_elite(guion, imagen_base: str, salida_png: str,
                          vertical: bool = False) -> str:
    """Pipeline completo del equipo: Director → Fábrica (x2) → Auditor.
    vertical=True produce 720x1280 para Shorts (texto en tercio inferior,
    fuera de la zona que tapa la interfaz de Shorts).
    Lanza excepción si nada funcionó (el llamador cae a la miniatura
    clásica, ver agents/thumbnail.py)."""
    tamano = (720, 1280) if vertical else TAMANO
    if isinstance(guion, dict):
        titulo = guion.get("titulo", "")
        keyword = guion.get("keyword_principal", "")
    else:
        titulo, keyword = (guion or ""), ""

    conceptos = disenar_conceptos(titulo, keyword)["variantes"]
    try:
        from agents.reloj import apurado
        if apurado():
            conceptos = conceptos[:1]  # modo apurado: 1 sola variante
    except Exception:
        pass
    rutas = []
    for i, concepto in enumerate(conceptos[:2]):
        destino = salida_png + f"_v{'AB'[i]}.png"
        try:
            rutas.append(fabricar_variante(concepto, imagen_base, destino, tamano))
            log(AGENT_FABRICA, f"Variante {'AB'[i]} lista: estilo {concepto.get('estilo')} "
                               f"| texto: {' / '.join(concepto.get('lineas', []))}")
        except Exception as e:
            log(AGENT_FABRICA, f"Variante {'AB'[i]} falló ({type(e).__name__}).")

    ganadora = elegir_ganadora(rutas, titulo)
    os.makedirs(os.path.dirname(salida_png) or ".", exist_ok=True)
    Image.open(ganadora).save(salida_png, quality=95)
    # limpiar variantes intermedias (la ganadora ya quedó copiada)
    for r in rutas:
        try:
            os.remove(r)
        except OSError:
            pass
    try:
        usadas = []
        if ganadora.endswith("_vB.png") and len(conceptos) > 1:
            usadas = conceptos[1].get("lineas", [])
        elif conceptos:
            usadas = conceptos[0].get("lineas", [])
        _recordar_gancho_portada(usadas)
    except Exception:
        pass
    log(AGENT_AUDITOR, f"Portada élite final -> {salida_png}")
    return salida_png


# ---------------------------------------------------------------------------
# INCRUSTAR PORTADA EN EL VIDEO (solución para la pestaña Shorts)
# ---------------------------------------------------------------------------
def incrustar_portada_como_primer_frame(ruta_video: str, ruta_portada: str,
                                         segundos: float = 2.2) -> bool:
    """Hallazgo verificado (29-ago-2026, con evidencia del CDN): la pestaña
    /shorts del canal y el feed de Shorts NO usan la miniatura personalizada
    (thumbnails.set): usan un FOTOGRAMA del propio video (frame0.jpg del
    CDN), y la API no permite elegirlo. Solución: superponer la portada
    élite sobre los primeros ~2s del video. Así frame0 y varios frames
    siguientes siguen siendo la MISMA portada, incluso si YouTube o el
    selector manual eligen un fotograma posterior. El audio no se toca
    (-c:a copy) y la duración no cambia (es un overlay, no una inserción)."""
    import subprocess
    if not (os.path.exists(ruta_video) and os.path.exists(ruta_portada)):
        return False
    tmp = ruta_video + "_conportada.mp4"
    try:
        # escalar la portada al tamaño exacto del video y superponerla
        # solo durante los primeros `segundos`
        cmd = [
            "ffmpeg", "-y", "-i", ruta_video, "-i", ruta_portada,
            "-filter_complex",
            (f"[1:v][0:v]scale2ref=w=iw:h=ih[ov][base];"
             f"[base][ov]overlay=0:0:enable='lte(t,{segundos})'"),
            "-c:a", "copy", "-preset", "superfast", "-crf", "21",
            tmp,
        ]
        r = subprocess.run(cmd, capture_output=True, timeout=600)
        if r.returncode != 0 or not os.path.exists(tmp) or os.path.getsize(tmp) < 10000:
            log(AGENT_FABRICA, f"No se pudo incrustar la portada en el video "
                               f"({r.stderr.decode()[-120:] if r.stderr else 'sin detalle'}).")
            try:
                os.remove(tmp)
            except OSError:
                pass
            return False
        os.replace(tmp, ruta_video)
        log(AGENT_FABRICA, f"Portada incrustada como primer frame del video "
                           f"({segundos}s) -> la pestaña Shorts mostrará la portada élite.")
        return True
    except Exception as e:
        log(AGENT_FABRICA, f"Incrustado de portada falló ({type(e).__name__}).")
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
