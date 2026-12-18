import re
import json
import time
import html
import requests
import feedparser
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="AI Opportunity Triage", page_icon="🎯", layout="wide")

MODELOS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen"]
PAISES_CERRADOS = {
    "usa", "united states", "us", "uk", "united kingdom", "canada",
    "europe", "germany", "france", "australia", "netherlands", "spain"
}

PERFIL_BASE_EJEMPLO = """Role & Background:
Senior Technical Delivery Manager / Technical Customer Success & Implementation Leader (10+ years remote for US companies).
Fluent English and Spanish (no French, German, or Portuguese).
Experience in enterprise SaaS, release governance, SLA optimization, and C-level executive reporting.

Preferences & Hard Rules:
1. Must be 100% remote and eligible from Latin America / Argentina / Worldwide / Americas time zones.
2. Reject (score <= 2) if US work authorization, physical relocation, or a 3rd language is mandatory.
3. Reject (score <= 2) if a university degree is strictly mandatory with no equivalent-experience path.
4. Prioritize (score 7-10) Delivery Manager, Operations Manager, Implementation, Onboarding, Technical Account Management, or Customer Success roles.
"""

def limpiar_html(texto):
    texto = re.sub(r"<[^>]+>", " ", texto or "")
    return re.sub(r"\s+", " ", html.unescape(texto)).strip()

def prefiltrar(titulo, ubicacion, keywords, excl_loc):
    t = titulo.lower()
    u = (ubicacion or "").strip().lower()
    if any(bad in u for bad in excl_loc) or u in PAISES_CERRADOS:
        return False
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
                    "descripcion": limpiar_html(job.get("description", ""))[:1300]
                })
    except Exception as e:
        st.warning(f"Remotive aviso: {e}")
    return ofertas

def obtener_himalayas(keywords, excl_loc):
    ofertas = []
    queries = ["customer success", "implementation", "delivery manager", "operations manager"]
    permitidos = {"argentina", "latin america", "latam", "south america", "americas", "worldwide", "anywhere"}
    for q in queries:
        try:
            r = requests.get(f"https://himalayas.app/jobs/api/search?q={q}&limit=20", timeout=20)
            r.raise_for_status()
            for job in r.json().get("jobs", []):
                titulo = job.get("title", "")
                locs = job.get("locationRestrictions") or []
                loc_str = ", ".join(locs) if locs else "Worldwide"
                if locs and not any(p in loc_str.lower() for p in permitidos):
                    continue
                if prefiltrar(titulo, loc_str, keywords, excl_loc):
                    ofertas.append({
                        "fuente": "Himalayas",
                        "titulo": titulo,
                        "empresa": job.get("companyName", ""),
                        "ubicacion": loc_str,
                        "url": job.get("guid") or job.get("applicationLink", ""),
                        "descripcion": limpiar_html(job.get("description") or job.get("excerpt", ""))[:1300]
                    })
            time.sleep(0.5)
        except Exception as e:
            st.warning(f"Himalayas ({q}) aviso: {e}")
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
                    "descripcion": limpiar_html(job.get("jobDescription", ""))[:1300]
                })
    except Exception as e:
        st.warning(f"Jobicy aviso: {e}")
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
                        "ubicacion": "Remote (check eligibility)",
                        "url": entry.get("link", ""),
                        "descripcion": limpiar_html(entry.get("summary", ""))[:1300]
                    })
        except Exception as e:
            st.warning(f"RSS {nombre} aviso: {e}")
    return ofertas

def obtener_indeed(keywords, excl_loc):
    ofertas = []
    try:
        from jobspy import scrape_jobs
    except ImportError:
        st.info("Indeed skipped: `python-jobspy` is intended for local runs.")
        return []
    for term in ["Customer Success Manager remote", "Delivery Manager remote", "Implementation Manager remote"]:
        try:
            df = scrape_jobs(
                site_name=["indeed"],
                search_term=term,
                location="Argentina",
                results_wanted=8,
                hours_old=168,
                country_indeed="Argentina"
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
                        "descripcion": limpiar_html(str(row.get("description", "")))[:1300]
                    })
        except Exception as e:
            st.warning(f"Indeed ({term}) aviso: {e}")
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
    "enfoque": "Delivery / Operations" ,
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

def a_texto(val):
    if isinstance(val, list):
        return " · ".join(str(x) for x in val)
    return str(val or "")

def construir_html(resultados):
    cards = ""
    for item in resultados:
        o, e = item["oferta"], item["eval"]
        p = int(e.get("puntaje", 0))
        color = "#166534" if p >= 8 else "#1e40af"
        cards += f"""
        <div style="border:1px solid #d1d5db;border-left:5px solid {color};padding:14px;margin-bottom:14px;border-radius:6px;font-family:Arial,sans-serif;">
          <h3 style="margin:0;">[{p}/10] {html.escape(a_texto(o['titulo']))}</h3>
          <p style="margin:6px 0;color:#374151;"><strong>Company:</strong> {html.escape(a_texto(o['empresa']))} · <strong>Source:</strong> {html.escape(a_texto(o['fuente']))} · <strong>Location:</strong> {html.escape(a_texto(o['ubicacion']))} · <strong>Track:</strong> {html.escape(a_texto(e.get('enfoque')))}</p>
          <p style="margin:6px 0;"><strong>Analysis:</strong> {html.escape(a_texto(e.get('motivo')))}</p>
          <p style="margin:6px 0;"><strong>Highlights:</strong> {html.escape(a_texto(e.get('destacar')))}</p>
          <a href="{html.escape(a_texto(o['url']))}" target="_blank">Open Job Listing &rarr;</a>
        </div>"""
    return f"<html><body style='max-width:850px;margin:24px auto;padding:0 16px;'><h2>AI Filtered Opportunities</h2>{cards}</body></html>"

# ==================== INTERFAZ ====================
st.title("🎯 AI Remote Opportunity Triage")
st.caption("Bring Your Own Gemini API Key · Aggregates global remote job boards and scores them against your exact profile & constraints.")

with st.sidebar:
    st.header("Setup")
    api_key = st.text_input("Gemini API Key (Free)", type="password", placeholder="Paste your AQ.Ab... or AIza... key")
    with st.expander("How to get a free Gemini Key (1 min)"):
        st.markdown(
            "1. Open [Google AI Studio](https://aistudio.google.com/apikey) and sign in with Google.\n"
            "2. Accept the Terms of Service.\n"
            "3. Click **+ Create API key** → choose **Create API key in new project**.\n"
            "4. Paste it above. *Your key stays in your active browser session only and is never stored.*"
        )

    st.subheader("Sources")
    usar_remotive = st.checkbox("Remotive (Global)", value=True)
    usar_himalayas = st.checkbox("Himalayas (Global / LATAM)", value=True)
    usar_jobicy = st.checkbox("Jobicy (Global)", value=True)
    usar_wwr = st.checkbox("We Work Remotely (RSS)", value=True)
    usar_rjlat = st.checkbox("RemoteJobs.lat (LATAM USD)", value=True)
    usar_indeed = st.checkbox("Indeed Argentina (Local runs only)", value=False)

    max_ofertas = st.slider("Max listings to score per run", 9, 45, 21, step=3)
    puntaje_min = st.slider("Minimum fit score", 1, 9, 6)

col1, col2 = st.columns(2)
with col1:
    keywords_str = st.text_input(
        "Target Job Title Keywords (comma-separated)",
        value="project manager, delivery manager, program manager, operations, implementation, onboarding, customer success, account manager, product ops"
    )
with col2:
    excl_loc_str = st.text_input(
        "Exclude Locations / Terms (comma-separated)",
        value="us only, usa only, united states only, uk only, canada only, eu only, onsite, hybrid"
    )

perfil_txt = st.text_area("Your Profile, Skills & Hard Rules (Wishes)", value=PERFIL_BASE_EJEMPLO, height=185)

if st.button("🚀 Search & Evaluate Opportunities", type="primary"):
    if not api_key.strip():
        st.error("Please enter your free Gemini API Key in the left sidebar first.")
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
            status.update(label=f"Found {len(unicas)} unique matching titles!", state="complete")

        a_evaluar = unicas[:max_ofertas]
        if not a_evaluar:
            st.info("No listings matched your title/location pre-filter. Try broadening keywords.")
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

if "resultados" in st.session_state:
    res = st.session_state["resultados"]
    st.subheader(f"Top Matches ({len(res)})")
    if not res:
        st.info("No listings met your minimum score threshold. Try lowering the minimum score slider.")
    else:
        st.download_button(
            "⬇️ Download HTML Briefing",
            data=st.session_state["html_report"],
            file_name="oportunidades_hoy.html",
            mime="text/html"
        )
        for item in res:
            o, e = item["oferta"], item["eval"]
            p = int(e.get("puntaje", 0))
            with st.container(border=True):
                st.markdown(f"### [{p}/10] {o['titulo']}")
                st.caption(f"**Company:** {o['empresa']} | **Source:** {o['fuente']} | **Location:** {o['ubicacion']} | **Track:** {a_texto(e.get('enfoque'))}")
                st.write(f"**Fit Analysis:** {a_texto(e.get('motivo'))}")
                st.write(f"**Key Talking Points:** {a_texto(e.get('destacar'))}")
                st.link_button("Open Job Listing →", o["url"])