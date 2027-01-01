"""
AGENTE 31: SHORT INDEPENDIENTE ("ShortIndependiente")
------------------------------------------------------
Añadido el 16-ago-2026 (estrategia de crecimiento acordada con el usuario):
los días en que NO toca video largo (frecuencia: largo cada 2 días), el
robot publica UN Short con CONTENIDO COMPLETO Y PROPIO, alineado con un
video largo YA EXISTENTE del canal, para mantener presencia diaria en el
feed de Shorts (el único canal de descubrimiento real de un canal nuevo)
sin aumentar la frecuencia de videos largos.

Decisiones de diseño pedidas por el usuario:
  1) CONTENIDO COMPLETO: el Short se entiende solo, de principio a fin
     (dato/consejo con valor real, no un teaser cortado).
  2) ALINEADO A UN LARGO EXISTENTE: el tema sale de un video largo ya
     publicado (rotando entre ellos), pero el CONTENIDO es nuevo: otro
     ángulo, otro dato, otro guion. Así el comentario con el link al
     video largo es coherente y el tráfico fluye hacia contenido real.
  3) HUMANIZADO: guion generado por LLM con instrucciones de oralidad
     (muletillas naturales controladas, preguntas retóricas, ritmo
     conversacional), voz rotativa, velocidad de narración levemente
     variable por video, y formatos rotativos para que ningún par de
     Shorts se sienta "de plantilla".

Defensas anti-"contenido inauténtico" (investigación 16-ago-2026):
  - 4 formatos que rotan (dato sorprendente / mito vs verdad / top 3 /
    mini consejo práctico).
  - Duración objetivo variable (32-44s): suficiente para dejar un dato útil
    de verdad, sin quedarse tan corto que parezca un simple teaser vacío.
  - Cierres variados (unos llaman al largo, otros a suscribirse, otros
    solo dejan curiosidad).
  - Tema único por Short, con verificación científica cuando hay estudios.
  - Pasa por el filtro de seguridad médica (agents/seguridad_medica.py).
"""
import datetime as dt
import json
import random
import re

import requests

from agents.utils import load_config, load_state, save_state, log, limpiar_texto_para_voz, modelo_groq
from agents.control_calidad_idioma import tiene_ingles_visible
from agents.estrategia_audiencia import bloque_prompt_audiencia, puntaje_tema_para_audiencia

AGENT = "ShortIndependiente"

# Formatos rotativos: cada uno produce una estructura de guion DISTINTA.
# PONDERADO POR DATOS REALES (auditoría 28-ago-2026): con 12 shorts
# publicados, los formatos MITO (674 vistas prom.; el ganador de 1.334 es
# de este formato) y CURIOSIDAD/dato ("Lo Que Nadie Te Dijo", 727) superan
# 6-13x a top_3 (100) y consejo_practico. Se les da doble peso en la
# rotación; los débiles se mantienen (1 de cada 6) para seguir midiendo.
FORMATOS = ["mito_vs_verdad", "dato_sorprendente", "mito_vs_verdad",
            "dato_sorprendente", "top_3", "mito_vs_verdad"]

# Cierres variados: NO todos llaman a lo mismo (anti-plantilla).
# CIERRES v2 (21-ago-2026): los espectadores de Shorts NO leen
# descripciones; hay que decirles con la VOZ cómo llegar al video largo
# ("toca mi perfil"). Se mantienen cierres variados (anti-plantilla) pero
# los que apuntan al largo ahora dan la instrucción concreta.
# CIERRES-LOOP v3 (investigación élite 28-ago-2026): cortos, re-abren la
# curiosidad del gancho (loop narrativo => replay => señal #1 del feed).
# CTA largo/perfil vive en comentario fijado, no gasta segundos de video.
CIERRES = [
    ("loop_largo", "Y eso es solo una parte. Si quieres la explicación completa, entra a mi perfil y abre el video de este tema."),
    ("loop_pregunta", "Ahora vuelve a escuchar el inicio. Y si quieres el paso completo, entra a mi perfil y mira el video largo."),
    ("interaccion", "Si esto te sirve, deja tu me gusta y cuéntame en los comentarios si te pasa a ti."),
    ("compartir", "Deja tu me gusta y comparte esto con alguien que necesite información real, clara y útil."),
    ("suscribir", "Sígueme y deja tu me gusta para que sigamos publicando información con respaldo científico real."),
]

PROMPT_SHORT = """Eres guionista de YouTube Shorts en español para un canal de salud natural \
llamado Salud Natural Diaria. Escribe un guion COMPLETO y AUTOCONTENIDO (se entiende sin ver \
ningún otro video) de {duracion} segundos aproximadamente ({palabras} palabras habladas).
Debe dejar información útil de verdad, no sonar como teaser vacío.

TEMA BASE (viene de un video largo ya publicado del canal): {tema}
FORMATO OBLIGATORIO de este Short: {formato_instruccion}

{bloque_audiencia}

{fuentes}

REGLAS DE HUMANIZACIÓN (muy importantes, esto debe sonar a persona real, no a robot):
- Escribe como se HABLA, no como se escribe: frases cortas, contracciones naturales del español.
- Incluye UNA pregunta retórica dirigida al espectador (ej: "¿te ha pasado?").
- Usa máximo UNA expresión coloquial natural (ej: "ojo con esto", "aquí viene lo bueno", "esto te va a sorprender").
- Nada de lenguaje de folleto ("descubre los increíbles beneficios") ni de jerga técnica sin explicar.
- PROHIBIDO: saludos genéricos ("hola amigos"), presentar el canal, pedir suscripción (el cierre lo pongo yo).
- El primer segundo es TODO: arranca directo con el dato/pregunta más fuerte.
- TODO el texto visible o narrado debe quedar 100% en español. La única excepción permitida en inglés es el campo interno "visual".
- Debe incluir al menos UNA solución práctica o acción concreta que la persona pueda entender y empezar hoy.
- Debe dejar abierta UNA razón clara para ver el video largo completo: un paso más profundo, un error clave o una explicación que no cabe completa en el Short.

REGLA DE LOS PRIMEROS 3 SEGUNDOS (añadida 19-ago-2026 con datos REALES del canal:
un Short llegó a 710 personas pero el 66% deslizó en los primeros ~9 segundos;
otro Short con mejor arranque retuvo el 63%):
- El PRIMER beat debe ser IMPOSIBLE de ignorar: una afirmación que rompa una
  creencia común, una cifra concreta, o una pregunta que duela ("¿por qué sigues
  cansado si duermes 8 horas?").
- El primer beat NUNCA empieza con contexto ("la salud de nuestros ojos es
  importante...") ni con el nombre del tema. Empieza con el CHOQUE.
- Piensa así: la persona está deslizando Shorts a toda velocidad; tienes UNA
  frase para que el dedo se detenga.

REGLAS DE SEGURIDAD MÉDICA (obligatorias):
- NUNCA digas que algo cura, elimina o revierte una enfermedad.
- NUNCA sugieras reemplazar medicamentos o tratamientos.
- Usa "puede apoyar", "se ha asociado con", "la evidencia sugiere".
- Si mencionas una frecuencia, número, porcentaje, duración o fase del sueño,
  ese dato debe aparecer de forma EXPLÍCITA en las fuentes dadas arriba. Si
  no aparece ahí, NO lo digas.

REGLAS VISUALES DEL SHORT (obligatorias):
- PROHIBIDO pedir visuales abstractos o pobres: ondas, waveforms, líneas,
  pantallas con texto, gráficos, documentos vacíos, fondos lisos o dibujos.
- Cada visual debe ser una escena REAL, filmable y preferiblemente con una
  persona, un objeto claro o una acción concreta.
- Si el tema menciona un alimento, bebida, suplemento, parte del cuerpo u
  objeto concreto, ese elemento debe ser el protagonista del visual; evita
  pedir solo un rostro genérico cuando el tema permite mostrar algo más claro.

FORMATO DE RESPUESTA (JSON estricto, sin nada más):
{{"beats": [{{"texto": "...", "visual": "english visual keyword here"}}, ...]}}

Entre 4 y 6 beats. Cada "texto" de 1-2 frases narrables. Cada "visual" en INGLÉS, escena real \
filmable relacionada con el texto (nunca 'body figure' ni personas descritas solo por su cuerpo)."""

FORMATO_INSTRUCCIONES = {
    "dato_sorprendente": "UN dato sorprendente y verificable sobre el tema, explicado con claridad: por qué sorprende, qué significa en la práctica.",
    "mito_vs_verdad": "Toma UN mito común sobre el tema y contrástalo con lo que dice la evidencia real. Estructura: 'Se dice que X... pero la realidad es Y'.",
    "top_3": "Los 3 puntos más útiles del tema, contados con ritmo (el mejor al final, para que vean hasta el final).",
    "consejo_practico": "UN consejo práctico y accionable del tema que la persona pueda aplicar HOY, con el paso a paso mínimo.",
}


def _tema_vetado_para_short(titulo: str) -> bool:
    """Evita exprimir el clúster que el usuario decidió enfriar.

    01-sep-2026: si el largo base trata de música/sonidos/frecuencias/ASMR,
    no debe seguir generando Shorts independientes a menos que no exista
    ninguna otra opción. Es mejor rotar de tema que sonar repetitivos."""
    txt = (titulo or "").lower()
    return bool(re.search(
        r"\b(?:\d{2,4}\s*hz|asmr|binaural(?:es)?|white noise|ruido blanco|"
        r"lluvia|rain|sound(?:s)?|music|m[úu]sica|frequency|frequencies|"
        r"frecuencia(?:s)?)\b",
        txt, re.IGNORECASE,
    ))


def _videos_largos_existentes(estado: dict, cfg: dict) -> list:
    """Videos largos reales del canal (del canal real vía API si se puede,
    con respaldo en la memoria local)."""
    videos = []
    try:
        import pickle
        import googleapiclient.discovery
        from google.auth.transport.requests import Request
        with open(cfg["apis"]["oauth_token_path"], "rb") as f:
            creds = pickle.load(f)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        yt = googleapiclient.discovery.build("youtube", "v3", credentials=creds)
        canal_id = cfg.get("canal", {}).get("channel_id", "")
        playlist = "UU" + canal_id[2:] if canal_id.startswith("UC") else ""
        if playlist:
            r = yt.playlistItems().list(part="snippet,contentDetails",
                                         playlistId=playlist, maxResults=20).execute()
            import isodate
            ids = [it["contentDetails"]["videoId"] for it in r.get("items", [])]
            if ids:
                r2 = yt.videos().list(part="snippet,contentDetails", id=",".join(ids)).execute()
                for it in r2.get("items", []):
                    dur = isodate.parse_duration(it["contentDetails"]["duration"]).total_seconds()
                    if dur >= 120:  # solo videos largos (>2 min), no Shorts
                        videos.append({"video_id": it["id"],
                                        "titulo": it["snippet"]["title"]})
    except Exception as e:
        log(AGENT, f"Aviso listando videos del canal ({e}); se usa la memoria local.")
    if not videos:
        for v in estado.get("videos_publicados", []):
            if v.get("video_id") and v.get("titulo"):
                videos.append({"video_id": v["video_id"], "titulo": v["titulo"]})
    return videos


def _suavizar_afirmaciones_no_verificadas(beats: list, estudios: list) -> list:
    """Rebaja afirmaciones que el LLM inventó por fuera de las fuentes.

    Caso real corregido 01-sep-2026: apareció un Short diciendo que "solo
    los tonos de 0.5 a 4 Hz" ayudan a entrar en fase delta, dato que NO
    estaba en las fuentes del tema. Aquí se limpian ese tipo de excesos de
    forma determinista antes de narrar/publicar."""
    fuente = " ".join(f"{e.get('titulo','')} {e.get('resumen','')}" for e in (estudios or [])).lower()
    frecuencias_validas = {
        re.sub(r"\s+", "", m.lower())
        for m in re.findall(r"\b\d+(?:[\.,]\d+)?\s*hz\b", fuente, re.IGNORECASE)
    }
    beats_limpios = []
    for b in beats:
        txt = (b.get("texto") or "").strip()
        txt_l = txt.lower()
        necesita_suavizar = False
        for m in re.findall(r"\b\d+(?:[\.,]\d+)?\s*hz\b", txt, re.IGNORECASE):
            if re.sub(r"\s+", "", m.lower()) not in frecuencias_validas:
                necesita_suavizar = True
                break
        if "delta" in txt_l and "delta" not in fuente:
            necesita_suavizar = True
        if necesita_suavizar:
            if any(p in txt_l for p in ["hz", "frecuencia", "frecuencias", "tono", "tonos"]):
                txt = "La evidencia sobre estas frecuencias es limitada y se interpreta mejor como un posible apoyo a la relajación, no como una garantía."
            else:
                txt = "La evidencia disponible sugiere un posible apoyo, pero no permite hacer promesas tajantes."
            b["texto"] = txt
        beats_limpios.append(b)
    return beats_limpios


def _generar_guion_short(tema: str, formato: str, cfg: dict) -> dict:
    """Genera el mini-guion con Groq/Gemini. Si no hay LLM, usa una
    estructura simple basada en los estudios encontrados."""
    duracion = random.randint(32, 44)  # más sustancia útil sin pasarnos del formato
    palabras = int(duracion * 2.45)    # ~147 palabras/min hablado

    # Estudios reales para el dato (si el tema los tiene disponibles)
    fuentes = ""
    estudios = []
    try:
        from agents.investigacion_cientifica import buscar_estudios, construir_bloque_fuentes_para_prompt
        estudios = buscar_estudios(tema, max_resultados=3)
        if estudios:
            fuentes = construir_bloque_fuentes_para_prompt(estudios)
    except Exception:
        pass

    prompt = PROMPT_SHORT.format(
        duracion=duracion, palabras=palabras, tema=tema,
        formato_instruccion=FORMATO_INSTRUCCIONES[formato],
        bloque_audiencia=bloque_prompt_audiencia(),
        fuentes=fuentes or "No hay fuentes disponibles: habla en términos generales, sin cifras ni estudios inventados.",
    )

    # CASCADA UNIVERSAL de 5 proveedores (19-ago-2026): reemplaza los
    # llamados directos a Groq/Gemini que se quedaron sin opciones el
    # 19-ago. Temperatura alta = más variación entre Shorts.
    texto_respuesta = None
    try:
        from agents.llm_cascada import llamar_llm
        texto_respuesta = llamar_llm(prompt, temperatura=0.9)
    except Exception as e:
        log(AGENT, f"Aviso: ningún proveedor de IA disponible para el Short ({e}).")

    beats = []
    if texto_respuesta:
        try:
            inicio, fin = texto_respuesta.find("{"), texto_respuesta.rfind("}")
            data = json.loads(texto_respuesta[inicio:fin + 1])
            beats = [b for b in data.get("beats", []) if b.get("texto")]
        except Exception as e:
            log(AGENT, f"Aviso: la respuesta del LLM no era JSON válido ({e}).")

    if not beats:
        # Respaldo sin LLM: no publicar un Short genérico de plantilla.
        # Mejor avisar y no publicar (el usuario pidió contenido completo
        # de calidad, no relleno).
        return None

    # Limpieza + seguridad médica sobre cada beat
    beats = _suavizar_afirmaciones_no_verificadas(beats, estudios)
    for b in beats:
        b["texto"] = limpiar_texto_para_voz(b.get("texto", ""))
    guion = {"titulo": tema, "capitulos": [{"nombre": "short", "beats": beats}],
             "referencias": [], "_estudios": estudios, "modo_narracion": "short"}
    try:
        from agents.seguridad_medica import verificar_guion_seguro
        guion = verificar_guion_seguro(guion)
    except Exception:
        pass
    return guion


def _titulo_short(tema: str, formato: str) -> str:
    # CORRECCIÓN (auditoría 28-ago-2026): el ganador de 1.334 vistas salió
    # con título cortado y raro ("...Antes de Tomar Magnesio (Y 5 Q #Shorts")
    # porque se concatenaba el título COMPLETO del largo. Ahora se extrae el
    # tema corto (sin paréntesis, máx 6 palabras) para títulos limpios tipo
    # "El Mito Más Común Del Magnesio #Shorts".
    try:
        from agents.promocion_cruzada import _tema_corto_de
        base = _tema_corto_de(tema).title()
    except Exception:
        base = tema.split(":")[0].split("(")[0].strip()
    cierres = {
        # AUDITORÍA 31-dic-2026: solo 2 cierres por formato = títulos de
        # Short repetidos en plantilla. Se amplía a 4 por formato.
        "dato_sorprendente": ["Lo Que Casi Nadie Mira", "Lo Que Puede Cambiar Hoy",
                              "El Dato Que Sorprende", "Esto Sí Cambia Todo"],
        "mito_vs_verdad": ["Lo Que Sí Importa", "Cuándo Sí Y Cuándo No",
                           "Mito O Realidad", "Lo Que Nadie Te Dice"],
        "top_3": ["3 Claves Que Ayudan", "3 Señales Que Importan",
                  "Tres Cosas Que Debes Mirar", "Tres Errores Que Pasan"],
        "consejo_practico": ["Lo Primero Que Debes Probar", "Cómo Empezar Sin Complicarte",
                             "Haz Esto Desde Hoy", "Un Paso Simple Cada Día"],
    }
    cierre = random.choice(cierres[formato])
    titulo = f"{base}: {cierre}"
    if len(titulo) > 85:
        # Corte por palabra completa (auditoría 31-dic-2026): nada de
        # títulos partidos a mitad de palabra antes de los hashtags.
        titulo = titulo[:85].rsplit(" ", 1)[0].rstrip(" ,:;")
    # Hashtags en el título: mantenemos el patrón corto de nicho, pero el
    # texto visible queda 100% en español.
    return titulo + " #salud #VideoCorto"


def crear_short_independiente() -> dict:
    """Punto de entrada del orquestador en días sin video largo.
    Devuelve {'ruta': ..., 'titulo': ..., 'descripcion': ..., 'video_largo_id': ...}
    o None si no fue posible (sin videos largos aún, sin LLM, etc.)."""
    cfg = load_config()
    estado = load_state()

    # Candado anti-duplicado del día: el cron de respaldo (21:45 UTC)
    # ejecuta este mismo paso; si el horario principal ya publicó el Short
    # independiente de hoy, no se publica otro.
    hoy = dt.datetime.now(dt.timezone.utc).date().isoformat()
    if estado.get("ultimo_short_independiente") == hoy:
        log(AGENT, "Hoy ya se publicó el Short independiente (corrida de respaldo); no se duplica.")
        return None

    largos = _videos_largos_existentes(estado, cfg)
    if not largos:
        log(AGENT, "No hay videos largos publicados aún; no se genera Short independiente.")
        return None

    # NUEVA PRIORIDAD DE CALENDARIO (14-sep-2026, pedido del usuario): en el
    # día sin largo, el Short debe intentar empujar ANTE TODO el largo más
    # reciente, para crear la secuencia "día con largo + Short" y al día
    # siguiente "otro Short del largo anterior". Si ese largo ya recibió su
    # Short de seguimiento, se vuelve al sistema inteligente normal.
    usados = estado.get("shorts_independientes_por_video", {})
    ultimo_largo = (estado.get("ultimo_largo_confirmado") or {}).get("video_id", "")
    elegido = None
    if ultimo_largo and ultimo_largo not in usados:
        for v in largos:
            if v.get("video_id") == ultimo_largo and not _tema_vetado_para_short(v.get("titulo", "")):
                elegido = v
                log(AGENT, "Se prioriza el largo más reciente para el Short de seguimiento del día siguiente.")
                break

    if elegido is None:
        # Rotación con sesgo INTELIGENTE: no solo el menos usado, sino el más
        # alineado con la audiencia real del canal. Según las estadísticas de
        # 14-sep-2026, el motor actual es mujer 55+/65+ y los clusters más
        # fuertes son sueño/cortisol, piernas/circulación e inflamación.
        largos_ordenados = sorted(
            largos,
            key=lambda v: (
                _tema_vetado_para_short(v.get("titulo", "")),
                -puntaje_tema_para_audiencia(v.get("titulo", "")),
                usados.get(v["video_id"], ""),
            ),
        )
        candidatos = [v for v in largos_ordenados if not _tema_vetado_para_short(v.get("titulo", ""))]
        if not candidatos:
            candidatos = largos_ordenados
        elegido = candidatos[0]

    # Rotación de formatos: nunca repetir el del día anterior
    ultimo_formato = estado.get("ultimo_formato_short", "")
    formatos_posibles = [f for f in FORMATOS if f != ultimo_formato] or FORMATOS
    formato = random.choice(formatos_posibles)

    log(AGENT, f"Short independiente: tema del video largo '{elegido['titulo'][:50]}' "
                f"con formato '{formato}'.")

    guion = _generar_guion_short(elegido["titulo"], formato, cfg)
    if not guion:
        log(AGENT, "No se pudo generar un guion de calidad (sin LLM disponible); "
                    "mejor no publicar relleno hoy.")
        return None

    # Cierre variado (anti-plantilla)
    tipo_cierre, texto_cierre = random.choice(CIERRES)
    guion["capitulos"][0]["beats"].append({
        "texto": texto_cierre,
        "visual": "smiling person in bright natural setting",
    })

    # Gancho = primer beat (el Short arranca directo, sin gancho aparte)
    guion["gancho"] = ""

    from agents.shorts_creator import crear_short
    nombre_base = "short_indep_" + dt.datetime.now().strftime("%Y%m%d_%H%M")
    try:
        from agents.promocion_cruzada import url_con_playlist
        url_largo = url_con_playlist(elegido["video_id"])
    except Exception:
        url_largo = f"https://youtube.com/watch?v={elegido['video_id']}"
    titulo = _titulo_short(elegido["titulo"], formato)
    ruta, titulo_auto, _desc, miniatura = crear_short(
        guion, "output/video", nombre_base,
        url_video_largo=url_largo,
        titulo_short_override=titulo,
    )

    primer_texto = (guion['capitulos'][0]['beats'][0].get('texto', '') or '').strip()
    if not primer_texto or tiene_ingles_visible(primer_texto):
        base_desc = (guion.get("titulo") or elegido["titulo"] or "este tema").strip(" .")
        primer_texto = f"Resumen rápido en español sobre {base_desc}."
    descripcion = (
        f"{primer_texto}\n\n"
        f"👉 Si quieres la explicación completa, entra a mi perfil y abre el video largo de este tema.\n"
        f"📌 El enlace también está en el PRIMER COMENTARIO.\n"
        f"👍 Si te sirve, deja tu me gusta para que sigamos publicando información real y útil.\n"
        f"También en el canal: {url_largo}\n\n"
        f"#VideoCorto #SaludNatural"
    )

    # IMPORTANTE (02-sep-2026): la marca de "short independiente ya
    # publicado hoy" NO se debe guardar aquí, porque aún no se ha subido a
    # YouTube. Si la subida falla y dejáramos la marca puesta ahora, la
    # corrida de respaldo del mismo día se bloquearía por error. El
    # orquestador la escribe SOLO después de que publicar_video devuelve un
    # short_id real.
    return {"ruta": ruta, "titulo": titulo, "descripcion": descripcion,
            "video_largo_id": elegido["video_id"], "miniatura": miniatura,
            "formato": formato}


if __name__ == "__main__":
    print(crear_short_independiente())

    print(crear_short_independiente())
