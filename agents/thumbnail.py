"""
AGENTE 6: EMPAQUETADOR DE MINIATURA ("Thumbnail Packager")
----------------------------------------------------
Genera la miniatura (thumbnail) 100% gratis, replicando el concepto de
"packaging" (fondo llamativo + texto corto y legible) que usan los canales
grandes:

  1) FONDO: en vez de usar un fotograma cualquiera del video (que muchas
     veces es aburrido o no representa el video), se genera una imagen IA
     A MEDIDA con Pollinations.ai (gratis, sin key) describiendo la keyword
     principal del video + una composición típica de miniatura viral
     (primer plano, expresión llamativa, colores saturados, alto contraste).
     Si por algún motivo la generación falla, se usa como respaldo un
     fotograma real del primer recurso visual del video (comportamiento
     anterior), y como último respaldo un fondo sólido.
  2) TEXTO: máximo 4-5 palabras (nunca el título completo, ilegible en
     miniatura), en mayúsculas, con contorno grueso para leerse incluso en
     pantallas pequeñas.
  3) ACENTOS VISUALES: si el título trae un número (ej. "7 Claves"), se
     dibuja una insignia circular con ese número (recurso clásico de
     miniaturas virales: los números concretos generan más clics), y una
     franja de color de acento para dar contraste.
"""
import os
import random
import re
import urllib.parse
import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

from agents.utils import log

AGENT = "Packaging"
TAMANO = (1280, 720)

_PALABRAS_PORTADA_QUEMADAS = {"ALTO", "ERROR", "NUNCA", "MITO", "SECRETO", "VERDAD", "CUIDADO", "STOP", "ALERTA", "RIESGO"}


def _fuente(tam, negrita=True):
    rutas = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for r in rutas:
        if os.path.exists(r):
            return ImageFont.truetype(r, tam)
    return ImageFont.load_default()


def _frase_corta_para_miniatura(titulo: str, keyword_principal: str = "") -> str:
    """Prioriza una frase MUY corta y menos invasiva.

    Refuerzo 14-sep-2026 tras auditoría visual real del canal:
    - no repetir muletillas quemadas como ERROR/STOP/NUNCA
    - máximo 2 líneas / 2 a 4 palabras en total
    - la imagen debe seguir siendo la protagonista
    """
    try:
        from agents.equipo_portadas import _lineas_locales_mas_variadas
        lineas = _lineas_locales_mas_variadas(titulo, keyword_principal)
        frase = " ".join(lineas[:2]).strip()
        if frase:
            return frase
    except Exception:
        pass

    conectores = {"de", "del", "la", "el", "los", "las", "para", "con", "en",
                  "y", "a", "un", "una", "que", "tu", "su", "al", "estos",
                  "estas", "este", "esta", "como", "cómo", "más", "sin",
                  "remedio", "natural", "solución", "solucion", "causa"}
    palabras = re.findall(r"[\wÁÉÍÓÚÑáéíóúñ]+", titulo)
    palabras = [p for p in palabras if not p.isdigit()]
    fuertes, vistas = [], set()
    for p in palabras:
        pl = p.lower()
        pu = p.upper()
        if pl in conectores or pl in vistas or pu in _PALABRAS_PORTADA_QUEMADAS:
            continue
        vistas.add(pl)
        fuertes.append(p)
    elegidas = fuertes[:3] if len(fuertes) >= 2 else [p for p in palabras[:3] if p.upper() not in _PALABRAS_PORTADA_QUEMADAS]
    frase = " ".join(elegidas[:4])
    return frase if frase else titulo[:30]


def _numero_en_titulo(titulo: str):
    m = re.search(r"\b(\d{1,2})\b", titulo)
    return m.group(1) if m else None


def _es_fondo_plano(img) -> bool:
    """AUDITORÍA 31-dic-2026 (miniatura clásica): True si la imagen es
    prácticamente un solo color (el fondo sólido de respaldo disfrazado
    de foto). Se mide la desviación en una copia pequeña."""
    try:
        from PIL import ImageStat
        pequena = img.convert("RGB").resize((160, 90))
        return (sum(ImageStat.Stat(pequena).stddev) / 3.0) < 14.0
    except Exception:
        return False


def _fondo_de_marca(tamano=TAMANO):
    """Último recurso con diseño: degradado verde de marca + halos.

    Reemplaza al fondo gris sólido (30,30,30) de antes, que producía
    portadas vacías cuando fallaban la IA y el fotograma de respaldo."""
    w, h = tamano
    img = Image.new("RGB", tamano)
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        color = (int(16 + 14 * t), int(74 + 46 * t), int(52 + 30 * t))
        for x in range(w):
            px[x, y] = color
    d = ImageDraw.Draw(img)
    d.ellipse([w * 0.68, h * 0.08, w * 0.95, h * 0.55], fill=(38, 128, 92))
    d.ellipse([w * 0.05, h * 0.55, w * 0.35, h * 1.05], fill=(26, 102, 72))
    return img


def _generar_fondo_ia_miniatura(keyword_principal: str, titulo: str, destino_jpg: str,
                                 tamano=TAMANO) -> bool:
    """Genera un fondo de miniatura llamativo con Pollinations.ai (100%
    gratis, sin key). Se pide explícitamente una composición típica de
    miniatura de YouTube (primer plano, expresión clara, colores
    saturados), nunca un dibujo/animación.

    Nota (auditoría agosto 2026): antes esto usaba SIEMPRE la misma persona
    fija (un "presentador" del canal) para dar reconocimiento de marca, pero
    se decidió quitarlo por el riesgo de la política de YouTube sobre
    "personas de IA" en temas sensibles como salud. Ahora cada miniatura
    genera una persona distinta relacionada con el tema del video (formato
    100% sin identidad fija, más seguro).

    Nota de seguridad (misma auditoría): se confirmó en vivo que el
    parámetro 'safe=true' de Pollinations NO bloquea de forma confiable
    contenido NSFW por sí solo. Por eso cada imagen generada aquí también
    se verifica con Gemini Vision antes de aceptarla (ver
    agents.visuals._imagen_es_segura_gemini), con reintentos si falla."""
    base = keyword_principal.strip() or titulo
    try:
        from agents.equipo_portadas import _prompt_tematica_base
        prompt = _prompt_tematica_base(titulo, keyword_principal)
    except Exception:
        prompt = (
            f"fotografía editorial realista claramente relacionada con {base}, mostrando el elemento principal del tema "
            f"en primer plano. Si aparece una persona, debe ser secundaria y apoyar el tema, nunca un retrato genérico. "
            f"Fotografía de revista de salud, colores vibrantes, alto contraste, fondo simple, composición tipo miniatura "
            f"de YouTube, alta resolución, sin texto, sin logotipos, sin marca de agua, contenido apto para todo público"
        )
    prompt_codificado = urllib.parse.quote(prompt)

    for intento in range(3):
        semilla = random.randint(1, 999999)
        # safe=true + model=flux: ver la nota completa en agents/visuals.py
        # (hallazgo real de la auditoría de agosto 2026 sobre contenido NSFW).
        url = (f"https://image.pollinations.ai/prompt/{prompt_codificado}"
               f"?width={tamano[0]}&height={tamano[1]}&nologo=true&seed={semilla}"
               f"&safe=true&model=flux")
        try:
            r = requests.get(url, timeout=45)
            r.raise_for_status()
            if len(r.content) < 5000:
                continue
            with open(destino_jpg, "wb") as f:
                f.write(r.content)
        except Exception as e:
            log(AGENT, f"No se pudo generar fondo IA para miniatura ({e}); se usará respaldo.")
            continue

        try:
            from agents.visuals import _imagen_es_segura_gemini
            if _imagen_es_segura_gemini(destino_jpg):
                # AUDITORÍA 31-dic-2026: segura no basta; también debe ser
                # una foto utilizable (no plana ni tarjeta de texto con
                # letras amarillas cortadas en los bordes).
                try:
                    from agents.equipo_portadas import _fondo_es_aceptable
                    if not _fondo_es_aceptable(destino_jpg):
                        log(AGENT, f"Fondo de miniatura descartado por plano/roto "
                                   f"(intento {intento+1}/3); probando con otra semilla...")
                        try:
                            os.remove(destino_jpg)
                        except OSError:
                            pass
                        continue
                except Exception:
                    pass
                return True
            log(AGENT, f"Fondo de miniatura descartado por seguridad (intento {intento+1}/3); "
                        f"probando con otra semilla...")
        except Exception as e:
            log(AGENT, f"Aviso: no se pudo verificar la seguridad del fondo de miniatura ({e}); "
                        f"se descarta por precaución.")
        try:
            os.remove(destino_jpg)
        except OSError:
            pass

    log(AGENT, "No se logró un fondo de miniatura seguro tras 3 intentos; se usará un respaldo.")
    return False


def _fondo_desde_frame(imagen_base: str):
    if imagen_base.lower().endswith((".mp4", ".mov", ".webm", ".mkv")):
        from moviepy import VideoFileClip
        with VideoFileClip(imagen_base) as clip:
            t = min(1.0, clip.duration / 2)
            frame = clip.get_frame(t)
        return Image.fromarray(frame).convert("RGB")
    return Image.open(imagen_base).convert("RGB")


def generar_miniatura(guion, imagen_base: str, salida_png: str) -> str:
    """
    guion: puede ser el dict completo del guion (recomendado, permite usar
    keyword_principal para generar un fondo IA a medida) o directamente un
    string con el título (compatibilidad con versiones anteriores).
    imagen_base: ruta a un frame/imagen del video, usado SOLO como respaldo
    si la generación IA del fondo falla.
    """
    if isinstance(guion, dict):
        titulo = guion.get("titulo", "")
        keyword_principal = guion.get("keyword_principal", "")
    else:
        titulo = guion or ""
        keyword_principal = ""

    os.makedirs(os.path.dirname(salida_png) or ".", exist_ok=True)
    destino_ia = salida_png + "_fondo_ia.jpg"

    base = None
    if _generar_fondo_ia_miniatura(keyword_principal, titulo, destino_ia):
        try:
            base = Image.open(destino_ia).convert("RGB")
            log(AGENT, "Fondo de miniatura generado con IA (Pollinations), a medida del tema del video.")
        except Exception:
            base = None

    if base is None:
        try:
            base = _fondo_desde_frame(imagen_base)
            if _es_fondo_plano(base):
                raise ValueError("el fotograma de respaldo es prácticamente un fondo plano")
            log(AGENT, "No se pudo generar fondo IA; se usó un fotograma real del video como respaldo.")
        except Exception as e:
            log(AGENT, f"No se pudo usar imagen base ({e}); se usa el fondo de marca del canal.")
            base = _fondo_de_marca(TAMANO)

    base = base.resize(TAMANO)
    base = ImageEnhance.Contrast(base).enhance(1.2)
    base = ImageEnhance.Color(base).enhance(1.3)
    base = ImageEnhance.Sharpness(base).enhance(1.4)

    # Viñeta oscura inferior para que el texto resalte (técnica estándar de thumbnails)
    overlay = Image.new("RGBA", TAMANO, (0, 0, 0, 0))
    draw_overlay = ImageDraw.Draw(overlay)
    for y in range(TAMANO[1] // 2, TAMANO[1]):
        alpha = int(190 * (y - TAMANO[1] // 2) / (TAMANO[1] / 2))
        draw_overlay.line([(0, y), (TAMANO[0], y)], fill=(0, 0, 0, alpha))
    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")

    draw = ImageDraw.Draw(base)
    color_acento = random.choice([(255, 210, 0), (255, 255, 255), (0, 230, 160), (255, 80, 60)])

    # --- Texto corto y llamativo, pero menos invasivo (el usuario pidió que no tape demasiada imagen) ---
    texto_miniatura = _frase_corta_para_miniatura(titulo, keyword_principal).upper()
    font = _fuente(68)
    palabras = texto_miniatura.split()
    linea, lineas = "", []
    for palabra in palabras:
        prueba = (linea + " " + palabra).strip()
        if draw.textlength(prueba, font=font) > TAMANO[0] * 0.46:
            lineas.append(linea)
            linea = palabra
        else:
            linea = prueba
    if linea:
        lineas.append(linea)
    lineas = lineas[:2]

    y = TAMANO[1] - 50 - len(lineas) * 88
    for ln in lineas:
        tw = draw.textlength(ln, font=font)
        x = 48
        # Franja semitransparente detrás del texto para que resalte en
        # cualquier fondo (recurso clásico de miniaturas virales).
        pad = 14
        franja = Image.new("RGBA", TAMANO, (0, 0, 0, 0))
        draw_franja = ImageDraw.Draw(franja)
        draw_franja.rectangle([x - pad, y - pad, min(TAMANO[0] * 0.52, x + tw + pad), y + font.size + pad], fill=(0, 0, 0, 110))
        base = Image.alpha_composite(base.convert("RGBA"), franja).convert("RGB")
        draw = ImageDraw.Draw(base)
        for dx in (-3, 3):
            for dy in (-3, 3):
                draw.text((x + dx, y + dy), ln, font=font, fill=(0, 0, 0))
        draw.text((x, y), ln, font=font, fill=color_acento)
        y += 88

    # --- Insignia circular con número (si el título trae uno, ej. "7 Claves") ---
    numero = _numero_en_titulo(titulo)
    if numero:
        cx, cy, radio = TAMANO[0] - 110, 110, 85
        draw.ellipse([cx - radio, cy - radio, cx + radio, cy + radio], fill=(230, 30, 40), outline=(255, 255, 255), width=6)
        font_num = _fuente(80)
        tw = draw.textlength(numero, font=font_num)
        draw.text((cx - tw / 2, cy - font_num.size / 1.7), numero, font=font_num, fill=(255, 255, 255))

    # --- Marca de agua/logo pequeño y consistente (auditoría SEO élite,
    # agosto 2026): varios de los canales que mejor posicionan en el nicho
    # (ej. FisioOnline) llevan un distintivo de marca pequeño y fijo en una
    # esquina en TODAS sus miniaturas -> ayuda al reconocimiento de marca
    # cuando el espectador ve varios videos tuyos en la misma pantalla de
    # resultados/sugeridos. Esquina superior izquierda, para no chocar con
    # el texto principal (abajo) ni la insignia de número (arriba derecha).
    marca_texto = "SALUD NATURAL DIARIA"
    try:
        from agents.utils import load_config
        marca_texto = load_config()["canal"].get("nombre", marca_texto).upper()
    except Exception:
        pass
    font_marca = _fuente(26)
    tw_marca = draw.textlength(marca_texto, font=font_marca)
    pad_marca = 12
    overlay_marca = Image.new("RGBA", TAMANO, (0, 0, 0, 0))
    draw_marca = ImageDraw.Draw(overlay_marca)
    draw_marca.rounded_rectangle(
        [20, 20, 20 + tw_marca + pad_marca * 2, 20 + font_marca.size + pad_marca * 2],
        radius=8, fill=(0, 0, 0, 150),
    )
    base = Image.alpha_composite(base.convert("RGBA"), overlay_marca).convert("RGB")
    draw = ImageDraw.Draw(base)
    draw.text((20 + pad_marca, 20 + pad_marca), marca_texto, font=font_marca, fill=(255, 255, 255))

    os.makedirs(os.path.dirname(salida_png) or ".", exist_ok=True)
    base.save(salida_png, quality=95)
    try:
        if os.path.exists(destino_ia):
            os.remove(destino_ia)
    except OSError:
        pass
    log(AGENT, f"Miniatura generada -> {salida_png}")
    return salida_png


if __name__ == "__main__":
    from agents.trend_scout import buscar_ideas_potenciales
    from agents.scriptwriter import generar_guion
    from agents.visuals import obtener_visuales_para_guion

    idea = buscar_ideas_potenciales()[0]
    guion = generar_guion(idea)
    visuales = obtener_visuales_para_guion(guion, "output/video/assets_thumb_demo")
    primera_imagen = visuales["visuales_por_capitulo"][0][0]["ruta"]
    generar_miniatura(guion, primera_imagen, "output/thumbnails/demo.png")
