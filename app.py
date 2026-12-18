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
    "Indeed": "https://ar.indeed.com",
}

EJEMPLO_KEYWORDS = "software developer, ai engineer, marketing manager, product manager, customer success, data analyst, project manager"
EJEMPLO_PERFIL = """Sample Profile (edit to match your own background):
- Target Roles: Software Developer (Full-Stack / Python / React), AI Engineer, Digital Marketing Manager, Product Manager, Data Analyst, or Customer Success.
- Experience: 5+ years working remotely with distributed international teams.
- Languages: Fluent English (plus Spanish).

Preferences & Hard Rules:
1. Must be 100% remote and open to my region / time zone (e.g., Worldwide, Americas, or LATAM).
2. Score <= 2 if US-only work authorization, physical relocation, or an unlisted 3rd language is required.
3. Prioritize roles with clear skill overlap and remote flexibility (score 7-10)."""

for clave, valor_default in {
    "keywords_input": "",
    "excl_loc_input": "us only, usa only, united states only, uk only, canada only, onsite, hybrid",
    "perfil_input": "",
    "search_done": False,
}.items():
    if clave not in st.session_state:
        st.session_state[clave] = valor_default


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


def extraer_perfil_con_ia(client, texto_cv):
    prompt = f"""
Extract a structured job-search profile from this resume/document.
Return ONLY valid JSON with two string fields:
{{
  "keywords": "comma-separated target job title keywords (5 to 8 concise role keywords in English, e.g. software developer, marketing manager, ai engineer)",
  "profile_summary": "concise summary of experience, skills, languages, and suggested remote filtering rules based on the resume"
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
        st.warning(f"Remotive notice: {e}")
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
            st.warning(f"Himalayas ({q}) notice: {e}")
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
        st.warning(f"Jobicy notice: {e}")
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
            st.warning(f"RSS {nombre} notice: {e}")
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
            st.warning(f"Indeed ({term}) notice: {e}")
    return ofertas


def evaluar_lote(client, perfil, lote):
    prompt = f"""
You are an expert remote tech recruiter advisor. Score each job offer against this candidate's profile and preferences.

CANDIDATE PROFILE & RULES:
{perfil}

Return ONLY valid JSON (an array of objects, no markdown or extra text) matching:
[
  {{
    "index": 0,
    "puntaje": 8,
    "enfoque": "Role track (e.g. Engineering / Marketing / Delivery)",
    "motivo": "Concise 1-2 sentence explanation of fit or why score is low.",
    "destacar": "2 concrete talking points to emphasize if applying"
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


def construir_html(resultados):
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
        <div style="background:{bg};border:1px solid #d1d5db;border-left:5px solid {color};padding:14px;margin-bottom:14px;border-radius:6px;font-family:Arial,sans-serif;">
          <h3 style="margin:0;">{badge}[{p}/10] {html.escape(a_texto(o['titulo']))}</h3>
          <p style="margin:6px 0;color:#374151;">
            <strong>Company:</strong> {html.escape(a_texto(o['empresa']))} ·
            <strong>Source:</strong> <a href="{html.escape(src_url)}" target="_blank">{html.escape(src)}</a> ·
            <strong>Location:</strong> {html.escape(a_texto(o['ubicacion']))} ·
            <strong>Track:</strong> {html.escape(a_texto(e.get('enfoque')))}
          </p>
          <p style="margin:6px 0;"><strong>Analysis:</strong> {html.escape(a_texto(e.get('motivo')))}</p>
          <p style="margin:6px 0;"><strong>Highlights:</strong> {html.escape(a_texto(e.get('destacar')))}</p>
          <a href="{html.escape(a_texto(o['url']))}" target="_blank" style="font-weight:600;color:#1d4ed8;">Open Job Listing &rarr;</a>
        </div>"""
    return f"<html><body style='max-width:850px;margin:24px auto;padding:0 16px;'><h2>AI Filtered Opportunities</h2>{cards}</body></html>"


# ==================== CABECERA ====================
st.title("🎯 AI Remote Opportunity Triage")
st.caption("Bring Your Own Gemini API Key · Aggregates global remote job boards and scores them against your profile & wishes.")

# ==================== SIDEBAR ====================
with st.sidebar:
    st.header("Setup")
    api_key = st.text_input("Gemini API Key (Free)", type="password", placeholder="Paste your AQ.Ab... or AIza... key")
    with st.expander("How to get a free Gemini Key (1 min)"):
        st.markdown(
            "1. Open [Google AI Studio](https://aistudio.google.com/apikey) and sign in with Google.\n"
            "2. Accept the Terms of Service.\n"
            "3. Click **+ Create API key** → choose **Create API key in new project**.\n"
            "4. Paste it above. *Your key stays only in your active browser session and is never stored.*"
        )

    st.subheader(
        "Job Sources",
        help="Select which remote job boards to query. Click the 🌐 icon next to any board to open its homepage and cross-check listings directly."
    )
    usar_remotive = st.checkbox("Remotive (Global) [🌐](https://remotive.com)", value=True)
    usar_himalayas = st.checkbox("Himalayas (Global / LATAM) [🌐](https://himalayas.app/jobs)", value=True)
    usar_jobicy = st.checkbox("Jobicy (Global) [🌐](https://jobicy.com)", value=True)
    usar_wwr = st.checkbox("We Work Remotely (RSS) [🌐](https://weworkremotely.com)", value=True)
    usar_rjlat = st.checkbox("RemoteJobs.lat (LATAM USD) [🌐](https://remotejobs.lat)", value=True)
    usar_indeed = st.checkbox("Indeed (Local runs only) [🌐](https://ar.indeed.com)", value=False)

    max_ofertas = st.slider(
        "Max listings to score per run",
        9, 45, 21, step=3,
        help="Controls how many pre-filtered openings are sent to Gemini AI per search. Lower numbers run faster and conserve your free API quota."
    )
    puntaje_min = st.slider(
        "Minimum fit score",
        1, 9, 6,
        help="Only displays jobs rated at or above this score (1–10). Scores of 9–10 are highlighted as TOP MATCH."
    )

    st.divider()
    st.markdown(
        "**Built by Sebastian Di Giuseppe, PMP®**\n\n"
        "[LinkedIn](https://www.linkedin.com/in/sebadigiuseppe/) · "
        "[✉️ Send me a message](mailto:scanevaro87@gmail.com?subject=AI%20Opportunity%20Triage%20App)\n\n"
        "`scanevaro87@gmail.com`"
    )

# ==================== PANEL COLAPSABLE DE PERFIL ====================
with st.expander(
    "📝 Your Profile, Resume Upload & Search Filters (click to expand / collapse)",
    expanded=not st.session_state["search_done"],
):
    c_up, c_ex = st.columns([2, 1])
    with c_up:
        archivo_cv = st.file_uploader(
            "Optional: Upload your Resume / Profile (.pdf, .txt, .md) to auto-fill below",
            type=["pdf", "txt", "md"],
        )
    with c_ex:
        st.write("")
        st.write("")
        if st.button("✨ Load Sample Example", use_container_width=True):
            st.session_state["keywords_input"] = EJEMPLO_KEYWORDS
            st.session_state["perfil_input"] = EJEMPLO_PERFIL
            st.rerun()

    if archivo_cv is not None:
        b1, b2 = st.columns(2)
        with b1:
            if st.button("🤖 Extract & Auto-Fill with Gemini AI", use_container_width=True):
                if not api_key.strip():
                    st.warning("Enter your Gemini API Key in the left sidebar first (or click 'Load Raw Text').")
                else:
                    with st.spinner("Reading file and structuring profile..."):
                        try:
                            raw_txt = extraer_texto_archivo(archivo_cv)
                            if not raw_txt.strip():
                                st.warning("No selectable text found in PDF (it may be an image scan). Please paste text manually.")
                            else:
                                client_tmp = genai.Client(api_key=api_key.strip(), http_options=types.HttpOptions(timeout=30_000))
                                parsed = extraer_perfil_con_ia(client_tmp, raw_txt)
                                st.session_state["keywords_input"] = parsed.get("keywords", "")
                                st.session_state["perfil_input"] = parsed.get("profile_summary", raw_txt[:3000])
                                st.success("Profile and keywords extracted! Review below and run your search.")
                                st.rerun()
                        except Exception as e:
                            st.error(f"Could not process file: {e}")
        with b2:
            if st.button("📄 Load Raw Text from File (No AI)", use_container_width=True):
                try:
                    raw_txt = extraer_texto_archivo(archivo_cv)
                    if not raw_txt.strip():
                        st.warning("No selectable text found in this PDF.")
                    else:
                        st.session_state["perfil_input"] = raw_txt[:4000]
                        st.rerun()
                except Exception as e:
                    st.error(f"Error reading file: {e}")

    col1, col2 = st.columns(2)
    with col1:
        keywords_str = st.text_input(
            "Target Job Title Keywords (comma-separated)",
            key="keywords_input",
            placeholder="e.g., software developer, ai engineer, marketing manager, product manager",
        )
    with col2:
        excl_loc_str = st.text_input(
            "Exclude Locations / Terms (comma-separated)",
            key="excl_loc_input",
            placeholder="e.g., us only, uk only, onsite, hybrid",
        )

    perfil_txt = st.text_area(
        "Your Profile, Experience, Languages & Wishes / Hard Rules",
        key="perfil_input",
        height=180,
        placeholder="Example:\n- 5+ years as a Full-Stack Developer / Marketing Manager / AI Engineer\n- Fluent English & Spanish\n- Must be 100% remote compatible with LATAM / EST\n- Reject roles requiring US work authorization or relocation",
    )

    buscar_click = st.button("🚀 Search & Evaluate Opportunities", type="primary")

# ==================== EJECUCIÓN DE BÚSQUEDA ====================
if buscar_click:
    if not api_key.strip():
        st.error("Please enter your free Gemini API Key in the left sidebar first.")
    elif not perfil_txt.strip():
        st.warning("Please enter your profile/preferences (or upload a resume / load the sample example) first.")
    else:
        keywords = [k.strip().lower() for k in keywords_str.split(",") if k.strip()]
        excl_loc = [e.strip().lower() for e in excl_loc_str.split(",") if e.strip()]

        todas = []
        with st.status("Collecting live remote listings...", expanded=True) as status:
            if usar_remotive:
                st.write("Fetching Remotive...")
                todas += obtener_remotive(keywords, excl_loc)
            if usar_himalayas:
                st.write("Fetching Himalayas...")
                todas += obtener_himalayas(keywords, excl_loc)
            if usar_jobicy:
                st.write("Fetching Jobicy...")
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
                st.write("Fetching RSS feeds...")
                todas += obtener_rss(feeds, keywords, excl_loc)
            if usar_indeed:
                st.write("Fetching Indeed...")
                todas += obtener_indeed(keywords, excl_loc)

            unicas = []
            vistas = set()
            for o in todas:
                if o["url"] and o["url"] not in vistas:
                    vistas.add(o["url"])
                    unicas.append(o)
            status.update(label=f"Found {len(unicas)} unique listings!", state="complete")

        a_evaluar = unicas[:max_ofertas]
        if not a_evaluar:
            st.session_state["resultados"] = []
            st.session_state["search_done"] = True
            st.rerun()
        else:
            client = genai.Client(api_key=api_key.strip(), http_options=types.HttpOptions(timeout=30_000))
            aprobadas = []
            tam_lote = 3
            total_lotes = (len(a_evaluar) + tam_lote - 1) // tam_lote
            barra = st.progress(0, text="Evaluating batches with Gemini AI...")

            for n, i in enumerate(range(0, len(a_evaluar), tam_lote), start=1):
                lote_o = a_evaluar[i:i+tam_lote]
                lote_p = [
                    {"index": idx, "titulo": o["titulo"], "empresa": o["empresa"], "ubicacion": o["ubicacion"], "descripcion": o["descripcion"]}
                    for idx, o in enumerate(lote_o)
                ]
                try:
                    evals, modelo_usado = evaluar_lote(client, perfil_txt, lote_p)
                    for ev in evals:
                        idx_real = int(ev["index"])
                        if 0 <= idx_real < len(lote_o) and int(ev.get("puntaje", 0)) >= puntaje_min:
                            aprobadas.append({"oferta": lote_o[idx_real], "eval": ev})
                    barra.progress(n / total_lotes, text=f"Batch {n}/{total_lotes} complete ({modelo_usado}) · Matches: {len(aprobadas)}")
                except Exception as e:
                    barra.progress(n / total_lotes, text=f"Batch {n}/{total_lotes} skipped: {str(e)[:60]}")
                time.sleep(1.2)

            aprobadas.sort(key=lambda x: int(x["eval"].get("puntaje", 0)), reverse=True)
            st.session_state["resultados"] = aprobadas
            st.session_state["html_report"] = construir_html(aprobadas)
            st.session_state["search_done"] = True
            st.rerun()

# ==================== RESULTADOS ====================
if "resultados" in st.session_state:
    res = st.session_state["resultados"]
    top_count = sum(1 for item in res if int(item["eval"].get("puntaje", 0)) >= 9)
    sub = f"Top Matches (9-10): {top_count} · Total Matches: {len(res)}" if top_count else f"Total Matches: {len(res)}"
    st.subheader(f"Results — {sub}")

    if not res:
        st.info("No listings matched your filters and score threshold. Expand the top bar above to adjust keywords or lower the minimum score.")
    else:
        st.download_button(
            "⬇️ Download HTML Briefing",
            data=st.session_state["html_report"],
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
                    st.success(f"⭐ TOP MATCH ({p}/10) — Exceptional alignment with your core profile and constraints.")
                    st.markdown(f"### ⭐ TOP MATCH · [{p}/10] {o['titulo']}")
                else:
                    st.markdown(f"### [{p}/10] {o['titulo']}")

                st.markdown(
                    f"**Company:** {o['empresa']} · "
                    f"**Source:** [{src}]({src_url}) · "
                    f"**Location:** {o['ubicacion']} · "
                    f"**Track:** {a_texto(e.get('enfoque'))}"
                )
                st.write(f"**Fit Analysis:** {a_texto(e.get('motivo'))}")
                st.write(f"**Key Talking Points:** {a_texto(e.get('destacar'))}")
                st.link_button("Open Job Listing →", o["url"])