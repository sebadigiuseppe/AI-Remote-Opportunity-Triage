import os
import re
import json
import time
import html
import requests
import feedparser
import streamlit as st
from pypdf import PdfReader
from google import genai
from google.genai import types

st.set_page_config(
    page_title="AI Opportunity Triage",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;700&family=Space+Grotesk:wght@600;700&display=swap');

      html, body, [data-testid="stAppViewContainer"], [data-testid="stSidebar"] {
        font-family: 'DM Sans', sans-serif;
      }
      h1, h2, h3, [data-testid="stHeading"] * {
        font-family: 'Space Grotesk', sans-serif !important;
        letter-spacing: -0.02em;
      }
      p, li, input, textarea, select, [data-testid="stWidgetLabel"] p {
        font-family: 'DM Sans', sans-serif;
      }
      [data-testid="stSidebarCollapseButton"] {
        opacity: 1 !important;
        visibility: visible !important;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

MODELOS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen"]
PAISES_CERRADOS = {
    "usa", "united states", "us", "uk", "united kingdom", "canada",
    "europe", "germany", "france", "australia", "netherlands", "spain"
}

SOURCE_URLS = {
    "Remotive": "https://remotive.com",
    "Himalayas": "https://himalayas.app/jobs",
    "Jobicy": "https://jobicy.com",
    "We Work Remotely (CS)": "https://weworkremotely.com",
    "We Work Remotely (Mgmt)": "https://weworkremotely.com",
    "We Work Remotely (Product)": "https://weworkremotely.com",
    "RemoteJobs.lat": "https://remotejobs.lat",
    "Working Nomads": "https://www.workingnomads.com/jobs",
    "The Muse": "https://www.themuse.com/search",
    "Arbeitnow": "https://www.arbeitnow.com",
    "Indeed": "https://ar.indeed.com",
}

PRESETS = [
    {
        "id": "dev",
        "label_en": "💻 Software Developer (Full-Stack / Python / JS)",
        "label_es": "💻 Software Developer (Full-Stack / Python / JS)",
        "keywords": "software developer, software engineer, full stack, backend, frontend, python, react, typescript",
        "en": """Sample Profile: Full-Stack Software Developer
- Experience: 5+ years building web applications and APIs with Python, TypeScript/React, Node.js, and SQL.
- Languages: Fluent English and Spanish.

Preferences & Rules:
1. Must be 100% remote and open to my region / time zone (Worldwide, Americas, or LATAM).
2. Score <= 2 if US work authorization, physical relocation, or a 3rd language is required.
3. Prioritize modern engineering teams with strong remote culture (score 7-10).""",
        "es": """Perfil de Ejemplo: Desarrollador de Software Full-Stack
- Experiencia: +5 años construyendo aplicaciones web y APIs con Python, TypeScript/React, Node.js y SQL.
- Idiomas: Español nativo e Inglés fluido.

Preferencias y Reglas:
1. Debe ser 100% remoto y compatible con LATAM, Americas o Worldwide.
2. Descartar (puntaje <= 2) si exige visa/residencia en EE.UU., relocalización o un 3er idioma.
3. Priorizar equipos de ingeniería modernos con cultura remota consolidada (puntaje 7-10)."""
    },
    {
        "id": "ai",
        "label_en": "🤖 AI Engineer & Automation",
        "label_es": "🤖 AI Engineer y Automatización",
        "keywords": "ai engineer, machine learning, llm, generative ai, automation, mlops, python",
        "en": """Sample Profile: AI Engineer / LLM Workflow Builder
- Experience: 3+ years building LLM integrations, RAG pipelines, AI agents, prompt evals, and Python/API automations.
- Languages: Fluent English.

Preferences & Rules:
1. Must be 100% remote (Worldwide / Americas / LATAM).
2. Score <= 2 if strict onsite presence, US clearance, or PhD-only research is mandatory.
3. Prioritize applied AI engineering, agentic workflows, and LLM product roles (score 7-10).""",
        "es": """Perfil de Ejemplo: AI Engineer / Automatización con LLMs
- Experiencia: +3 años integrando APIs de LLMs, pipelines RAG, agentes de IA, evaluaciones y automatizaciones en Python.
- Idiomas: Inglés fluido y Español nativo.

Preferencias y Reglas:
1. Debe ser 100% remoto (Worldwide / Americas / LATAM).
2. Descartar (puntaje <= 2) si exige trabajo presencial, permiso de seguridad de EE.UU. o doctorado obligatorio.
3. Priorizar IA aplicada, flujos con agentes y desarrollo de producto con LLMs (puntaje 7-10)."""
    },
    {
        "id": "mkt",
        "label_en": "📣 Digital Marketing & Growth Manager",
        "label_es": "📣 Marketing Digital y Growth Manager",
        "keywords": "marketing manager, growth, digital marketing, performance marketing, content, seo, demand generation",
        "en": """Sample Profile: Digital Marketing & Growth Manager
- Experience: 5+ years managing B2B/SaaS acquisition, paid media, SEO/content strategy, lifecycle email, and funnel analytics.
- Languages: Bilingual English and Spanish.

Preferences & Rules:
1. 100% remote eligible from LATAM / Americas / Worldwide.
2. Score <= 2 if US residency or a 3rd language is mandatory.
3. Prioritize SaaS growth, demand gen, and international marketing leadership roles (score 7-10).""",
        "es": """Perfil de Ejemplo: Marketing Digital y Growth Manager
- Experiencia: +5 años liderando adquisición B2B/SaaS, pauta digital, SEO/contenido, email lifecycle y analítica de embudos.
- Idiomas: Español e Inglés fluido.

Preferencias y Reglas:
1. 100% remoto compatible con LATAM / Americas / Worldwide.
2. Descartar (puntaje <= 2) si exige residencia en EE.UU. o un 3er idioma.
3. Priorizar roles de Growth SaaS, generación de demanda y marketing digital internacional (puntaje 7-10)."""
    },
    {
        "id": "pm",
        "label_en": "🚀 Product / Project / Delivery Manager",
        "label_es": "🚀 Product / Project / Delivery Manager",
        "keywords": "product manager, project manager, delivery manager, program manager, operations manager, product ops",
        "en": """Sample Profile: Delivery / Project / Product Manager
- Experience: 7+ years leading cross-functional software teams, roadmaps, enterprise stakeholders, and Agile/hybrid delivery.
- Languages: Fluent English and Spanish.

Preferences & Rules:
1. Must be 100% remote compatible with Americas / LATAM / Worldwide.
2. Score <= 2 if US work authorization or onsite/hybrid is required.
3. Prioritize outcome-driven Delivery, Operations, Product Ops, or Product Management roles (score 7-10).""",
        "es": """Perfil de Ejemplo: Delivery / Project / Product Manager
- Experiencia: +7 años liderando equipos multidisciplinarios de software, roadmaps, stakeholders y entrega ágil/híbrida.
- Idiomas: Inglés fluido y Español nativo.

Preferencias y Reglas:
1. Debe ser 100% remoto compatible con Americas / LATAM / Worldwide.
2. Descartar (puntaje <= 2) si exige visa de EE.UU. o presencialidad/híbrido.
3. Priorizar roles de Delivery, Operaciones, Product Ops o Product Management orientados a resultados (puntaje 7-10)."""
    },
    {
        "id": "cs",
        "label_en": "🤝 Customer Success & Implementation",
        "label_es": "🤝 Customer Success e Implementación",
        "keywords": "customer success, implementation, onboarding, technical account manager, client operations, support lead",
        "en": """Sample Profile: Technical Customer Success & Implementation Manager
- Experience: 5+ years guiding B2B SaaS clients through onboarding, technical rollouts, executive reviews, and renewals.
- Languages: Fluent English and Spanish.

Preferences & Rules:
1. Must be 100% remote compatible with US/Americas time zones.
2. Score <= 2 if US-only residency or a 3rd language is required.
3. Prioritize client-facing SaaS Implementation, Onboarding, and Technical CSM roles (score 7-10).""",
        "es": """Perfil de Ejemplo: Customer Success Manager e Implementación
- Experiencia: +5 años guiando clientes SaaS B2B en onboarding, puestas en producción, reportes ejecutivos y renovaciones.
- Idiomas: Inglés fluido y Español nativo.

Preferencias y Reglas:
1. Debe ser 100% remoto compatible con huso horario de América / EE.UU.
2. Descartar (puntaje <= 2) si exige residencia exclusiva en EE.UU. o un 3er idioma.
3. Priorizar Implementation, Onboarding y Technical Customer Success en SaaS (puntaje 7-10)."""
    },
    {
        "id": "data",
        "label_en": "📊 Data Analyst / Business Intelligence",
        "label_es": "📊 Data Analyst / Business Intelligence",
        "keywords": "data analyst, business intelligence, analytics, sql, data engineer, bi analyst",
        "en": """Sample Profile: Data Analyst & BI Specialist
- Experience: 4+ years building SQL pipelines, executive dashboards (Power BI / Looker / Tableau), and Python data analysis.
- Languages: Fluent English and Spanish.

Preferences & Rules:
1. 100% remote eligible from LATAM / Americas / Worldwide.
2. Score <= 2 if relocation or US work visa is required.
3. Prioritize analytics, BI, and product/revenue data roles (score 7-10).""",
        "es": """Perfil de Ejemplo: Analista de Datos y BI
- Experiencia: +4 años creando consultas SQL, tableros ejecutivos (Power BI / Looker / Tableau) y análisis en Python.
- Idiomas: Inglés fluido y Español nativo.

Preferencias y Reglas:
1. 100% remoto compatible con LATAM / Americas / Worldwide.
2. Descartar (puntaje <= 2) si exige relocalización o visa de trabajo en EE.UU.
3. Priorizar roles de Analytics, BI y datos de producto/negocio (puntaje 7-10)."""
    },
]

TEXTS = {
    "en": {
        "title": "🎯 AI Remote Opportunity Triage",
        "subtitle": "Scan global remote job boards in seconds — unlock deep AI evaluation with a free Gemini API Key.",
        "mode_card_free": (
            "**⚡ Without API Key (Instant Mode)**\n\n"
            "Searches 8+ remote boards and ranks jobs by title keyword & skill overlap. Zero setup required."
        ),
        "mode_card_ai": (
            "**🤖 With a Free Gemini API Key (Deep AI Mode)**\n\n"
            "Reads your **PDF resume automatically**, catches **hidden blockers** in descriptions (visas, 3rd languages, onsite clauses), "
            "scores 1–10 highlighting **⭐ TOP MATCH**, and writes custom **CV talking points**.\n\n"
            "👉 [Get a free key in 1 min](https://aistudio.google.com/apikey) and paste it in the left sidebar."
        ),
        "setup_hdr": "Setup",
        "api_label": "Gemini API Key (Optional · Free)",
        "api_ph": "Optional: paste AQ.Ab... or leave blank",
        "api_help_title": "How to get your free Gemini Key (1 min)",
        "api_help_body": (
            "1. Open [Google AI Studio](https://aistudio.google.com/apikey) and sign in with Google.\n"
            "2. Click **+ Create API key** → **Create API key in new project**.\n"
            "3. Paste it above. *Stays only in your current browser tab and is never saved.*"
        ),
        "sources_hdr": "Job Sources",
        "sources_help": "Select which remote job boards to query. Click the 🌐 icon next to any board to open its homepage and cross-check listings directly.",
        "extra_sources": "Additional sources (off by default):",
        "src_indeed": "Indeed (Local runs only)",
        "max_label": "Max listings to score per run",
        "max_help": "Controls how many pre-filtered openings are evaluated per search. Lower numbers run faster and conserve free API quota.",
        "min_label": "Minimum fit score",
        "min_help": "Only displays jobs rated at or above this score (1–10). Scores of 9–10 with AI are highlighted as TOP MATCH.",
        "built_by": "Built by Sebastian Di Giuseppe, PMP®",
        "send_msg": "✉️ Send me a message",
        "expander_title": "📝 Your Profile, Resume Upload & Search Filters",
        "upload_label": "Optional: Upload your Resume / Profile (.pdf, .txt, .md) to auto-fill below",
        "btn_sample": "✨ Load Sample Profile",
        "sample_hint": "Pick a quick template to test the search without entering personal details:",
        "btn_ai_extract": "🤖 Extract & Auto-Fill with Gemini AI",
        "btn_raw_extract": "📄 Load Raw Text from File (No AI)",
        "warn_no_key_extract": "Paste a Gemini API Key in the left sidebar for AI extraction, or click 'Load Raw Text' right next to it.",
        "spinner_extract": "Reading file and structuring profile...",
        "warn_no_pdf_text": "No selectable text found in PDF (it may be an image scan). Please paste text manually.",
        "ok_extracted": "Profile and keywords extracted! Review below and run your search.",
        "kw_label": "Target Job Title Keywords (comma-separated)",
        "kw_ph": "e.g., software developer, ai engineer, marketing manager, product manager",
        "excl_label": "Exclude Locations / Terms (comma-separated)",
        "excl_ph": "e.g., us only, uk only, onsite, hybrid",
        "prof_label": "Your Profile, Experience, Languages & Wishes / Hard Rules",
        "prof_ph": "Example:\n- 5+ years as a Full-Stack Developer / Marketing Manager / AI Engineer\n- Fluent English & Spanish\n- Must be 100% remote compatible with LATAM / EST\n- Reject roles requiring US work authorization or relocation",
        "btn_search": "🚀 Search & Evaluate Opportunities",
        "warn_no_input": "Please enter Target Keywords or your Profile (or pick a Sample Profile above) first.",
        "status_collecting": "Collecting live remote listings...",
        "status_done": "unique listings found!",
        "prog_start": "Evaluating batches with Gemini AI...",
        "mode_local_note": "⚡ Running in Instant Mode (No API Key). Results are ranked by keyword & skill overlap; paste a free Gemini key in the sidebar anytime for deep LLM analysis.",
        "res_hdr": "Results",
        "info_empty": "No listings matched your filters and score threshold. Expand the top bar above to adjust keywords or lower the minimum score.",
        "btn_dl": "⬇️ Download HTML Briefing",
        "top_banner": "⭐ TOP MATCH ({p}/10) — Exceptional alignment with your core profile and constraints.",
        "lbl_company": "Company",
        "lbl_source": "Source",
        "lbl_location": "Location",
        "lbl_track": "Track",
        "lbl_fit": "Fit Analysis",
        "lbl_points": "Key Talking Points",
        "btn_open": "Open Job Listing →",
        "html_title": "Filtered Remote Opportunities",
        "ai_lang": "English",
    },
    "es": {
        "title": "🎯 Filtro Inteligente de Empleos Remotos",
        "subtitle": "Explorá portales globales en segundos — sumá una Gemini API Key gratuita para activar el análisis profundo con IA.",
        "mode_card_free": (
            "**⚡ Sin API Key (Modo Rápido)**\n\n"
            "Busca en más de 8 portales y ordena ofertas por coincidencia de palabras clave y habilidades. Sin configurar nada."
        ),
        "mode_card_ai": (
            "**🤖 Con Gemini API Key Gratis (Análisis Profundo con IA)**\n\n"
            "Lee tu **CV en PDF automáticamente**, detecta **requisitos ocultos** en la letra chica (visa, 3er idioma, presencialidad), "
            "puntúa del 1 al 10 destacando **⭐ TOP MATCH** y te dice **qué puntos resaltar al postular**.\n\n"
            "👉 [Sacá tu clave gratis en 1 min](https://aistudio.google.com/apikey) y pegala en el menú izquierdo."
        ),
        "setup_hdr": "Configuración",
        "api_label": "Gemini API Key (Opcional · Gratis)",
        "api_ph": "Opcional: pegá AQ.Ab... o dejalo vacío",
        "api_help_title": "Cómo sacar tu API Key gratis (1 min)",
        "api_help_body": (
            "1. Entrá a [Google AI Studio](https://aistudio.google.com/apikey) con tu cuenta de Google.\n"
            "2. Tocá **+ Create API key** → **Create API key in new project**.\n"
            "3. Pegala arriba. *Vive solo en tu pestaña actual y nunca se guarda.*"
        ),
        "sources_hdr": "Fuentes de Empleo",
        "sources_help": "Elegí qué portales consultar. Hacé click en el ícono 🌐 al lado de cada portal para abrir su web y verificar ofertas directamente.",
        "extra_sources": "Fuentes adicionales (desactivadas por defecto):",
        "src_indeed": "Indeed (Solo ejecución local)",
        "max_label": "Máximo de ofertas a evaluar",
        "max_help": "Controla cuántas vacantes pre-filtradas se evalúan por búsqueda. Números menores corren más rápido y cuidan tu cuota gratuita.",
        "min_label": "Puntaje mínimo de encaje",
        "min_help": "Muestra solo ofertas con este puntaje o superior (1–10). Con IA, los puntajes 9 y 10 se destacan como TOP MATCH.",
        "built_by": "Creado por Sebastian Di Giuseppe, PMP®",
        "send_msg": "✉️ Escribime un mensaje",
        "expander_title": "📝 Tu Perfil, Subida de CV y Filtros de Búsqueda",
        "upload_label": "Opcional: Subí tu CV / Perfil (.pdf, .txt, .md) para completar automáticamente abajo",
        "btn_sample": "✨ Cargar Ejemplo",
        "sample_hint": "Elegí un perfil rápido para probar la búsqueda sin exponer tus datos reales:",
        "btn_ai_extract": "🤖 Extraer y Autocompletar con IA",
        "btn_raw_extract": "📄 Cargar Texto Crudo (Sin IA)",
        "warn_no_key_extract": "Pegá una Gemini API Key en el menú izquierdo para usar IA, o tocá 'Cargar Texto Crudo'.",
        "spinner_extract": "Leyendo archivo y estructurando perfil...",
        "warn_no_pdf_text": "No se encontró texto seleccionable en el PDF (puede ser una imagen escaneada). Pegá tu texto manualmente.",
        "ok_extracted": "¡Perfil y palabras clave extraídas! Revisá abajo y corré tu búsqueda.",
        "kw_label": "Palabras clave del puesto (separadas por coma, mejor en inglés)",
        "kw_ph": "ej: software developer, ai engineer, marketing manager, product manager",
        "excl_label": "Excluir ubicaciones / términos (separados por coma)",
        "excl_ph": "ej: us only, uk only, onsite, hybrid",
        "prof_label": "Tu Perfil, Experiencia, Idiomas y Deseos / Reglas Duras",
        "prof_ph": "Ejemplo:\n- +5 años como Software Developer / Marketing Manager / AI Engineer\n- Español nativo e Inglés fluido\n- Debe ser 100% remoto compatible con LATAM / huso horario de América\n- Descartar si exige visa de EE.UU. o relocalización",
        "btn_search": "🚀 Buscar y Evaluar Oportunidades",
        "warn_no_input": "Completá palabras clave o tu perfil (o elegí un Perfil de Ejemplo arriba) antes de buscar.",
        "status_collecting": "Recolectando ofertas remotas en vivo...",
        "status_done": "ofertas únicas encontradas!",
        "prog_start": "Evaluando lotes con Gemini IA...",
        "mode_local_note": "⚡ Corriendo en Modo Rápido (Sin API Key). Las ofertas se puntúan por coincidencia de palabras clave y habilidades; pegá una Gemini Key gratis en el menú izquierdo cuando quieras análisis profundo con IA.",
        "res_hdr": "Resultados",
        "info_empty": "Ninguna oferta pasó tus filtros y puntaje mínimo. Expandí la barra de arriba para ajustar palabras clave o bajar el puntaje.",
        "btn_dl": "⬇️ Descargar Reporte HTML",
        "top_banner": "⭐ TOP MATCH ({p}/10) — Coincidencia excepcional con tu perfil y reglas.",
        "lbl_company": "Empresa",
        "lbl_source": "Fuente",
        "lbl_location": "Ubicación",
        "lbl_track": "Enfoque",
        "lbl_fit": "Análisis de encaje",
        "lbl_points": "Puntos clave a destacar",
        "btn_open": "Ver oferta →",
        "html_title": "Oportunidades Remotas Filtradas",
        "ai_lang": "Spanish",
    }
}

if "lang" not in st.session_state:
    qp_lang = st.query_params.get("lang", "en")
    st.session_state["lang"] = qp_lang if qp_lang in ("en", "es") else "en"

for clave, valor_default in {
    "api_key_input": os.getenv("GEMINI_API_KEY", ""),
    "keywords_input": "",
    "excl_loc_input": "us only, usa only, united states only, uk only, canada only, onsite, hybrid",
    "perfil_input": "",
    "search_done": False,
    "run_search_now": False,
    "used_local_mode": False,
}.items():
    if clave not in st.session_state:
        st.session_state[clave] = valor_default

lang = st.session_state["lang"]
T = TEXTS[lang]


def limpiar_html(texto):
    texto = re.sub(r"<[^>]+>", " ", texto or "")
    return re.sub(r"\s+", " ", html.unescape(texto)).strip()


def a_texto(val):
    if isinstance(val, list):
        return " · ".join(str(x) for x in val)
    return str(val or "")


def extraer_texto_archivo(uploaded_file):
    nombre = uploaded_file.name.lower()
    if nombre.endswith(".pdf"):
        reader = PdfReader(uploaded_file)
        paginas = [p.extract_text() or "" for p in reader.pages]
        return "\n".join(paginas).strip()
    return uploaded_file.read().decode("utf-8", errors="ignore").strip()


def extraer_perfil_con_ia(client, texto_cv, idioma_salida):
    prompt = f"""
Extract a structured job-search profile from this resume/document.
Return ONLY valid JSON with two string fields:
{{
  "keywords": "comma-separated target job title keywords IN ENGLISH (5 to 8 concise role keywords so they match global job boards, e.g. software developer, marketing manager, ai engineer)",
  "profile_summary": "concise summary in {idioma_salida} of experience, skills, languages, and suggested remote filtering rules based on the resume"
}}

RESUME TEXT:
{texto_cv[:8000]}
"""
    for modelo in MODELOS:
        try:
            resp = client.models.generate_content(model=modelo, contents=prompt)
            raw = (resp.text or "").strip()
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                raw = match.group(0)
            return json.loads(raw)
        except Exception:
            time.sleep(1)
    raise RuntimeError("Could not parse resume with Gemini right now.")


def prefiltrar(titulo, ubicacion, keywords, excl_loc):
    t = titulo.lower()
    u = (ubicacion or "").strip().lower()
    if any(bad in u for bad in excl_loc) or u in PAISES_CERRADOS:
        return False
    if not keywords:
        return True
    return any(k in t for k in keywords)


def obtener_remotive(keywords, excl_loc):
    ofertas = []
    try:
        r = requests.get("https://remotive.com/api/remote-jobs?limit=100", timeout=20)
        r.raise_for_status()
        for job in r.json().get("jobs", []):
            titulo = job.get("title", "")
            loc = job.get("candidate_required_location", "Worldwide")
            if prefiltrar(titulo, loc, keywords, excl_loc):
                ofertas.append({
                    "fuente": "Remotive",
                    "titulo": titulo,
                    "empresa": job.get("company_name", ""),
                    "ubicacion": loc,
                    "url": job.get("url", ""),
                    "descripcion": limpiar_html(job.get("description", ""))[:1300],
                })
    except Exception as e:
        st.warning(f"Remotive: {e}")
    return ofertas


def obtener_himalayas(keywords, excl_loc):
    ofertas = []
    queries = keywords[:4] if keywords else ["remote", "software", "marketing", "manager"]
    for q in queries:
        try:
            r = requests.get(f"https://himalayas.app/jobs/api/search?q={requests.utils.quote(q)}&limit=20", timeout=20)
            r.raise_for_status()
            for job in r.json().get("jobs", []):
                titulo = job.get("title", "")
                locs = job.get("locationRestrictions") or []
                loc_str = ", ".join(locs) if locs else "Worldwide"
                if prefiltrar(titulo, loc_str, keywords, excl_loc):
                    ofertas.append({
                        "fuente": "Himalayas",
                        "titulo": titulo,
                        "empresa": job.get("companyName", ""),
                        "ubicacion": loc_str,
                        "url": job.get("guid") or job.get("applicationLink", ""),
                        "descripcion": limpiar_html(job.get("description") or job.get("excerpt", ""))[:1300],
                    })
            time.sleep(0.4)
        except Exception as e:
            st.warning(f"Himalayas ({q}): {e}")
    return ofertas


def obtener_jobicy(keywords, excl_loc):
    ofertas = []
    try:
        r = requests.get("https://jobicy.com/api/v2/remote-jobs?count=50", timeout=20)
        r.raise_for_status()
        for job in r.json().get("jobs", []):
            titulo = job.get("jobTitle", "")
            loc = job.get("jobGeo", "Anywhere")
            if prefiltrar(titulo, loc, keywords, excl_loc):
                ofertas.append({
                    "fuente": "Jobicy",
                    "titulo": titulo,
                    "empresa": job.get("companyName", ""),
                    "ubicacion": loc,
                    "url": job.get("url", ""),
                    "descripcion": limpiar_html(job.get("jobDescription", ""))[:1300],
                })
    except Exception as e:
        st.warning(f"Jobicy: {e}")
    return ofertas


def obtener_working_nomads(keywords, excl_loc):
    ofertas = []
    try:
        r = requests.get("https://www.workingnomads.com/api/exposed_jobs/", timeout=20)
        r.raise_for_status()
        for job in r.json()[:120]:
            titulo = job.get("title", "")
            loc = job.get("location", "Remote")
            if prefiltrar(titulo, loc, keywords, excl_loc):
                ofertas.append({
                    "fuente": "Working Nomads",
                    "titulo": titulo,
                    "empresa": job.get("company_name", ""),
                    "ubicacion": loc,
                    "url": job.get("url", ""),
                    "descripcion": limpiar_html(job.get("description", ""))[:1300],
                })
    except Exception as e:
        st.warning(f"Working Nomads: {e}")
    return ofertas


def obtener_themuse(keywords, excl_loc):
    ofertas = []
    try:
        r = requests.get("https://www.themuse.com/api/public/jobs?location=Flexible%20%2F%20Remote&page=1", timeout=20)
        r.raise_for_status()
        for job in r.json().get("results", []):
            titulo = job.get("name", "")
            locs = [l.get("name", "") for l in (job.get("locations") or []) if l.get("name")]
            loc = ", ".join(locs) if locs else "Flexible / Remote"
            if prefiltrar(titulo, loc, keywords, excl_loc):
                ofertas.append({
                    "fuente": "The Muse",
                    "titulo": titulo,
                    "empresa": (job.get("company") or {}).get("name", ""),
                    "ubicacion": loc,
                    "url": (job.get("refs") or {}).get("landing_page", ""),
                    "descripcion": limpiar_html(job.get("contents", ""))[:1300],
                })
    except Exception as e:
        st.warning(f"The Muse: {e}")
    return ofertas


def obtener_arbeitnow(keywords, excl_loc):
    ofertas = []
    try:
        r = requests.get("https://www.arbeitnow.com/api/job-board-api", timeout=20)
        r.raise_for_status()
        for job in r.json().get("data", []):
            if not job.get("remote"):
                continue
            titulo = job.get("title", "")
            loc = f"Remote ({job.get('location', 'Global')})"
            if prefiltrar(titulo, loc, keywords, excl_loc):
                ofertas.append({
                    "fuente": "Arbeitnow",
                    "titulo": titulo,
                    "empresa": job.get("company_name", ""),
                    "ubicacion": loc,
                    "url": job.get("url", ""),
                    "descripcion": limpiar_html(job.get("description", ""))[:1300],
                })
    except Exception as e:
        st.warning(f"Arbeitnow: {e}")
    return ofertas


def obtener_rss(feeds, keywords, excl_loc):
    ofertas = []
    for nombre, feed_url in feeds:
        try:
            d = feedparser.parse(feed_url)
            for entry in d.entries[:40]:
                titulo = entry.get("title", "")
                if prefiltrar(titulo, "", keywords, excl_loc):
                    ofertas.append({
                        "fuente": nombre,
                        "titulo": titulo,
                        "empresa": entry.get("author", "See listing"),
                        "ubicacion": "Remote (check region)",
                        "url": entry.get("link", ""),
                        "descripcion": limpiar_html(entry.get("summary", ""))[:1300],
                    })
        except Exception as e:
            st.warning(f"RSS {nombre}: {e}")
    return ofertas


def obtener_indeed(keywords, excl_loc):
    ofertas = []
    try:
        from jobspy import scrape_jobs
    except ImportError:
        st.info("Indeed skipped: `python-jobspy` is intended for local runs.")
        return []
    terminos = [f"{k} remote" for k in (keywords[:3] if keywords else ["software developer", "marketing manager"])]
    for term in terminos:
        try:
            df = scrape_jobs(
                site_name=["indeed"],
                search_term=term,
                location="Argentina",
                results_wanted=8,
                hours_old=168,
                country_indeed="Argentina",
            )
            for _, row in df.iterrows():
                titulo = str(row.get("title", ""))
                loc = str(row.get("location", ""))
                url = str(row.get("job_url", ""))
                if url and prefiltrar(titulo, loc, keywords, excl_loc):
                    ofertas.append({
                        "fuente": "Indeed",
                        "titulo": titulo,
                        "empresa": str(row.get("company", "")),
                        "ubicacion": loc,
                        "url": url,
                        "descripcion": limpiar_html(str(row.get("description", "")))[:1300],
                    })
        except Exception as e:
            st.warning(f"Indeed ({term}): {e}")
    return ofertas


def evaluar_sin_ia(perfil, keywords, oferta, lang_code):
    texto = f"{oferta['titulo']} {oferta['ubicacion']} {oferta['descripcion']}".lower()
    loc_l = oferta["ubicacion"].lower()

    stopwords = {
        "with", "that", "this", "from", "your", "have", "must", "only", "more", "years",
        "para", "como", "con", "los", "las", "una", "uno", "del", "que", "por", "sobre",
        "debe", "ser", "sin", "sus", "role", "roles", "profile", "perfil", "sample", "ejemplo",
        "experience", "experiencia", "languages", "idiomas", "rules", "reglas", "score", "puntaje",
        "remote", "remoto", "fluent", "fluido"
    }
    tokens_perfil = set(re.findall(r"[a-zA-Záéíóúñ]{4,}", perfil.lower())) - stopwords
    coinc_kw = [k for k in keywords if k in texto]
    coinc_skills = [w for w in tokens_perfil if w in texto]

    puntaje = 4
    puntaje += min(2, len(coinc_kw))
    puntaje += min(2, len(coinc_skills) // 3)
    if any(r in loc_l for r in ("worldwide", "anywhere", "latam", "latin america", "americas", "argentina")):
        puntaje += 1
    puntaje = max(1, min(8, puntaje))

    top_hits = ", ".join((coinc_kw + sorted(coinc_skills))[:5]) or "remote keywords"
    if lang_code == "es":
        return {
            "puntaje": puntaje,
            "enfoque": "Coincidencia Rápida (Sin IA)",
            "motivo": f"Coincidencia local automática sin API key (términos detectados: {top_hits}).",
            "destacar": f"Verificar elegibilidad geográfica y resaltar: {top_hits}.",
        }
    return {
        "puntaje": puntaje,
        "enfoque": "Instant Match (No-AI Mode)",
        "motivo": f"Automatic local keyword/skill match without API key (matched: {top_hits}).",
        "destacar": f"Verify region eligibility and emphasize: {top_hits}.",
    }


def evaluar_lote(client, perfil, lote, idioma_salida):
    prompt = f"""
You are an expert remote tech recruiter advisor. Score each job offer against this candidate's profile and preferences.
Write all text fields ("enfoque", "motivo", "destacar") in {idioma_salida}.

CANDIDATE PROFILE & RULES:
{perfil}

Return ONLY valid JSON (an array of objects, no markdown or extra text) matching:
[
  {{
    "index": 0,
    "puntaje": 8,
    "enfoque": "Role track in {idioma_salida}",
    "motivo": "Concise 1-2 sentence explanation in {idioma_salida} of fit or why score is low.",
    "destacar": "2 concrete talking points in {idioma_salida} to emphasize if applying"
  }}
]

JOBS TO EVALUATE:
{json.dumps(lote, ensure_ascii=False)}
"""
    ultimo_error = None
    for modelo in MODELOS:
        try:
            resp = client.models.generate_content(model=modelo, contents=prompt)
            texto = (resp.text or "").strip()
            match = re.search(r"\[.*\]", texto, re.DOTALL)
            if match:
                texto = match.group(0)
            return json.loads(texto), modelo
        except Exception as e:
            ultimo_error = e
            time.sleep(1.5)
    raise ultimo_error


def construir_html(resultados, t):
    cards = ""
    for item in resultados:
        o, e = item["oferta"], item["eval"]
        p = int(e.get("puntaje", 0))
        es_top = p >= 9
        color = "#15803d" if es_top else "#1e40af"
        bg = "#f0fdf4" if es_top else "#ffffff"
        badge = "<span style='background:#15803d;color:#fff;padding:3px 9px;border-radius:4px;font-size:12px;font-weight:700;margin-right:8px;'>⭐ TOP MATCH</span>" if es_top else ""
        src = a_texto(o.get("fuente"))
        src_url = SOURCE_URLS.get(src, "#")
        cards += f"""
        <div style="background:{bg};border:1px solid #d1d5db;border-left:5px solid {color};padding:14px;margin-bottom:14px;border-radius:6px;font-family:'DM Sans',Arial,sans-serif;">
          <h3 style="margin:0;">{badge}[{p}/10] {html.escape(a_texto(o['titulo']))}</h3>
          <p style="margin:6px 0;color:#374151;">
            <strong>{t['lbl_company']}:</strong> {html.escape(a_texto(o['empresa']))} ·
            <strong>{t['lbl_source']}:</strong> <a href="{html.escape(src_url)}" target="_blank">{html.escape(src)}</a> ·
            <strong>{t['lbl_location']}:</strong> {html.escape(a_texto(o['ubicacion']))} ·
            <strong>{t['lbl_track']}:</strong> {html.escape(a_texto(e.get('enfoque')))}
          </p>
          <p style="margin:6px 0;"><strong>{t['lbl_fit']}:</strong> {html.escape(a_texto(e.get('motivo')))}</p>
          <p style="margin:6px 0;"><strong>{t['lbl_points']}:</strong> {html.escape(a_texto(e.get('destacar')))}</p>
          <a href="{html.escape(a_texto(o['url']))}" target="_blank" style="font-weight:600;color:#1d4ed8;">{t['btn_open']}</a>
        </div>"""
    return f"<html><body style='max-width:850px;margin:24px auto;padding:0 16px;'><h2>{t['html_title']}</h2>{cards}</body></html>"


# ==================== SIDEBAR ====================
with st.sidebar:
    c_en, c_es = st.columns(2)
    with c_en:
        if st.button("🇺🇸 EN", use_container_width=True, type="primary" if lang == "en" else "secondary"):
            st.session_state["lang"] = "en"
            st.query_params["lang"] = "en"
            st.rerun()
    with c_es:
        if st.button("🇪🇸 ES", use_container_width=True, type="primary" if lang == "es" else "secondary"):
            st.session_state["lang"] = "es"
            st.query_params["lang"] = "es"
            st.rerun()

    st.header(T["setup_hdr"])
    api_key = st.text_input(T["api_label"], key="api_key_input", type="password", placeholder=T["api_ph"])
    with st.expander(T["api_help_title"]):
        st.markdown(T["api_help_body"])

    st.subheader(T["sources_hdr"], help=T["sources_help"])
    usar_remotive = st.checkbox("Remotive (Global) [🌐](https://remotive.com)", value=True)
    usar_himalayas = st.checkbox("Himalayas (Global / LATAM) [🌐](https://himalayas.app/jobs)", value=True)
    usar_jobicy = st.checkbox("Jobicy (Global) [🌐](https://jobicy.com)", value=True)
    usar_wwr = st.checkbox("We Work Remotely (RSS) [🌐](https://weworkremotely.com)", value=True)
    usar_rjlat = st.checkbox("RemoteJobs.lat (LATAM USD) [🌐](https://remotejobs.lat)", value=True)

    st.caption(T["extra_sources"])
    usar_wn = st.checkbox("Working Nomads [🌐](https://www.workingnomads.com/jobs)", value=False)
    usar_muse = st.checkbox("The Muse (US / Remote) [🌐](https://www.themuse.com/search)", value=False)
    usar_arbeit = st.checkbox("Arbeitnow (EU / Remote) [🌐](https://www.arbeitnow.com)", value=False)
    usar_indeed = st.checkbox(f"{T['src_indeed']} [🌐](https://ar.indeed.com)", value=False)

    max_ofertas = st.slider(T["max_label"], 9, 45, 21, step=3, help=T["max_help"])
    puntaje_min = st.slider(T["min_label"], 1, 9, 6, help=T["min_help"])

    st.divider()
    st.markdown(
        f"**{T['built_by']}**\n\n"
        f"[LinkedIn](https://www.linkedin.com/in/sebadigiuseppe/) · "
        f"[{T['send_msg']}](mailto:scanevaro87@gmail.com?subject=AI%20Opportunity%20Triage%20App)\n\n"
        "`scanevaro87@gmail.com`"
    )

# ==================== CABECERA ====================
st.title(T["title"])
st.caption(T["subtitle"])

# Comparativa visible cuando no hay API Key ni búsqueda en curso
if not api_key.strip() and not st.session_state["search_done"]:
    c_m1, c_m2 = st.columns(2)
    with c_m1:
        st.info(T["mode_card_free"])
    with c_m2:
        st.success(T["mode_card_ai"])

# ==================== PANEL COLAPSABLE DE PERFIL ====================
with st.expander(T["expander_title"], expanded=not st.session_state["search_done"]):
    c_up, c_ex = st.columns([2, 1])
    with c_up:
        archivo_cv = st.file_uploader(T["upload_label"], type=["pdf", "txt", "md"])
    with c_ex:
        st.write("")
        st.write("")
        with st.popover(T["btn_sample"], use_container_width=True):
            st.caption(T["sample_hint"])
            for preset in PRESETS:
                if st.button(preset[f"label_{lang}"], key=f"preset_{preset['id']}", use_container_width=True):
                    st.session_state["keywords_input"] = preset["keywords"]
                    st.session_state["perfil_input"] = preset[lang]
                    st.rerun()

    if archivo_cv is not None:
        b1, b2 = st.columns(2)
        with b1:
            if st.button(T["btn_ai_extract"], use_container_width=True):
                if not api_key.strip():
                    st.warning(T["warn_no_key_extract"])
                else:
                    with st.spinner(T["spinner_extract"]):
                        try:
                            raw_txt = extraer_texto_archivo(archivo_cv)
                            if not raw_txt.strip():
                                st.warning(T["warn_no_pdf_text"])
                            else:
                                client_tmp = genai.Client(api_key=api_key.strip(), http_options=types.HttpOptions(timeout=30_000))
                                parsed = extraer_perfil_con_ia(client_tmp, raw_txt, T["ai_lang"])
                                st.session_state["keywords_input"] = parsed.get("keywords", "")
                                st.session_state["perfil_input"] = parsed.get("profile_summary", raw_txt[:3000])
                                st.success(T["ok_extracted"])
                                st.rerun()
                        except Exception as e:
                            st.error(f"Error: {e}")
        with b2:
            if st.button(T["btn_raw_extract"], use_container_width=True):
                try:
                    raw_txt = extraer_texto_archivo(archivo_cv)
                    if not raw_txt.strip():
                        st.warning(T["warn_no_pdf_text"])
                    else:
                        st.session_state["perfil_input"] = raw_txt[:4000]
                        st.rerun()
                except Exception as e:
                    st.error(f"Error: {e}")

    col1, col2 = st.columns(2)
    with col1:
        keywords_str = st.text_input(T["kw_label"], key="keywords_input", placeholder=T["kw_ph"])
    with col2:
        excl_loc_str = st.text_input(T["excl_label"], key="excl_loc_input", placeholder=T["excl_ph"])

    perfil_txt = st.text_area(T["prof_label"], key="perfil_input", height=180, placeholder=T["prof_ph"])
    buscar_click = st.button(T["btn_search"], type="primary")

# Colapsa inmediatamente al iniciar la búsqueda
if buscar_click:
    if not st.session_state.get("keywords_input", "").strip() and not st.session_state.get("perfil_input", "").strip():
        st.warning(T["warn_no_input"])
    else:
        st.session_state["search_done"] = True
        st.session_state["run_search_now"] = True
        st.rerun()

# ==================== EJECUCIÓN DE BÚSQUEDA ====================
if st.session_state.get("run_search_now"):
    st.session_state["run_search_now"] = False
    keywords_val = st.session_state.get("keywords_input", "")
    excl_loc_val = st.session_state.get("excl_loc_input", "")
    perfil_val = st.session_state.get("perfil_input", "")
    api_val = st.session_state.get("api_key_input", "").strip()

    keywords = [k.strip().lower() for k in keywords_val.split(",") if k.strip()]
    excl_loc = [e.strip().lower() for e in excl_loc_val.split(",") if e.strip()]

    todas = []
    with st.status(T["status_collecting"], expanded=True) as status:
        if usar_remotive:
            st.write("Remotive...")
            todas += obtener_remotive(keywords, excl_loc)
        if usar_himalayas:
            st.write("Himalayas...")
            todas += obtener_himalayas(keywords, excl_loc)
        if usar_jobicy:
            st.write("Jobicy...")
            todas += obtener_jobicy(keywords, excl_loc)
        feeds = []
        if usar_wwr:
            feeds += [
                ("We Work Remotely (CS)", "https://weworkremotely.com/categories/remote-customer-support-jobs.rss"),
                ("We Work Remotely (Mgmt)", "https://weworkremotely.com/categories/remote-management-and-finance-jobs.rss"),
                ("We Work Remotely (Product)", "https://weworkremotely.com/categories/remote-product-jobs.rss"),
            ]
        if usar_rjlat:
            feeds.append(("RemoteJobs.lat", "https://remotejobs.lat/rss.xml"))
        if feeds:
            st.write("RSS Feeds...")
            todas += obtener_rss(feeds, keywords, excl_loc)
        if usar_wn:
            st.write("Working Nomads...")
            todas += obtener_working_nomads(keywords, excl_loc)
        if usar_muse:
            st.write("The Muse...")
            todas += obtener_themuse(keywords, excl_loc)
        if usar_arbeit:
            st.write("Arbeitnow...")
            todas += obtener_arbeitnow(keywords, excl_loc)
        if usar_indeed:
            st.write("Indeed...")
            todas += obtener_indeed(keywords, excl_loc)

        unicas = []
        vistas = set()
        for o in todas:
            if o["url"] and o["url"] not in vistas:
                vistas.add(o["url"])
                unicas.append(o)
        status.update(label=f"{len(unicas)} {T['status_done']}", state="complete")

    a_evaluar = unicas[:max_ofertas]
    if not a_evaluar:
        st.session_state["resultados"] = []
        st.session_state["used_local_mode"] = not bool(api_val)
    elif not api_val:
        aprobadas = []
        for o in a_evaluar:
            ev = evaluar_sin_ia(perfil_val, keywords, o, lang)
            if ev["puntaje"] >= puntaje_min:
                aprobadas.append({"oferta": o, "eval": ev})
        aprobadas.sort(key=lambda x: x["eval"]["puntaje"], reverse=True)
        st.session_state["resultados"] = aprobadas
        st.session_state["used_local_mode"] = True
    else:
        client = genai.Client(api_key=api_val, http_options=types.HttpOptions(timeout=30_000))
        aprobadas = []
        tam_lote = 3
        total_lotes = (len(a_evaluar) + tam_lote - 1) // tam_lote
        barra = st.progress(0, text=T["prog_start"])

        for n, i in enumerate(range(0, len(a_evaluar), tam_lote), start=1):
            lote_o = a_evaluar[i:i+tam_lote]
            lote_p = [
                {"index": idx, "titulo": o["titulo"], "empresa": o["empresa"], "ubicacion": o["ubicacion"], "descripcion": o["descripcion"]}
                for idx, o in enumerate(lote_o)
            ]
            try:
                evals, modelo_usado = evaluar_lote(client, perfil_val, lote_p, T["ai_lang"])
                for ev in evals:
                    idx_real = int(ev["index"])
                    if 0 <= idx_real < len(lote_o) and int(ev.get("puntaje", 0)) >= puntaje_min:
                        aprobadas.append({"oferta": lote_o[idx_real], "eval": ev})
                barra.progress(n / total_lotes, text=f"{n}/{total_lotes} ({modelo_usado}) · Matches: {len(aprobadas)}")
            except Exception as e:
                barra.progress(n / total_lotes, text=f"{n}/{total_lotes} skipped: {str(e)[:60]}")
            time.sleep(1.2)

        aprobadas.sort(key=lambda x: int(x["eval"].get("puntaje", 0)), reverse=True)
        st.session_state["resultados"] = aprobadas
        st.session_state["used_local_mode"] = False

# ==================== RESULTADOS ====================
if "resultados" in st.session_state:
    res = st.session_state["resultados"]
    top_count = sum(1 for item in res if int(item["eval"].get("puntaje", 0)) >= 9)
    sub = f"⭐ Top Matches (9-10): {top_count} · Total: {len(res)}" if top_count else f"Total: {len(res)}"
    st.subheader(f"{T['res_hdr']} — {sub}")

    if st.session_state.get("used_local_mode"):
        st.info(T["mode_local_note"])

    if not res:
        st.info(T["info_empty"])
    else:
        st.download_button(
            T["btn_dl"],
            data=construir_html(res, T),
            file_name="oportunidades_hoy.html",
            mime="text/html",
        )
        for item in res:
            o, e = item["oferta"], item["eval"]
            p = int(e.get("puntaje", 0))
            src = a_texto(o.get("fuente"))
            src_url = SOURCE_URLS.get(src, "#")

            with st.container(border=True):
                if p >= 9:
                    st.success(T["top_banner"].format(p=p))
                    st.markdown(f"### ⭐ TOP MATCH · [{p}/10] {o['titulo']}")
                else:
                    st.markdown(f"### [{p}/10] {o['titulo']}")

                st.markdown(
                    f"**{T['lbl_company']}:** {o['empresa']} · "
                    f"**{T['lbl_source']}:** [{src}]({src_url}) · "
                    f"**{T['lbl_location']}:** {o['ubicacion']} · "
                    f"**{T['lbl_track']}:** {a_texto(e.get('enfoque'))}"
                )
                st.write(f"**{T['lbl_fit']}:** {a_texto(e.get('motivo'))}")
                st.write(f"**{T['lbl_points']}:** {a_texto(e.get('destacar'))}")
                st.link_button(T["btn_open"], o["url"])