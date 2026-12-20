import streamlit as st
import asyncio
import json
import logging
import os
import glob
import shutil
import subprocess
import urllib.parse
import re
from urllib.parse import urlparse
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError, Error as PlaywrightError
from pypdf import PdfReader

# Safely import playwright-stealth
try:
    from playwright_stealth import Stealth
    HAS_STEALTH_CLASS = True
except ImportError:
    try:
        from playwright_stealth import stealth_async
        HAS_STEALTH_CLASS = False
    except ImportError:
        HAS_STEALTH_CLASS = None

# ============================================================
# CONFIGURATION
# ============================================================
st.set_page_config(
    page_title="Username Extractors",
    page_icon="📋",
    layout="wide"
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# ============================================================
# SHARED HELPER FUNCTIONS
# ============================================================
GITHUB_PAGES_URL = "https://bestman1x.github.io/Vgen/"

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Usernames — Copy List</title>
<style>
  :root {
    --bg: #0f1117; --card: #171a23; --card-hover: #1e2230; --text: #e6e9ef;
    --muted: #8b93a7; --accent: #4f8cff; --accent-glow: rgba(79, 140, 255, 0.35);
    --copied-bg: #22c55e; --copied-text: #04210f; --border: #262b39;
    --streak: #f59e0b; --streak-glow: rgba(245, 158, 11, 0.35);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background: var(--bg); color: var(--text); padding: 24px; line-height: 1.4;
  }
  header { max-width: 1100px; margin: 0 auto 16px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
  h1 { font-size: 1.4rem; margin: 0; font-weight: 700; letter-spacing: -0.01em; }
  .stats { color: var(--muted); font-size: 0.9rem; }
  .streak-bar {
    max-width: 1100px; margin: 0 auto 16px; display: flex; align-items: center; gap: 12px;
    padding: 12px 16px; background: var(--card); border: 1px solid var(--border); border-radius: 12px; font-size: 0.92rem;
  }
  .streak-bar .label { color: var(--muted); font-weight: 600; text-transform: uppercase; font-size: 0.72rem; letter-spacing: 0.06em; }
  .streak-bar .value { font-size: 1.4rem; font-weight: 800; color: var(--streak); min-width: 2ch; text-align: center; text-shadow: 0 0 12px var(--streak-glow); transition: transform 0.15s; }
  .streak-bar .value.bump { transform: scale(1.25); }
  .streak-bar .value.broken { color: var(--muted); text-shadow: none; }
  .streak-bar .sub { color: var(--muted); font-size: 0.82rem; margin-left: auto; }
  .toolbar { max-width: 1100px; margin: 0 auto 20px; display: flex; gap: 10px; flex-wrap: wrap; }
  .toolbar input { flex: 1 1 240px; padding: 10px 14px; border-radius: 10px; border: 1px solid var(--border); background: var(--card); color: var(--text); font-size: 0.95rem; outline: none; transition: border-color 0.15s; }
  .toolbar input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-glow); }
  .toolbar button { padding: 10px 16px; border-radius: 10px; border: 1px solid var(--border); background: var(--card); color: var(--text); font-size: 0.9rem; cursor: pointer; transition: background 0.15s, border-color 0.15s; }
  .toolbar button:hover { background: var(--card-hover); border-color: var(--accent); }
  .grid { max-width: 1100px; margin: 0 auto; display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; }
  .user-card { display: flex; align-items: center; gap: 10px; background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 8px 10px; transition: background 0.15s, border-color 0.15s; }
  .user-card:hover { background: var(--card-hover); }
  .user-card .sn { flex: 0 0 auto; min-width: 34px; height: 26px; display: inline-flex; align-items: center; justify-content: center; padding: 0 8px; border-radius: 7px; background: rgba(79, 140, 255, 0.1); border: 1px solid rgba(79, 140, 255, 0.25); color: var(--accent); font-size: 0.72rem; font-weight: 700; font-variant-numeric: tabular-nums; }
  .user-card .name { font-size: 0.92rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; padding: 4px 8px; border-radius: 7px; transition: background 0.2s, color 0.2s, box-shadow 0.2s; }
  .user-card .name.copied-name { background: var(--copied-bg); color: var(--copied-text); font-weight: 700; box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.35); animation: textPulse 0.6s ease-out; }
  @keyframes textPulse { 0% { box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.6); } 100% { box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.35); } }
  .user-card .copy-btn { flex: 0 0 auto; border: 1px solid var(--border); background: transparent; color: var(--muted); border-radius: 8px; padding: 6px 10px; font-size: 0.78rem; font-weight: 600; cursor: pointer; transition: all 0.15s; }
  .user-card .copy-btn:hover { color: var(--text); border-color: var(--accent); background: rgba(79, 140, 255, 0.08); }
  .toast { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%) translateY(80px); background: var(--card); border: 1px solid var(--copied-bg); color: var(--text); padding: 10px 18px; border-radius: 10px; font-size: 0.9rem; opacity: 0; transition: transform 0.25s, opacity 0.25s; pointer-events: none; z-index: 100; box-shadow: 0 8px 24px rgba(0,0,0,0.4); }
  .toast.show { transform: translateX(-50%) translateY(0); opacity: 1; }
  @media (max-width: 520px) { body { padding: 14px; } .grid { grid-template-columns: 1fr; } .streak-bar { flex-wrap: wrap; } }
</style>
</head>
<body>

<header>
  <h1>📋 Usernames</h1>
  <div class="stats"><span id="count">0</span> usernames · <span id="shown">0</span> shown</div>
</header>

<div class="streak-bar">
  <span class="label">🔥 Streak in a row</span>
  <span class="value" id="streakValue">0</span>
  <span class="sub" id="streakSub">Copy a username to start a streak</span>
</div>

<div class="toolbar">
  <input id="search" type="text" placeholder="Search usernames…" autocomplete="off" />
  <button id="clear-highlight">Clear highlight &amp; streak</button>
</div>

<div class="grid" id="grid"></div>
<div class="toast" id="toast">Copied!</div>

<script>
  const EMBEDDED_USERNAMES = __EMBEDDED_USERNAMES__;

  function getUsernames() {
    const hash = window.location.hash;
    if (hash && hash.startsWith("#data=")) {
      try {
        const encoded = hash.replace("#data=", "");
        return JSON.parse(decodeURIComponent(encoded));
      } catch (e) {
        console.error("Failed to parse URL data");
      }
    }
    return Array.isArray(EMBEDDED_USERNAMES) ? EMBEDDED_USERNAMES : [];
  }

  const usernames = getUsernames();
  const KEY_LAST = "lastCopiedUsername_v3";
  const KEY_STREAK = "copyStreak_v3";

  const grid = document.getElementById("grid");
  const searchInput = document.getElementById("search");
  const toast = document.getElementById("toast");
  const countEl = document.getElementById("count");
  const shownEl = document.getElementById("shown");
  const clearBtn = document.getElementById("clear-highlight");
  const streakValEl = document.getElementById("streakValue");
  const streakSubEl = document.getElementById("streakSub");

  let lastCopiedName = null;
  let streak = 0;
  let toastTimer = null;

  function render(filter = "") {
    const q = filter.trim().toLowerCase();
    const fragment = document.createDocumentFragment();
    let shown = 0;

    usernames.forEach((name, index) => {
      if (q && !name.toLowerCase().includes(q)) return;

      const card = document.createElement("div");
      card.className = "user-card";
      card.dataset.index = index;
      card.dataset.name = name;

      const sn = document.createElement("span");
      sn.className = "sn";
      sn.textContent = index + 1;

      const span = document.createElement("span");
      span.className = "name";
      span.textContent = name;
      span.title = name;

      const btn = document.createElement("button");
      btn.className = "copy-btn";
      btn.textContent = "Copy";
      btn.addEventListener("click", () => copyUsername(index, name, span, btn));

      card.appendChild(sn);
      card.appendChild(span);
      card.appendChild(btn);
      fragment.appendChild(card);
      shown++;
    });

    grid.replaceChildren(fragment);
    shownEl.textContent = shown;

    if (lastCopiedName !== null) {
      const card = Array.from(grid.querySelectorAll(".user-card")).find(el => el.dataset.name === lastCopiedName);
      if (card) {
        const nameSpan = card.querySelector(".name");
        if (nameSpan) nameSpan.classList.add("copied-name");
      }
    }
  }

  async function copyUsername(index, name, nameSpan, btn) {
    let ok = false;
    if (navigator.clipboard && window.isSecureContext) {
      try { await navigator.clipboard.writeText(name); ok = true; } catch (e) { console.warn(e); }
    }
    
    if (!ok) {
      let ta = null;
      try {
        ta = document.createElement("textarea");
        ta.value = name;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.top = "-9999px";
        document.body.appendChild(ta);
        ta.select();
        ta.setSelectionRange(0, ta.value.length);
        ok = document.execCommand("copy");
      } catch (e) { ok = false; }
      finally { if (ta && ta.parentNode) ta.parentNode.removeChild(ta); }
    }

    if (!ok) {
      showToast("Copy failed — long-press or right-click to copy");
      return;
    }

    const isSameAsLast = name === lastCopiedName;
    if (isSameAsLast) {
      streak = 1;
      streakValEl.classList.add("broken");
      setTimeout(() => streakValEl.classList.remove("broken"), 500);
    } else {
      streak = (streak || 0) + 1;
      streakValEl.classList.remove("broken");
    }

    streakValEl.textContent = streak;
    streakValEl.classList.remove("bump");
    void streakValEl.offsetWidth;
    streakValEl.classList.add("bump");

    streakSubEl.textContent = streak === 1 ? "1 copy — keep going!" : `${streak} unique copies in a row 🔥`;

    lastCopiedName = name;
    try {
      localStorage.setItem(KEY_LAST, name);
      localStorage.setItem(KEY_STREAK, String(streak));
    } catch (e) { console.warn(e); }

    grid.querySelectorAll(".name.copied-name").forEach(el => el.classList.remove("copied-name"));
    nameSpan.classList.add("copied-name");

    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = "Copy"; }, 1200);
    showToast(`Copied: ${name} · streak ${streak}`);
  }

  function showToast(msg) {
    toast.textContent = msg;
    toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 1800);
  }

  function restoreAndScroll() {
    let saved = null;
    let savedStreak = 0;
    try {
      saved = localStorage.getItem(KEY_LAST);
      savedStreak = parseInt(localStorage.getItem(KEY_STREAK) || "0", 10) || 0;
    } catch (e) { console.warn(e); }

    streak = savedStreak;
    streakValEl.textContent = streak;
    streakSubEl.textContent = streak === 0 ? "Copy a username to start a streak" : `${streak} unique cop${streak === 1 ? "y" : "ies"} in a row 🔥`;

    if (!saved || !usernames.includes(saved)) return;
    lastCopiedName = saved;

    requestAnimationFrame(() => {
      const card = Array.from(grid.querySelectorAll(".user-card")).find(el => el.dataset.name === saved);
      if (!card) return;
      const nameSpan = card.querySelector(".name");
      if (nameSpan) nameSpan.classList.add("copied-name");
      card.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  }

  searchInput.addEventListener("input", (e) => render(e.target.value));

  clearBtn.addEventListener("click", () => {
    try {
      localStorage.removeItem(KEY_LAST);
      localStorage.removeItem(KEY_STREAK);
    } catch (e) { console.warn(e); }
    
    lastCopiedName = null;
    streak = 0;
    streakValEl.textContent = "0";
    streakValEl.classList.add("broken");
    streakSubEl.textContent = "Copy a username to start a streak";
    grid.querySelectorAll(".name.copied-name").forEach(el => el.classList.remove("copied-name"));
    showToast("Highlight & streak cleared");
  });

  countEl.textContent = usernames.length;
  render();
  window.addEventListener("load", restoreAndScroll);
  if (document.readyState === "complete") restoreAndScroll();
</script>
</body>
</html>
"""

def generate_dashboard_link(usernames):
    json_str = json.dumps(usernames, ensure_ascii=False)
    encoded_data = urllib.parse.quote(json_str)
    return f"{GITHUB_PAGES_URL}#data={encoded_data}"

def generate_downloadable_html(usernames):
    safe_json = json.dumps(usernames, ensure_ascii=False).replace("</", "<\\/")
    return HTML_TEMPLATE.replace("__EMBEDDED_USERNAMES__", safe_json)

def show_dashboard_button(usernames):
    if not usernames:
        return
        
    final_url = generate_dashboard_link(usernames)
    downloadable_html = generate_downloadable_html(usernames)

    st.success(f"Found {len(usernames)} unique usernames.")
    st.info("🎉 Your custom copy-list is ready! Open it online or download it to your phone.")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown(
            f"""
            <a href="{final_url}" target="_blank" style="
                display: inline-block;
                padding: 12px 24px;
                background-color: #4f8cff;
                color: white;
                text-decoration: none;
                border-radius: 8px;
                font-weight: bold;
                font-size: 16px;
                margin-top: 10px;
                text-align: center;
                width: 100%;
            ">
                🚀 Open Username Dashboard
            </a>
            """, 
            unsafe_allow_html=True
        )
    with col2:
        st.download_button(
            label="📥 Download HTML File",
            data=downloadable_html,
            file_name="usernames.html",
            mime="text/html",
            use_container_width=True
        )

    st.caption("Note: The downloaded HTML file works offline on your phone — just open it in your browser and tap Copy.")

# ============================================================
# FIVERR PDF PARSING LOGIC
# ============================================================
BLACKLIST = {
    'yes', 'no', 'price', 'duration', 'helpful', 'ongoing',
    'collaboration', 'united', 'states', 'related', 'tags',
    'anime', 'logo', 'mascot', 'illustrations', 'design',
    'maker', 'projects', 'pro', 'level', 'reviews',
}

def is_username(token):
    if not token or not (3 <= len(token) <= 25):
        return False
    if not re.match(r'^[a-z][a-z0-9_]*$', token):
        return False
    if token in BLACKLIST:
        return False
    return True

def last_token(line):
    parts = line.strip().split()
    return parts[-1] if parts else ''

def parse_fiverr_text(text, skip_ongoing=True):
    lines = text.split('\n')
    usernames = []
    seen = set()

    def try_add(tok, line_text=""):
        if skip_ongoing and 'collaboration' in line_text.lower():
            return 
            
        if is_username(tok) and tok not in seen:
            seen.add(tok)
            usernames.append(tok)

    for i, line in enumerate(lines):
        if 'Ongoing collaboration' in line:
            for offset in (2, 1, 3): 
                j = i - offset
                if j >= 0:
                    tok = last_token(lines[j])
                    check_text = lines[j] + " " + line
                    if is_username(tok):
                        try_add(tok, check_text)
                        break

    for i, line in enumerate(lines):
        if 'Duration' in line:
            for j in range(i + 1, min(i + 3, len(lines))):
                tok = last_token(lines[j])
                try_add(tok, lines[j])

    return usernames

# ============================================================
# VGEN SCRAPER LOGIC
# ============================================================
def validate_vgen_url(url):
    try:
        parsed = urlparse(url.strip())
        if parsed.scheme not in ("http", "https"): return False
        if parsed.hostname not in ("vgen.co", "www.vgen.co"): return False
        if not parsed.path.strip("/"): return False
        return True
    except Exception:
        return False

def ensure_chromium():
    """
    Find or install a usable Chromium executable.
    Priority:
      1. System Chromium installed via packages.txt (/usr/bin/chromium*)
      2. Playwright cache (chromium-*/chrome-linux*/chrome)
      3. Run `playwright install chromium` at runtime
    """
    # 1. System chromium (installed via packages.txt)
    for sys_path in [
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
    ]:
        if os.path.exists(sys_path):
            logger.info(f"Using system Chromium: {sys_path}")
            return sys_path
    which_chrome = shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")
    if which_chrome:
        logger.info(f"Using Chromium from PATH: {which_chrome}")
        return which_chrome

    # 2. Playwright cache
    cache_patterns = [
        "/home/appuser/.cache/ms-playwright/chromium-*/chrome-linux64/chrome",
        "/home/appuser/.cache/ms-playwright/chromium-*/chrome-linux/chrome",
        os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome"),
        os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux/chrome"),
        "/root/.cache/ms-playwright/chromium-*/chrome-linux64/chrome",
        "/root/.cache/ms-playwright/chromium-*/chrome-linux/chrome",
    ]
    for pattern in cache_patterns:
        matches = glob.glob(pattern)
        if matches:
            logger.info(f"Using cached Playwright Chromium: {matches[0]}")
            return matches[0]

    # 3. Install via Playwright CLI at runtime
    logger.info("Chromium not found. Running playwright install chromium...")
    try:
        result = subprocess.run(
            ["python", "-m", "playwright", "install", "chromium"],
            capture_output=True,
            text=True,
            timeout=300
        )
        logger.info(f"playwright install returncode: {result.returncode}")
        if result.stdout:
            logger.info(f"stdout: {result.stdout[:1000]}")
        if result.stderr:
            logger.warning(f"stderr: {result.stderr[:1000]}")
    except Exception as e:
        logger.error(f"playwright install error: {e}")

    # 4. Re-check cache
    for pattern in cache_patterns:
        matches = glob.glob(pattern)
        if matches:
            logger.info(f"Using Chromium after install: {matches[0]}")
            return matches[0]

    # 5. Deep walk of cache directory
    for base in [os.path.expanduser("~/.cache/ms-playwright"), "/home/appuser/.cache/ms-playwright"]:
        if os.path.exists(base):
            for root, _, files in os.walk(base):
                for f in files:
                    if f == "chrome" and "chrome-linux" in root:
                        path = os.path.join(root, f)
                        logger.info(f"Found Chromium via walk: {path}")
                        return path

    logger.error("No Chromium executable found.")
    return None

async def run_vgen_scraper(url, start_pg, end_pg, status_text):
    browser = None
    all_usernames = []
    seen_usernames = set()

    try:
        status_text.info("Initializing browser...")
        executable_path = ensure_chromium()
        if not executable_path:
            status_text.error("Chromium could not be found or installed. Check app logs.")
            return None

        if HAS_STEALTH_CLASS:
            p_manager = Stealth().use_async(async_playwright())
        else:
            p_manager = async_playwright()

        async with p_manager as p:
            browser = await p.chromium.launch(
                headless=True,
                executable_path=executable_path,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--disable-software-rasterizer",
                    "--disable-extensions",
                    "--disable-background-networking",
                    "--no-first-run",
                    "--mute-audio"
                ]
            )
            context = await browser.new_context(
                user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/120.0.0.0 Safari/537.36"),
                viewport={"width": 1920, "height": 1080}
            )
            page = await context.new_page()
            page.set_default_timeout(15000)

            if HAS_STEALTH_CLASS is False:
                try:
                    from playwright_stealth import stealth_async
                    await stealth_async(page)
                except Exception:
                    pass

            status_text.info("Opening VGen profile...")
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)

            status_text.info("Looking for reviews...")
            review_button = page.locator("div.chipButton", has_text="reviews").first

            try:
                await review_button.wait_for(state="visible", timeout=15000)
            except PlaywrightTimeoutError:
                raise RuntimeError("Reviews button was not found.")

            await review_button.click()
            await asyncio.sleep(3)

            review_selector = "div[class*='Review__Container']"
            review_cards = page.locator(review_selector)

            try:
                await review_cards.first.wait_for(state="visible", timeout=15000)
            except PlaywrightTimeoutError:
                status_text.warning("No review cards were found.")
                return []

            current_page = 1
            
            while current_page < start_pg:
                next_button = page.locator("div[class*='controls'] button").nth(1)
                if not await next_button.is_visible() or not await next_button.is_enabled():
                    status_text.warning(f"Reached the last page before hitting Start Page {start_pg}.")
                    return []
                status_text.info(f"Skipping to page {start_pg} (Currently on {current_page})...")
                await next_button.click(timeout=5000)
                await asyncio.sleep(1.5)
                current_page += 1

            while current_page <= end_pg:
                status_text.info(f"Extracting usernames from page {current_page}...")
                cards = await review_cards.all()
                current_page_names = []

                for card in cards:
                    name = None
                    try:
                        name_el = card.locator("p.displayName")
                        if await name_el.count() > 0:
                            name = (await name_el.first.inner_text()).strip()
                        
                        if not name:
                            link_el = card.locator("a[href*='vgen.co/']")
                            if await link_el.count() > 0:
                                href = await link_el.first.get_attribute("href")
                                if href:
                                    name = href.split("vgen.co/")[-1].split("?")[0].strip("/")
                        
                        if not name:
                            details_el = card.locator("div[class*='reviewerDetails']")
                            if await details_el.count() > 0:
                                name = (await details_el.first.inner_text()).split("\n")[0].strip()

                        if name:
                            current_page_names.append(name)
                    except PlaywrightError:
                        pass

                for name in current_page_names:
                    if name not in seen_usernames:
                        seen_usernames.add(name)
                        all_usernames.append(name)

                if current_page >= end_pg:
                    break

                next_button = page.locator("div[class*='controls'] button").nth(1)
                if not await next_button.is_visible() or not await next_button.is_enabled():
                    break

                try:
                    await next_button.click(timeout=5000)
                    await asyncio.sleep(1.5)
                    current_page += 1
                except PlaywrightTimeoutError:
                    break

            status_text.success(f"Successfully extracted {len(all_usernames)} unique usernames.")
            return all_usernames

    except Exception as e:
        logger.exception("VGen scraper failed")
        status_text.error(f"An unexpected error occurred: {type(e).__name__}: {e}")
        return None
    finally:
        if browser:
            try:
                await browser.close()
            except Exception:
                pass

# ============================================================
# MAIN STREAMLIT UI (TABS)
# ============================================================
st.title("📋 Username Extractors")

tab_vgen, tab_fiverr = st.tabs(["🎮 VGen Scraper", "🟢 Fiverr PDF Parser"])

# --- TAB 1: VGEN ---
with tab_vgen:
    st.write("Enter a VGen profile URL and select the page range you want to extract.")
    
    url_input = st.text_input("VGen Profile URL", "https://vgen.co/")
    col1, col2 = st.columns(2)
    with col1:
        start_page = st.number_input("Start Page", min_value=1, value=1, step=1)
    with col2:
        end_page = st.number_input("End Page (Leave high to get all)", min_value=1, value=999, step=1)

    if st.button("Start VGen Scraping", type="primary"):
        if not url_input.strip():
            st.warning("Please enter a VGen profile URL.")
        elif not validate_vgen_url(url_input):
            st.error("Invalid URL. Please enter a valid VGen profile URL.")
        elif start_page > end_page:
            st.error("Start Page cannot be greater than End Page.")
        else:
            status_text = st.empty()
            with st.spinner("Scraping in progress. Please wait..."):
                usernames = asyncio.run(run_vgen_scraper(url_input.strip(), start_page, end_page, status_text))
            
            if usernames:
                show_dashboard_button(usernames)
            elif usernames is not None and len(usernames) == 0:
                st.warning("Scraping completed, but no usernames were found.")

# --- TAB 2: FIVERR ---
with tab_fiverr:
    st.write("Upload a Fiverr PDF (saved from your phone) to extract reviewer usernames.")
    st.caption("⚠️ Note: Make sure you scroll all the way down to load the reviews before printing the page to PDF!")
    
    uploaded_file = st.file_uploader("Upload Fiverr PDF", type=["pdf"])
    
    if uploaded_file is not None:
        skip_collab = st.checkbox("Skip users with 'Ongoing collaboration' badge", value=True)
        
        if st.button("Extract from PDF", type="primary"):
            with st.spinner("Parsing PDF..."):
                try:
                    reader = PdfReader(uploaded_file)
                    full_text = ""
                    for page in reader.pages:
                        extracted = page.extract_text()
                        if extracted:
                            full_text += extracted + "\n"
                    
                    usernames = parse_fiverr_text(full_text, skip_ongoing=skip_collab)
                    
                    if usernames:
                        show_dashboard_button(usernames)
                    else:
                        st.warning("No usernames could be extracted (or they were all skipped). Make sure the PDF contains the Fiverr review section.")
                        
                except Exception as e:
                    st.error(f"Failed to read PDF: {e}")
