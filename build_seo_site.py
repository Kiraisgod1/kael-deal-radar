import html
import json
import os
import sqlite3
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT, "data", "radar_state.db")
DOCS_DIR = os.path.join(ROOT, "docs")
SITE_URL = "https://kiraisgod1.github.io/kael-deal-radar"


def load_recent_items(limit: int = 36) -> list[dict]:
    if not os.path.exists(DB_PATH):
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT source, title, url, score, category, payload_json, created_at FROM seen_items ORDER BY created_at DESC, score DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    items = []
    for r in rows:
        payload = {}
        try:
            payload = json.loads(r["payload_json"] or "{}")
        except Exception:
            pass
        items.append({
            "source": r["source"],
            "title": r["title"],
            "url": r["url"],
            "score": r["score"],
            "category": r["category"] or "AI & Tech",
            "comp": payload.get("compensation_or_deal", "Remote / Verified"),
            "ai_note": payload.get("ai_note", ""),
            "created_at": r["created_at"],
        })
    return items


def build() -> None:
    os.makedirs(DOCS_DIR, exist_ok=True)
    items = load_recent_items(40)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    today_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    jsonld_elements = []
    cards_html = []
    rss_items = []
    for idx, it in enumerate(items, start=1):
        t = html.escape(it["title"])
        u = html.escape(it["url"])
        cat = html.escape(it["category"])
        src = html.escape(it["source"])
        comp = html.escape(str(it["comp"]))
        note = html.escape(it["ai_note"] or "Evaluado por Kael Deal Radar cada 15 min.")

        jsonld_elements.append({
            "@type": "ListItem",
            "position": idx,
            "name": it["title"][:140],
            "url": it["url"],
        })

        cards_html.append(f"""
        <article class="card" data-cat="{cat.lower()}">
          <div class="card-top">
            <span class="pill">{cat}</span>
            <span class="score">Score {it['score']}/100</span>
          </div>
          <h3>{t}</h3>
          <div class="price">{comp}</div>
          <details>
            <summary>Ver análisis IA y fuente ({src})</summary>
            <p class="note">{note}</p>
            <p class="meta">Indexado: {html.escape(it['created_at'][:16])}</p>
          </details>
          <div class="card-actions">
            <a class="btn-cta" href="{u}" target="_blank" rel="noopener noreferrer">Abrir Oportunidad</a>
            <a class="btn-vip" href="https://t.me/kael_alpha_radar_bot" target="_blank" rel="noopener">VIP -30m</a>
          </div>
        </article>""")

        rss_items.append(
            f"<item><title>{t}</title><link>{u}</link><guid>{u}</guid>"
            f"<description>{cat} | {comp} | Score {it['score']}/100</description></item>"
        )

    schema_json = json.dumps({
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": "Kael Alpha Deal Radar — Remote AI Jobs ($80K+) & SaaS Deals",
        "url": f"{SITE_URL}/",
        "numberOfItems": len(jsonld_elements),
        "itemListElement": jsonld_elements[:20],
    }, ensure_ascii=False)

    html_doc = f"""<!DOCTYPE html>
<html lang="es" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Kael Alpha Deal Radar — Contratos Remotos AI ($80K+) &amp; Oportunidades B2B en Vivo</title>
  <meta name="description" content="Radar automático cada 15 minutos de contratos remotos AI/Tech ($80K+), chollos SaaS y señales B2B analizadas con IA. Recibe alertas 30 min antes en Telegram VIP." />
  <link rel="canonical" href="{SITE_URL}/" />
  <link rel="alternate" type="application/rss+xml" title="Kael Alpha Deal Radar RSS" href="{SITE_URL}/feed.xml" />
  <meta property="og:title" content="Kael Alpha Deal Radar — Contratos Remotos AI ($80K+)" />
  <meta property="og:description" content="Feed SEO vivo actualizado cada 15 min. Únete gratis a @kael_alpha_radar o activa alertas en tiempo real." />
  <meta property="og:type" content="website" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <script type="application/ld+json">{schema_json}</script>
  <style>
    :root {{
      --bg: #F6F1E7; --surface: #FFFDF8; --ink: #14201B; --muted: #52615A;
      --accent: #7A5A1E; --accent-soft: rgba(122, 90, 30, 0.12); --border: rgba(20, 32, 27, 0.12);
    }}
    [data-theme="dark"] {{
      --bg: #09100D; --surface: #121D18; --ink: #F2EDE0; --muted: #A9B5AE;
      --accent: #D9B76F; --accent-soft: rgba(217, 183, 111, 0.14); --border: rgba(242, 237, 224, 0.14);
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: 'Plus Jakarta Sans', system-ui, sans-serif; background: var(--bg); color: var(--ink); line-height: 1.55; transition: background .25s, color .25s; }}
    header {{ position: sticky; top: 0; z-index: 50; display: flex; align-items: center; justify-content: space-between; padding: 14px 20px; background: color-mix(in srgb, var(--surface) 88%, transparent); backdrop-filter: blur(10px); border-bottom: 1px solid var(--border); }}
    .brand {{ display: flex; align-items: center; gap: 10px; text-decoration: none; color: var(--ink); font-weight: 700; font-family: 'Fraunces', serif; font-size: 1.1rem; }}
    .mono {{ width: 34px; height: 34px; border-radius: 10px; background: var(--accent); color: #FFFDF8; display: grid; place-items: center; font-size: 0.95rem; letter-spacing: 0.5px; }}
    .menu-btn {{ border: 1px solid var(--border); background: var(--surface); color: var(--ink); width: 42px; height: 42px; border-radius: 12px; font-size: 1.25rem; cursor: pointer; }}
    .drawer {{ position: fixed; inset: 0 0 0 auto; width: min(320px, 86vw); background: var(--surface); border-left: 1px solid var(--border); padding: 24px; transform: translateX(100%); transition: transform .25s ease; z-index: 90; display: flex; flex-direction: column; gap: 14px; }}
    .drawer.open {{ transform: translateX(0); }}
    .drawer a, .drawer button {{ padding: 12px 14px; border-radius: 12px; border: 1px solid var(--border); background: transparent; color: var(--ink); text-decoration: none; font-weight: 600; text-align: left; cursor: pointer; font-size: 0.95rem; }}
    .drawer-close {{ align-self: flex-end; width: auto !important; }}
    .wrap {{ max-width: 1120px; margin: 0 auto; padding: 28px 18px 64px; }}
    .hero {{ background: var(--surface); border: 1px solid var(--border); border-radius: 26px; padding: 32px 24px; margin-bottom: 26px; box-shadow: 0 12px 36px rgba(20,32,27,0.05); }}
    .eyebrow {{ display: inline-block; padding: 5px 12px; border-radius: 999px; background: var(--accent-soft); color: var(--accent); font-size: 0.78rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; }}
    h1 {{ font-family: 'Fraunces', serif; font-size: clamp(1.75rem, 3.6vw, 2.7rem); line-height: 1.15; margin: 14px 0 10px; }}
    .sub {{ color: var(--muted); max-width: 700px; margin: 0 0 20px; }}
    .hero-ctas {{ display: flex; flex-wrap: wrap; gap: 12px; }}
    .cta-primary {{ background: var(--accent); color: #FFFDF8; padding: 12px 20px; border-radius: 999px; text-decoration: none; font-weight: 700; font-size: 0.92rem; }}
    .cta-sec {{ border: 1px solid var(--accent); color: var(--accent); padding: 12px 20px; border-radius: 999px; text-decoration: none; font-weight: 700; font-size: 0.92rem; }}
    .filters {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }}
    .flt {{ padding: 8px 14px; border-radius: 999px; border: 1px solid var(--border); background: var(--surface); color: var(--ink); cursor: pointer; font-weight: 600; font-size: 0.85rem; }}
    .flt.active {{ background: var(--ink); color: var(--bg); }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px; }}
    .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 22px; padding: 20px; display: flex; flex-direction: column; gap: 10px; }}
    .card-top {{ display: flex; justify-content: space-between; align-items: center; font-size: 0.8rem; }}
    .pill {{ background: var(--accent-soft); color: var(--accent); padding: 4px 10px; border-radius: 999px; font-weight: 700; }}
    .score {{ color: var(--muted); font-weight: 600; }}
    .card h3 {{ margin: 0; font-size: 1.03rem; line-height: 1.35; }}
    .price {{ font-weight: 700; color: var(--accent); font-size: 0.92rem; }}
    details summary {{ cursor: pointer; font-size: 0.85rem; font-weight: 600; color: var(--muted); }}
    details p {{ margin: 8px 0 0; font-size: 0.86rem; color: var(--muted); }}
    .card-actions {{ margin-top: auto; display: flex; gap: 8px; padding-top: 8px; }}
    .btn-cta {{ flex: 1; text-align: center; padding: 10px 12px; border-radius: 12px; background: var(--ink); color: var(--bg); text-decoration: none; font-weight: 700; font-size: 0.86rem; }}
    .btn-vip {{ padding: 10px 12px; border-radius: 12px; border: 1px solid var(--accent); color: var(--accent); text-decoration: none; font-weight: 700; font-size: 0.86rem; }}
    footer {{ text-align: center; padding: 30px 18px; color: var(--muted); font-size: 0.85rem; border-top: 1px solid var(--border); }}
  </style>
</head>
<body>
  <header>
    <a class="brand" href="#top"><span class="mono">KR</span> Kael Alpha Radar</a>
    <button class="menu-btn" aria-label="Abrir menú" onclick="document.getElementById('drawer').classList.add('open')">☰</button>
  </header>

  <nav id="drawer" class="drawer" aria-label="Menú principal">
    <button class="drawer-close" onclick="document.getElementById('drawer').classList.remove('open')">✕</button>
    <a href="https://t.me/kael_alpha_radar" target="_blank" rel="noopener">📡 Canal Público Telegram</a>
    <a href="https://t.me/kael_alpha_radar_bot" target="_blank" rel="noopener">⚡ Activar VIP en Tiempo Real</a>
    <a href="https://paypal.me/davidubai/19" target="_blank" rel="noopener">💳 PayPal VIP ($19/mes)</a>
    <a href="{SITE_URL}/feed.xml" target="_blank" rel="noopener">📰 Feed RSS</a>
    <button onclick="const h=document.documentElement;h.dataset.theme=h.dataset.theme==='dark'?'light':'dark';">🌓 Cambiar Tema Claro/Oscuro</button>
  </nav>

  <main class="wrap" id="top">
    <section class="hero">
      <span class="eyebrow">Actualizado: {now_iso} · {len(items)} oportunidades indexadas</span>
      <h1>Contratos Remotos AI/Tech ($80K+) y Oportunidades B2B</h1>
      <p class="sub">Este archivo público SEO se actualiza automáticamente con retraso de cortesía. Si quieres recibir cada oferta <strong>30 minutos antes en tiempo real</strong> evaluada con Groq AI, entra al radar VIP.</p>
      <div class="hero-ctas">
        <a class="cta-primary" href="https://t.me/kael_alpha_radar_bot" target="_blank" rel="noopener">⚡ Activar VIP Tiempo Real ($19/mes)</a>
        <a class="cta-sec" href="https://t.me/kael_alpha_radar" target="_blank" rel="noopener">📡 Unirme Gratis en Telegram</a>
      </div>
    </section>

    <div class="filters">
      <button class="flt active" onclick="filterCards('all', this)">Todas</button>
      <button class="flt" onclick="filterCards('remote', this)">Remote AI/Tech</button>
      <button class="flt" onclick="filterCards('saas', this)">SaaS &amp; Deals</button>
      <button class="flt" onclick="filterCards('b2b', this)">Señales B2B</button>
    </div>

    <section class="grid">
      {"".join(cards_html)}
    </section>
  </main>

  <footer>
    <p>Desbloqueo automático 24/7 vía USDT TRC20 (<code>/paid TXID</code> en @kael_alpha_radar_bot) o PayPal · <strong>Developed by Tecnoemprende</strong></p>
  </footer>

  <script>
    function filterCards(term, btn) {{
      document.querySelectorAll('.flt').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('.card').forEach(c => {{
        c.style.display = (term === 'all' || c.dataset.cat.includes(term)) ? 'flex' : 'none';
      }});
    }}
  </script>
  <script>
    window.SPY_SITE_ID = "kael-deal-radar";
    window.SPY_SITE_NAME = "Kael Alpha Deal Radar";
    window.SPY_SITE_CATEGORY = "saas";
  </script>
  <script src="spy-tracker.js"></script>
</body>
</html>
"""

    with open(os.path.join(DOCS_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_doc)

    sitemap = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>{SITE_URL}/</loc><lastmod>{today_date}</lastmod><changefreq>hourly</changefreq><priority>1.0</priority></url>
  <url><loc>{SITE_URL}/feed.xml</loc><lastmod>{today_date}</lastmod><changefreq>hourly</changefreq><priority>0.8</priority></url>
</urlset>
"""
    with open(os.path.join(DOCS_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(sitemap)

    with open(os.path.join(DOCS_DIR, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")

    rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>Kael Alpha Deal Radar</title>
  <link>{SITE_URL}/</link>
  <description>Remote AI/Tech contracts ($80K+) and SaaS deals scored every 15 minutes.</description>
  {"".join(rss_items[:25])}
</channel></rss>
"""
    with open(os.path.join(DOCS_DIR, "feed.xml"), "w", encoding="utf-8") as f:
        f.write(rss_xml)

    print(f"SEO_SITE_BUILT: {len(items)} items -> {DOCS_DIR}")


if __name__ == "__main__":
    build()
