import hmac
import html
import json
import os
import re
from pathlib import Path
from flask import Flask, jsonify, render_template_string, request, url_for

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-in-production")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_FILE = BASE_DIR / "bio_data.json"
SAVE_CODE = "iloveisrael!"

ALLOWED_FONTS = {
    "sans": 'ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
    "mono": 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace',
    "serif": 'ui-serif, Georgia, Cambria, "Times New Roman", Times, serif',
}

ALLOWED_AVATAR_SHAPES = {"circle", "rounded", "hex"}
ALLOWED_CARD_STYLES = {"glass", "solid", "outline"}
ALLOWED_BG_MODES = {"crimson_embers", "blood_grid", "pulse_waves"}
ALLOWED_EMOJI_EXTS = {"png", "webp", "jpg", "jpeg", "gif", "svg", "avif"}

DEFAULT_DATA = {
    "display_name": "LinkX",
    "handle": "@linkx",
    "tagline": (
        "**building things on the internet** & __late night thoughts__\n"
        "See my stuff [here](github.com) — I'm LinkX :malicelink_webp:\n"
        "> crimson nights, custom tools, zero limits"
    ),
    "location": "somewhere online",
    "status_text": "online • creating",
    "accent_color": "#ef4444",
    "secondary_color": "#991b1b",
    "embed_title": "LinkX's Bio",
    "embed_description": "This is LinkX's website that contains his full bio, socials, and projects.",
    "embed_color": "#dc2626",
    "font_style": "sans",
    "avatar_shape": "circle",
    "card_style": "glass",
    "bg_mode": "crimson_embers",
    "card_opacity": 78,
    "card_blur": 20,
    "glow_intensity": 75,
    "show_views": True,
    "views": 1337,
    "tags": ["crimson", "night owl", "builder"],
    "banner_url": "",
    "audio_url": "",
    "audio_title": "ambient track",
    "links": [
        {"label": "GitHub", "url": "https://github.com", "sub": "code & cogs", "icon": "⌘"},
        {"label": "X / Twitter", "url": "https://x.com", "sub": "updates & posts", "icon": "✦"},
        {"label": "Discord", "url": "https://discord.com", "sub": "linkx_dev", "icon": "◈"},
        {"label": "YouTube", "url": "https://youtube.com", "sub": "videos & edits", "icon": "▶"},
    ],
}


def load_bio() -> dict:
    if not DATA_FILE.exists():
        save_bio(DEFAULT_DATA)
        return dict(DEFAULT_DATA)
    try:
        with DATA_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        merged = dict(DEFAULT_DATA)
        merged.update(data)
        if "tags" not in data and isinstance(data.get("badges"), list):
            merged["tags"] = [str(b).strip() for b in data["badges"] if str(b).strip()]
        return merged
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_DATA)


def save_bio(payload: dict) -> None:
    tmp_file = DATA_FILE.with_suffix(".json.tmp")
    with tmp_file.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    tmp_file.replace(DATA_FILE)


def sanitize_url(url: str) -> str:
    cleaned = (url or "").strip()
    if not cleaned:
        return ""
    lower = cleaned.lower()
    if lower.startswith(("javascript:", "data:", "vbscript:")):
        return ""
    if cleaned.startswith(("https://", "http://")):
        return cleaned
    return "https://" + cleaned


def clean_hex(val: str, fallback: str) -> str:
    s = (val or "").strip()
    if len(s) == 7 and s.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in s[1:]):
        return s
    return fallback


def is_authorized(code: str) -> bool:
    return hmac.compare_digest(str(code or ""), SAVE_CODE)


def resolve_static_emoji_token(token: str) -> str:
    raw = token.strip()
    if not raw or not re.fullmatch(r"[A-Za-z0-9_-]+", raw):
        return f":{html.escape(token)}:"

    parts = raw.rsplit("_", 1)
    if len(parts) == 2 and parts[1].lower() in ALLOWED_EMOJI_EXTS and parts[0]:
        filename = f"{parts[0]}.{parts[1].lower()}"
    else:
        filename = f"{raw}.png"

    safe_name = html.escape(filename, quote=True)
    alt_text = html.escape(raw)
    return (
        f'<img src="/static/{safe_name}" alt=":{alt_text}:" '
        f'title=":{alt_text}:" class="bio-emoji" loading="lazy" />'
    )


def format_discord_bio(text: str) -> str:
    raw_lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    rendered_lines = []

    for line in raw_lines:
        is_quote = False
        working = line
        if re.match(r"^\s*>\s?", working):
            is_quote = True
            working = re.sub(r"^\s*>\s?", "", working, count=1)

        escaped = html.escape(working)

        code_slots = []

        def stash_code(match):
            code_slots.append(f'<code class="bio-code">{match.group(1)}</code>')
            return f"\x00CODE{len(code_slots) - 1}\x00"

        escaped = re.sub(r"`([^`\n]+)`", stash_code, escaped)

        def replace_link(match):
            label = match.group(1).strip()
            href = sanitize_url(html.unescape(match.group(2)))
            if not label or not href:
                return match.group(0)
            safe_href = html.escape(href, quote=True)
            return (
                f'<a class="bio-inline-link" href="{safe_href}" '
                f'target="_blank" rel="noopener noreferrer">{label}</a>'
            )

        escaped = re.sub(r"\[([^\[\]\n]+)\]\(([^()\s\n]+)\)", replace_link, escaped)

        escaped = re.sub(r"__(.+?)__", r"<u>\1</u>", escaped)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"~~(.+?)~~", r"<del>\1</del>", escaped)
        escaped = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<em>\1</em>", escaped)
        escaped = re.sub(r"(?<!\w)_([^_\n]+?)_(?!\w)", r"<em>\1</em>", escaped)

        escaped = re.sub(r":([A-Za-z0-9_-]+):", lambda m: resolve_static_emoji_token(m.group(1)), escaped)

        for idx, snippet in enumerate(code_slots):
            escaped = escaped.replace(f"\x00CODE{idx}\x00", snippet)

        if is_quote:
            rendered_lines.append(f'<div class="bio-quote">{escaped or "&nbsp;"}</div>')
        else:
            rendered_lines.append(escaped)

    return "<br>".join(rendered_lines)


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{{ bio.embed_title or (bio.display_name ~ "'s Bio") }}</title>

  <!-- Link / Discord / Open Graph Embed -->
  <meta name="theme-color" content="{{ bio.embed_color or '#dc2626' }}" />
  <meta name="description" content="{{ bio.embed_description }}" />
  <meta property="og:type" content="website" />
  <meta property="og:url" content="{{ page_url }}" />
  <meta property="og:title" content="{{ bio.embed_title }}" />
  <meta property="og:description" content="{{ bio.embed_description }}" />
  <meta property="og:image" content="{{ pfp_external_url }}" />
  <meta property="og:image:alt" content="{{ bio.display_name }} icon" />
  <meta name="twitter:card" content="summary" />
  <meta name="twitter:title" content="{{ bio.embed_title }}" />
  <meta name="twitter:description" content="{{ bio.embed_description }}" />
  <meta name="twitter:image" content="{{ pfp_external_url }}" />
  <link rel="icon" type="image/webp" href="{{ url_for('static', filename='malicelink.webp') }}" />

  <style>
    :root {
      --accent: {{ bio.accent_color }};
      --secondary: {{ bio.secondary_color }};
      --font-family: {{ font_css | safe }};
      --card-alpha: {{ (bio.card_opacity / 100) | round(2) }};
      --card-blur: {{ bio.card_blur }}px;
      --glow-strength: {{ (bio.glow_intensity / 100) | round(2) }};
      --bg: #070204;
      --border: rgba(255, 255, 255, 0.11);
      --text: #f7f4f5;
      --muted: #b09ca2;
    }

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }

    body {
      min-height: 100vh;
      font-family: var(--font-family);
      background-color: var(--bg);
      color: var(--text);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 40px 20px;
      overflow-x: hidden;
      position: relative;
    }

    .bg-stage {
      position: fixed;
      inset: 0;
      z-index: 0;
      overflow: hidden;
      pointer-events: none;
      background:
        radial-gradient(circle at 50% 0%, rgba(185, 28, 28, 0.34), transparent 62%),
        radial-gradient(circle at 15% 90%, rgba(220, 38, 38, 0.22), transparent 55%),
        radial-gradient(circle at 85% 80%, rgba(127, 29, 29, 0.28), transparent 55%),
        #060102;
    }

    .orb {
      position: absolute;
      border-radius: 50%;
      filter: blur(85px);
      opacity: 0.55;
      mix-blend-mode: screen;
      animation: drift 16s ease-in-out infinite alternate;
    }

    .orb-1 {
      width: 520px;
      height: 520px;
      background: radial-gradient(circle, var(--accent), transparent 70%);
      top: -12%;
      left: -8%;
      animation-duration: 15s;
    }

    .orb-2 {
      width: 600px;
      height: 600px;
      background: radial-gradient(circle, #dc2626, transparent 70%);
      bottom: -18%;
      right: -10%;
      animation-duration: 19s;
      animation-delay: -5s;
    }

    .orb-3 {
      width: 420px;
      height: 420px;
      background: radial-gradient(circle, var(--secondary), transparent 70%);
      top: 42%;
      left: 52%;
      animation-duration: 13s;
      animation-delay: -8s;
    }

    @keyframes drift {
      0% { transform: translate3d(0, 0, 0) scale(1); }
      50% { transform: translate3d(45px, -35px, 0) scale(1.12); }
      100% { transform: translate3d(-40px, 40px, 0) scale(0.94); }
    }

    .bg-grid {
      position: absolute;
      inset: -40px;
      background-image:
        linear-gradient(to right, rgba(239, 68, 68, 0.11) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(239, 68, 68, 0.11) 1px, transparent 1px);
      background-size: 46px 46px;
      mask-image: radial-gradient(circle at center, black 35%, transparent 82%);
      animation: gridMove 18s linear infinite;
    }

    @keyframes gridMove {
      from { transform: translateY(0); }
      to { transform: translateY(46px); }
    }

    .pulse-ring {
      position: absolute;
      top: 50%;
      left: 50%;
      width: 300px;
      height: 300px;
      margin-left: -150px;
      margin-top: -150px;
      border-radius: 50%;
      border: 1px solid rgba(239, 68, 68, 0.35);
      animation: ripple 7s cubic-bezier(0.2, 0.6, 0.3, 1) infinite;
    }

    .pulse-ring:nth-child(2) { animation-delay: 2.3s; }
    .pulse-ring:nth-child(3) { animation-delay: 4.6s; }

    @keyframes ripple {
      0% { transform: scale(0.5); opacity: 0.7; }
      100% { transform: scale(4.2); opacity: 0; }
    }

    #emberCanvas {
      position: fixed;
      inset: 0;
      z-index: 1;
      pointer-events: none;
    }

    .mouse-glow {
      position: fixed;
      width: 440px;
      height: 440px;
      border-radius: 50%;
      pointer-events: none;
      z-index: 1;
      transform: translate(-50%, -50%);
      background: radial-gradient(circle, color-mix(in srgb, var(--accent) 22%, transparent), transparent 68%);
      transition: opacity 0.25s ease;
    }

    .top-bar {
      position: fixed;
      top: 18px;
      right: 18px;
      z-index: 25;
      display: flex;
      gap: 10px;
    }

    .btn {
      appearance: none;
      border: 1px solid var(--border);
      background: rgba(20, 8, 12, 0.78);
      color: var(--text);
      padding: 10px 16px;
      border-radius: 13px;
      font-size: 0.88rem;
      font-weight: 600;
      font-family: inherit;
      cursor: pointer;
      backdrop-filter: blur(14px);
      transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    }

    .btn:hover {
      border-color: var(--accent);
      box-shadow: 0 0 18px color-mix(in srgb, var(--accent) 35%, transparent);
      transform: translateY(-1px);
    }

    .btn-primary {
      background: linear-gradient(135deg, var(--accent), var(--secondary));
      border-color: transparent;
      color: #ffffff;
    }

    .stage-grid {
      position: relative;
      z-index: 10;
      width: 100%;
      max-width: 980px;
      display: grid;
      grid-template-columns: minmax(235px, 280px) minmax(0, 1fr);
      gap: 22px;
      align-items: start;
    }

    .panel {
      border-radius: 26px;
      overflow: hidden;
      border: 1px solid color-mix(in srgb, var(--accent) 32%, rgba(255, 255, 255, 0.12));
      box-shadow:
        0 28px 80px rgba(0, 0, 0, 0.76),
        0 0 calc(48px * var(--glow-strength)) color-mix(in srgb, var(--accent) 24%, transparent);
      transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
    }

    .panel.style-glass {
      background: rgba(16, 7, 10, var(--card-alpha));
      backdrop-filter: blur(var(--card-blur));
    }

    .panel.style-solid {
      background: #12070a;
    }

    .panel.style-outline {
      background: rgba(10, 4, 6, 0.44);
      backdrop-filter: blur(calc(var(--card-blur) * 0.6));
      border-width: 1.5px;
    }

    .socials-card {
      padding: 20px 18px;
    }

    .socials-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 14px;
      padding-bottom: 10px;
      border-bottom: 1px solid var(--border);
    }

    .socials-title {
      font-size: 0.82rem;
      font-weight: 800;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--muted);
    }

    .socials-count {
      font-size: 0.74rem;
      color: #fff;
      padding: 2px 8px;
      border-radius: 999px;
      background: color-mix(in srgb, var(--accent) 25%, rgba(255, 255, 255, 0.05));
      border: 1px solid color-mix(in srgb, var(--accent) 45%, transparent);
    }

    .links {
      display: flex;
      flex-direction: column;
      gap: 9px;
    }

    .link-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      background: rgba(255, 255, 255, 0.032);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 6px 8px 6px 6px;
      transition: transform 0.15s ease, border-color 0.15s ease, background 0.15s ease;
    }

    .link-row:hover {
      transform: translateX(2px);
      border-color: var(--accent);
      background: color-mix(in srgb, var(--accent) 13%, rgba(255, 255, 255, 0.04));
    }

    .link-item {
      flex: 1;
      min-width: 0;
      display: flex;
      align-items: center;
      gap: 10px;
      text-decoration: none;
      color: var(--text);
      padding: 4px 2px;
    }

    .link-icon {
      width: 32px;
      height: 32px;
      border-radius: 10px;
      display: grid;
      place-items: center;
      font-size: 0.95rem;
      background: color-mix(in srgb, var(--accent) 18%, rgba(255, 255, 255, 0.04));
      border: 1px solid color-mix(in srgb, var(--accent) 42%, transparent);
      color: #fff;
      flex-shrink: 0;
    }

    .link-text {
      min-width: 0;
    }

    .link-title {
      font-weight: 700;
      font-size: 0.9rem;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .link-sub {
      color: var(--muted);
      font-size: 0.75rem;
      margin-top: 1px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .copy-btn {
      appearance: none;
      border: 1px solid transparent;
      background: rgba(255, 255, 255, 0.04);
      color: var(--muted);
      border-radius: 8px;
      padding: 5px 7px;
      font-size: 0.72rem;
      font-weight: 600;
      cursor: pointer;
      flex-shrink: 0;
      transition: color 0.15s ease, border-color 0.15s ease, background 0.15s ease;
    }

    .copy-btn:hover {
      color: #fff;
      border-color: var(--border);
      background: rgba(255, 255, 255, 0.09);
    }

    .copy-btn.copied {
      color: #4ade80;
      border-color: rgba(74, 222, 128, 0.4);
    }

    .bio-card {
      width: 100%;
    }

    .banner {
      height: 155px;
      width: 100%;
      background:
        linear-gradient(135deg, color-mix(in srgb, var(--accent) 55%, #160407), color-mix(in srgb, var(--secondary) 75%, #090203));
      background-size: cover;
      background-position: center;
      position: relative;
    }

    .banner::after {
      content: "";
      position: absolute;
      inset: 0;
      background: linear-gradient(to bottom, transparent 35%, rgba(16, 7, 10, 0.92));
    }

    .card-body {
      padding: 0 34px 36px;
      margin-top: -54px;
      position: relative;
    }

    .profile-top {
      display: flex;
      align-items: flex-end;
      justify-content: space-between;
      gap: 18px;
      flex-wrap: wrap;
    }

    .pfp-wrap {
      position: relative;
      width: 112px;
      height: 112px;
      flex-shrink: 0;
    }

    .pfp {
      width: 112px;
      height: 112px;
      object-fit: cover;
      border: 3px solid var(--accent);
      box-shadow: 0 0 calc(32px * var(--glow-strength)) color-mix(in srgb, var(--accent) 65%, transparent);
      background: #14080b;
    }

    .pfp.shape-circle { border-radius: 50%; }
    .pfp.shape-rounded { border-radius: 26px; }
    .pfp.shape-hex {
      clip-path: polygon(25% 5%, 75% 5%, 100% 50%, 75% 95%, 25% 95%, 0% 50%);
      border: none;
    }

    .online-ring {
      position: absolute;
      bottom: 5px;
      right: 5px;
      width: 18px;
      height: 18px;
      border-radius: 50%;
      background: var(--accent);
      border: 3px solid #13070a;
      box-shadow: 0 0 12px var(--accent);
      animation: heartbeat 2.2s infinite;
    }

    @keyframes heartbeat {
      0%, 100% { transform: scale(1); }
      50% { transform: scale(1.22); }
    }

    .tags-list {
      display: flex;
      flex-wrap: wrap;
      gap: 7px;
      padding-bottom: 6px;
    }

    .custom-tag {
      display: inline-flex;
      align-items: center;
      padding: 5px 11px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 700;
      letter-spacing: 0.02em;
      color: #fff;
      background: color-mix(in srgb, var(--accent) 22%, rgba(255, 255, 255, 0.05));
      border: 1px solid color-mix(in srgb, var(--accent) 55%, transparent);
      box-shadow: 0 0 14px color-mix(in srgb, var(--accent) 25%, transparent);
    }

    .identity {
      margin-top: 16px;
    }

    .name {
      font-size: 1.95rem;
      font-weight: 800;
      letter-spacing: -0.025em;
      text-shadow: 0 0 calc(24px * var(--glow-strength)) color-mix(in srgb, var(--accent) 55%, transparent);
    }

    .handle {
      color: var(--muted);
      font-size: 1rem;
      margin-top: 3px;
    }

    .meta-row {
      display: flex;
      flex-wrap: wrap;
      gap: 9px;
      margin-top: 16px;
    }

    .pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 0.83rem;
      color: #e6d7db;
      background: rgba(255, 255, 255, 0.045);
      border: 1px solid var(--border);
      padding: 6px 13px;
      border-radius: 999px;
    }

    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--accent);
      box-shadow: 0 0 10px var(--accent);
    }

    .tagline {
      margin-top: 18px;
      line-height: 1.68;
      color: #efe6e8;
      font-size: 1.03rem;
      word-break: break-word;
      overflow-wrap: anywhere;
    }

    .tagline u {
      text-decoration: underline;
      text-decoration-color: var(--accent);
      text-underline-offset: 3px;
    }

    .bio-inline-link {
      color: var(--accent);
      font-weight: 700;
      text-decoration: underline;
      text-decoration-color: color-mix(in srgb, var(--accent) 55%, transparent);
      text-underline-offset: 3px;
    }

    .bio-inline-link:hover {
      filter: brightness(1.18);
    }

    .bio-code {
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.88em;
      padding: 2px 6px;
      border-radius: 6px;
      background: rgba(255, 255, 255, 0.08);
      border: 1px solid var(--border);
    }

    .bio-quote {
      display: block;
      margin: 6px 0;
      padding-left: 12px;
      border-left: 3px solid var(--accent);
      color: #d6c5ca;
    }

    .bio-emoji {
      display: inline-block;
      width: 1.35em;
      height: 1.35em;
      object-fit: contain;
      vertical-align: -0.28em;
      margin: 0 2px;
    }

    .audio-bar {
      margin-top: 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 12px 16px;
      border-radius: 16px;
      background: rgba(255, 255, 255, 0.04);
      border: 1px solid color-mix(in srgb, var(--accent) 35%, var(--border));
    }

    .audio-meta {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 0.88rem;
      color: #f3e8ea;
      overflow: hidden;
    }

    .eq-bars {
      display: inline-flex;
      align-items: flex-end;
      gap: 2px;
      height: 14px;
    }

    .eq-bars span {
      width: 3px;
      height: 5px;
      background: var(--accent);
      border-radius: 2px;
    }

    .eq-bars.playing span {
      animation: eq 0.7s ease-in-out infinite alternate;
    }

    .eq-bars.playing span:nth-child(2) { animation-delay: 0.2s; }
    .eq-bars.playing span:nth-child(3) { animation-delay: 0.4s; }

    @keyframes eq {
      from { height: 4px; }
      to { height: 14px; }
    }

    /* Gate & Editor Modal */
    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.82);
      backdrop-filter: blur(10px);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 16px;
      z-index: 60;
    }

    .modal-backdrop.open {
      display: flex;
    }

    .modal {
      width: 100%;
      max-width: 640px;
      max-height: 90vh;
      overflow-y: auto;
      background: #13080b;
      border: 1px solid color-mix(in srgb, var(--accent) 40%, var(--border));
      border-radius: 22px;
      padding: 24px;
      box-shadow: 0 28px 90px rgba(0, 0, 0, 0.88);
    }

    .modal.compact {
      max-width: 400px;
    }

    .modal-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 16px;
    }

    .modal-title {
      font-size: 1.2rem;
      font-weight: 800;
    }

    .section-label {
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--accent);
      font-weight: 700;
      margin: 18px 0 10px;
      padding-top: 12px;
      border-top: 1px solid var(--border);
    }

    .field {
      margin-bottom: 12px;
    }

    label {
      display: block;
      font-size: 0.8rem;
      color: var(--muted);
      margin-bottom: 5px;
    }

    .syntax-hint {
      font-size: 0.76rem;
      color: var(--muted);
      margin-top: 6px;
      line-height: 1.45;
    }

    .syntax-hint code {
      color: #f9d8de;
      background: rgba(255, 255, 255, 0.06);
      padding: 1px 5px;
      border-radius: 5px;
    }

    input[type="text"],
    input[type="password"],
    select,
    textarea {
      width: 100%;
      background: rgba(255, 255, 255, 0.045);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 9px 11px;
      color: var(--text);
      font-size: 0.9rem;
      font-family: inherit;
    }

    select option {
      background: #14080b;
      color: var(--text);
    }

    textarea {
      min-height: 112px;
      resize: vertical;
    }

    .row-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }

    .row-3 {
      display: grid;
      grid-template-columns: 1fr 1fr 1fr;
      gap: 10px;
    }

    .color-row {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    input[type="color"] {
      width: 42px;
      height: 36px;
      border: none;
      background: transparent;
      cursor: pointer;
    }

    input[type="range"] {
      width: 100%;
      accent-color: var(--accent);
    }

    .tag-input-row {
      display: flex;
      gap: 8px;
    }

    .tag-chips {
      display: flex;
      flex-wrap: wrap;
      gap: 7px;
      margin-top: 9px;
    }

    .tag-chip {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 10px;
      border-radius: 999px;
      font-size: 0.8rem;
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid var(--border);
      color: var(--text);
    }

    .tag-chip button {
      background: none;
      border: none;
      color: var(--muted);
      cursor: pointer;
      font-weight: 700;
      padding: 0 2px;
    }

    .tag-chip button:hover {
      color: #f87171;
    }

    .inline-check {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 10px;
      border-radius: 10px;
      background: rgba(255, 255, 255, 0.04);
      border: 1px solid var(--border);
      font-size: 0.82rem;
      color: var(--text);
      cursor: pointer;
    }

    .link-editor-row {
      display: grid;
      grid-template-columns: 54px 1fr 1.2fr 1fr auto;
      gap: 6px;
      margin-bottom: 8px;
      align-items: center;
    }

    .icon-btn {
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 9px;
      padding: 8px 11px;
      cursor: pointer;
      font-size: 0.85rem;
    }

    .modal-actions {
      display: flex;
      justify-content: flex-end;
      gap: 10px;
      margin-top: 18px;
    }

    .msg {
      margin-top: 10px;
      font-size: 0.86rem;
      min-height: 18px;
    }

    .msg.error { color: #f87171; }
    .msg.ok { color: #4ade80; }

    @media (max-width: 820px) {
      .stage-grid {
        grid-template-columns: 1fr;
        max-width: 640px;
      }
      .socials-card { order: 2; }
      .bio-card { order: 1; }
    }

    @media (max-width: 600px) {
      .card-body { padding: 0 20px 26px; }
      .row-2, .row-3 { grid-template-columns: 1fr; }
      .link-editor-row { grid-template-columns: 50px 1fr 1fr; }
    }
  </style>
</head>
<body>
  <div class="bg-stage">
    <div class="orb orb-1"></div>
    <div class="orb orb-2"></div>
    <div class="orb orb-3"></div>
    {% if bio.bg_mode == 'blood_grid' %}
    <div class="bg-grid"></div>
    {% elif bio.bg_mode == 'pulse_waves' %}
    <div class="pulse-ring"></div>
    <div class="pulse-ring"></div>
    <div class="pulse-ring"></div>
    {% endif %}
  </div>
  <canvas id="emberCanvas"></canvas>
  <div class="mouse-glow" id="mouseGlow"></div>

  <div class="top-bar">
    <button type="button" class="btn" id="openCustomizeBtn">✦ Customize</button>
  </div>

  <div class="stage-grid">
    <!-- Left Column: Smaller Socials Card -->
    <aside class="panel socials-card style-{{ bio.card_style }}" id="socialsCard" aria-label="Socials">
      <div class="socials-head">
        <span class="socials-title">Socials</span>
        <span class="socials-count">{{ bio.links | length }}</span>
      </div>

      <div class="links">
        {% for item in bio.links %}
        <div class="link-row">
          <a class="link-item" href="{{ item.url }}" target="_blank" rel="noopener noreferrer">
            <span class="link-icon">{{ item.icon or '↗' }}</span>
            <div class="link-text">
              <div class="link-title">{{ item.label }}</div>
              {% if item.sub %}
              <div class="link-sub">{{ item.sub }}</div>
              {% endif %}
            </div>
          </a>
          <button
            type="button"
            class="copy-btn"
            data-copy="{{ item.url }}"
            title="Copy link"
          >Copy</button>
        </div>
        {% endfor %}
      </div>
    </aside>

    <!-- Right Column: Larger Main Bio Card -->
    <main class="panel bio-card style-{{ bio.card_style }}" id="bioCard">
      <div
        class="banner"
        {% if bio.banner_url %}
        style="background-image: url('{{ bio.banner_url }}');"
        {% endif %}
      ></div>

      <div class="card-body">
        <div class="profile-top">
          <div class="pfp-wrap">
            <img
              src="{{ url_for('static', filename='malicelink.webp') }}"
              alt="{{ bio.display_name }} profile picture"
              class="pfp shape-{{ bio.avatar_shape }}"
            />
            {% if bio.avatar_shape != 'hex' %}
            <span class="online-ring" title="Active"></span>
            {% endif %}
          </div>

          {% if bio.tags %}
          <div class="tags-list">
            {% for t in bio.tags %}
            <span class="custom-tag">{{ t }}</span>
            {% endfor %}
          </div>
          {% endif %}
        </div>

        <div class="identity">
          <h1 class="name">{{ bio.display_name }}</h1>
          {% if bio.handle %}
          <div class="handle">{{ bio.handle }}</div>
          {% endif %}
        </div>

        <div class="meta-row">
          {% if bio.status_text %}
          <span class="pill"><span class="dot"></span>{{ bio.status_text }}</span>
          {% endif %}
          {% if bio.location %}
          <span class="pill">📍 {{ bio.location }}</span>
          {% endif %}
          {% if bio.show_views %}
          <span class="pill">👁 {{ bio.views }} views</span>
          {% endif %}
        </div>

        {% if bio.tagline %}
        <div class="tagline">{{ formatted_tagline | safe }}</div>
        {% endif %}

        {% if bio.audio_url %}
        <div class="audio-bar">
          <div class="audio-meta">
            <div class="eq-bars" id="eqBars"><span></span><span></span><span></span></div>
            <span>{{ bio.audio_title or 'Audio Track' }}</span>
          </div>
          <button type="button" class="icon-btn" id="audioToggleBtn">Play</button>
          <audio id="bgAudio" src="{{ bio.audio_url }}" loop preload="none"></audio>
        </div>
        {% endif %}
      </div>
    </main>
  </div>

  <!-- Step 1: Code Gate Modal -->
  <div class="modal-backdrop" id="gateModal" aria-hidden="true">
    <div class="modal compact" role="dialog" aria-modal="true" aria-labelledby="gateTitle">
      <div class="modal-head">
        <h2 class="modal-title" id="gateTitle">Unlock Customize</h2>
        <button type="button" class="icon-btn" id="closeGateBtn">✕</button>
      </div>
      <form id="gateForm">
        <div class="field">
          <label for="gateCodeInput">Enter access code</label>
          <input type="password" id="gateCodeInput" placeholder="Access code" autocomplete="off" required />
        </div>
        <div class="msg" id="gateMsg"></div>
        <div class="modal-actions">
          <button type="button" class="btn" id="cancelGateBtn">Cancel</button>
          <button type="submit" class="btn btn-primary">Unlock</button>
        </div>
      </form>
    </div>
  </div>

  <!-- Step 2: Full Editor Modal -->
  <div class="modal-backdrop" id="editorModal" aria-hidden="true">
    <div class="modal" role="dialog" aria-modal="true" aria-labelledby="editorTitle">
      <div class="modal-head">
        <h2 class="modal-title" id="editorTitle">Customize Profile</h2>
        <button type="button" class="icon-btn" id="closeEditorBtn">✕</button>
      </div>

      <form id="bioForm">
        <div class="section-label">Identity & Bio</div>
        <div class="row-2">
          <div class="field">
            <label for="displayNameInput">Display Name</label>
            <input type="text" id="displayNameInput" required />
          </div>
          <div class="field">
            <label for="handleInput">Handle</label>
            <input type="text" id="handleInput" />
          </div>
        </div>

        <div class="field">
          <label for="taglineInput">Bio (Discord Formatting & Static Emojis — No Character Limit)</label>
          <textarea id="taglineInput"></textarea>
          <div class="syntax-hint">
            Supports <code>**bold**</code>, <code>__underline__</code>, <code>*italic*</code>,
            <code>~~strike~~</code>, <code>`code`</code>, <code>&gt; quote</code>,
            <code>[here](site.com)</code>, and <code>:name_ext:</code> from <code>static/</code> (e.g. <code>:malicelink_webp:</code>).
          </div>
        </div>

        <div class="row-2">
          <div class="field">
            <label for="statusInput">Status Pill</label>
            <input type="text" id="statusInput" />
          </div>
          <div class="field">
            <label for="locationInput">Location</label>
            <input type="text" id="locationInput" />
          </div>
        </div>

        <div class="field">
          <label for="newTagInput">Custom Tags (type anything and press Add or Enter)</label>
          <div class="tag-input-row">
            <input type="text" id="newTagInput" placeholder="e.g. crimson, 24/7, arch linux" maxlength="28" />
            <button type="button" class="icon-btn" id="addTagBtn">+ Tag</button>
          </div>
          <div class="tag-chips" id="tagChips"></div>
        </div>

        <div class="section-label">Link Embed Preview (Discord / Social Cards)</div>
        <div class="row-2">
          <div class="field">
            <label for="embedTitleInput">Embed Title</label>
            <input type="text" id="embedTitleInput" maxlength="100" />
          </div>
          <div class="field">
            <label for="embedColorInput">Embed Sidebar Color</label>
            <div class="color-row">
              <input type="color" id="embedColorInput" />
              <input type="text" id="embedHexInput" maxlength="7" />
            </div>
          </div>
        </div>
        <div class="field">
          <label for="embedDescInput">Embed Description</label>
          <input type="text" id="embedDescInput" maxlength="240" />
        </div>

        <div class="section-label">Visual Theme & Living Effects</div>
        <div class="row-2">
          <div class="field">
            <label for="accentColorInput">Primary Glow / Accent</label>
            <div class="color-row">
              <input type="color" id="accentColorInput" />
              <input type="text" id="accentHexInput" maxlength="7" />
            </div>
          </div>
          <div class="field">
            <label for="secondaryColorInput">Secondary Crimson</label>
            <div class="color-row">
              <input type="color" id="secondaryColorInput" />
              <input type="text" id="secondaryHexInput" maxlength="7" />
            </div>
          </div>
        </div>

        <div class="row-3">
          <div class="field">
            <label for="bgModeSelect">Animated Background</label>
            <select id="bgModeSelect">
              <option value="crimson_embers">Crimson Embers</option>
              <option value="blood_grid">Moving Red Grid</option>
              <option value="pulse_waves">Pulse Waves</option>
            </select>
          </div>
          <div class="field">
            <label for="cardStyleSelect">Card Surface</label>
            <select id="cardStyleSelect">
              <option value="glass">Frosted Glass</option>
              <option value="solid">Deep Solid</option>
              <option value="outline">Neon Outline</option>
            </select>
          </div>
          <div class="field">
            <label for="avatarShapeSelect">Avatar Frame</label>
            <select id="avatarShapeSelect">
              <option value="circle">Circle</option>
              <option value="rounded">Rounded Square</option>
              <option value="hex">Hexagon</option>
            </select>
          </div>
        </div>

        <div class="row-3">
          <div class="field">
            <label for="fontStyleSelect">Typography</label>
            <select id="fontStyleSelect">
              <option value="sans">Modern Sans</option>
              <option value="mono">Hacker Mono</option>
              <option value="serif">Editorial Serif</option>
            </select>
          </div>
          <div class="field">
            <label for="cardOpacityInput">Card Opacity (<span id="opacityVal">78</span>%)</label>
            <input type="range" id="cardOpacityInput" min="25" max="100" />
          </div>
          <div class="field">
            <label for="glowIntensityInput">Glow Strength (<span id="glowVal">75</span>%)</label>
            <input type="range" id="glowIntensityInput" min="0" max="150" />
          </div>
        </div>

        <div class="row-2">
          <div class="field">
            <label for="bannerUrlInput">Custom Banner Image URL (optional)</label>
            <input type="text" id="bannerUrlInput" placeholder="https://..." />
          </div>
          <div class="field">
            <label class="inline-check" style="margin-top: 22px;">
              <input type="checkbox" id="showViewsInput" /> Show Live View Counter
            </label>
          </div>
        </div>

        <div class="row-2">
          <div class="field">
            <label for="audioUrlInput">Profile Audio MP3 URL (optional)</label>
            <input type="text" id="audioUrlInput" placeholder="https://.../track.mp3" />
          </div>
          <div class="field">
            <label for="audioTitleInput">Track Title</label>
            <input type="text" id="audioTitleInput" placeholder="Track name" />
          </div>
        </div>

        <div class="section-label">Social Links (Left Card)</div>
        <div class="field">
          <label>Icon, Title, URL, Subtitle</label>
          <div id="linksEditor"></div>
          <button type="button" class="icon-btn" id="addLinkBtn">+ Add Link</button>
        </div>

        <div class="section-label">Authorization</div>
        <div class="field">
          <label for="saveCodeInput">Confirm Code to Save</label>
          <input type="password" id="saveCodeInput" placeholder="Enter code to save changes" autocomplete="off" required />
        </div>

        <div class="msg" id="formMsg"></div>

        <div class="modal-actions">
          <button type="button" class="btn" id="cancelEditorBtn">Cancel</button>
          <button type="submit" class="btn btn-primary" id="saveBtn">Save Changes</button>
        </div>
      </form>
    </div>
  </div>

  <script>
    (() => {
      const BG_MODE = {{ bio.bg_mode | tojson }};
      let unlockedCode = "";
      let draftTags = [];

      const bioCard = document.getElementById("bioCard");
      const mouseGlow = document.getElementById("mouseGlow");

      window.addEventListener("mousemove", (e) => {
        mouseGlow.style.left = e.clientX + "px";
        mouseGlow.style.top = e.clientY + "px";

        const rect = bioCard.getBoundingClientRect();
        const inside =
          e.clientX >= rect.left &&
          e.clientX <= rect.right &&
          e.clientY >= rect.top &&
          e.clientY <= rect.bottom;

        if (inside && window.innerWidth > 820) {
          const dx = (e.clientX - (rect.left + rect.width / 2)) / (rect.width / 2);
          const dy = (e.clientY - (rect.top + rect.height / 2)) / (rect.height / 2);
          bioCard.style.transform = `perspective(1200px) rotateY(${(dx * 2.2).toFixed(2)}deg) rotateX(${(-dy * 2.2).toFixed(2)}deg)`;
        } else {
          bioCard.style.transform = "perspective(1200px) rotateY(0deg) rotateX(0deg)";
        }
      });

      document.querySelectorAll(".copy-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const val = btn.getAttribute("data-copy") || "";
          if (!val) return;
          try {
            await navigator.clipboard.writeText(val);
            const prev = btn.textContent;
            btn.textContent = "Copied";
            btn.classList.add("copied");
            setTimeout(() => {
              btn.textContent = prev;
              btn.classList.remove("copied");
            }, 1200);
          } catch {
            btn.textContent = "Err";
          }
        });
      });

      const canvas = document.getElementById("emberCanvas");
      const ctx = canvas.getContext("2d");
      const particles = [];

      function resizeCanvas() {
        canvas.width = window.innerWidth;
        canvas.height = window.innerHeight;
      }
      window.addEventListener("resize", resizeCanvas);
      resizeCanvas();

      const particleCount = BG_MODE === "crimson_embers" ? 55 : 24;
      for (let i = 0; i < particleCount; i++) {
        particles.push({
          x: Math.random() * canvas.width,
          y: Math.random() * canvas.height,
          r: Math.random() * 2.4 + 0.8,
          vy: -(Math.random() * 0.75 + 0.25),
          vx: (Math.random() - 0.5) * 0.45,
          alpha: Math.random() * 0.65 + 0.2,
        });
      }

      function animateEmbers() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        for (const p of particles) {
          p.x += p.vx;
          p.y += p.vy;
          if (p.y < -10) {
            p.y = canvas.height + 10;
            p.x = Math.random() * canvas.width;
          }
          if (p.x < -10) p.x = canvas.width + 10;
          if (p.x > canvas.width + 10) p.x = -10;

          ctx.beginPath();
          ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
          ctx.fillStyle = `rgba(248, 68, 68, ${p.alpha})`;
          ctx.shadowBlur = 10;
          ctx.shadowColor = "#ef4444";
          ctx.fill();
        }
        requestAnimationFrame(animateEmbers);
      }
      animateEmbers();

      const audioBtn = document.getElementById("audioToggleBtn");
      const bgAudio = document.getElementById("bgAudio");
      const eqBars = document.getElementById("eqBars");
      if (audioBtn && bgAudio) {
        audioBtn.addEventListener("click", () => {
          if (bgAudio.paused) {
            bgAudio.play();
            audioBtn.textContent = "Pause";
            eqBars.classList.add("playing");
          } else {
            bgAudio.pause();
            audioBtn.textContent = "Play";
            eqBars.classList.remove("playing");
          }
        });
      }

      const openBtn = document.getElementById("openCustomizeBtn");
      const gateModal = document.getElementById("gateModal");
      const gateForm = document.getElementById("gateForm");
      const gateCodeInput = document.getElementById("gateCodeInput");
      const gateMsg = document.getElementById("gateMsg");
      const closeGateBtn = document.getElementById("closeGateBtn");
      const cancelGateBtn = document.getElementById("cancelGateBtn");

      const editorModal = document.getElementById("editorModal");
      const closeEditorBtn = document.getElementById("closeEditorBtn");
      const cancelEditorBtn = document.getElementById("cancelEditorBtn");
      const bioForm = document.getElementById("bioForm");
      const saveCodeInput = document.getElementById("saveCodeInput");
      const formMsg = document.getElementById("formMsg");

      const newTagInput = document.getElementById("newTagInput");
      const addTagBtn = document.getElementById("addTagBtn");
      const tagChips = document.getElementById("tagChips");
      const linksEditor = document.getElementById("linksEditor");
      const addLinkBtn = document.getElementById("addLinkBtn");

      const accentPicker = document.getElementById("accentColorInput");
      const accentHex = document.getElementById("accentHexInput");
      const secPicker = document.getElementById("secondaryColorInput");
      const secHex = document.getElementById("secondaryHexInput");
      const embedPicker = document.getElementById("embedColorInput");
      const embedHex = document.getElementById("embedHexInput");
      const opacityInput = document.getElementById("cardOpacityInput");
      const opacityVal = document.getElementById("opacityVal");
      const glowInput = document.getElementById("glowIntensityInput");
      const glowVal = document.getElementById("glowVal");

      function bindColor(picker, hexInput) {
        picker.addEventListener("input", () => { hexInput.value = picker.value; });
        hexInput.addEventListener("input", () => {
          if (/^#[0-9a-fA-F]{6}$/.test(hexInput.value.trim())) {
            picker.value = hexInput.value.trim();
          }
        });
      }
      bindColor(accentPicker, accentHex);
      bindColor(secPicker, secHex);
      bindColor(embedPicker, embedHex);

      opacityInput.addEventListener("input", () => { opacityVal.textContent = opacityInput.value; });
      glowInput.addEventListener("input", () => { glowVal.textContent = glowInput.value; });

      function escapeAttr(str) {
        return String(str)
          .replace(/&/g, "&amp;")
          .replace(/"/g, "&quot;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;");
      }

      function renderTagChips() {
        tagChips.innerHTML = "";
        draftTags.forEach((tag, idx) => {
          const chip = document.createElement("span");
          chip.className = "tag-chip";
          chip.innerHTML = `${escapeAttr(tag)} <button type="button" aria-label="Remove tag">×</button>`;
          chip.querySelector("button").addEventListener("click", () => {
            draftTags.splice(idx, 1);
            renderTagChips();
          });
          tagChips.appendChild(chip);
        });
      }

      function addTagFromInput() {
        const val = newTagInput.value.trim().slice(0, 28);
        if (!val) return;
        if (draftTags.length < 12 && !draftTags.includes(val)) {
          draftTags.push(val);
          renderTagChips();
        }
        newTagInput.value = "";
        newTagInput.focus();
      }

      addTagBtn.addEventListener("click", addTagFromInput);
      newTagInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          addTagFromInput();
        }
      });

      function createLinkRow(link = { icon: "↗", label: "", url: "", sub: "" }) {
        const row = document.createElement("div");
        row.className = "link-editor-row";
        row.innerHTML = `
          <input type="text" class="link-icon-in" maxlength="4" placeholder="↗" value="${escapeAttr(link.icon || "↗")}" />
          <input type="text" class="link-label" placeholder="Title" value="${escapeAttr(link.label || "")}" />
          <input type="text" class="link-url" placeholder="https://..." value="${escapeAttr(link.url || "")}" />
          <input type="text" class="link-sub" placeholder="Subtitle" value="${escapeAttr(link.sub || "")}" />
          <button type="button" class="icon-btn remove-link" title="Remove">🗑</button>
        `;
        row.querySelector(".remove-link").addEventListener("click", () => row.remove());
        linksEditor.appendChild(row);
      }

      function populateEditor(data) {
        document.getElementById("displayNameInput").value = data.display_name || "";
        document.getElementById("handleInput").value = data.handle || "";
        document.getElementById("taglineInput").value = data.tagline || "";
        document.getElementById("statusInput").value = data.status_text || "";
        document.getElementById("locationInput").value = data.location || "";
        document.getElementById("embedTitleInput").value = data.embed_title || "LinkX's Bio";
        document.getElementById("embedDescInput").value = data.embed_description || "";
        document.getElementById("bgModeSelect").value = data.bg_mode || "crimson_embers";
        document.getElementById("cardStyleSelect").value = data.card_style || "glass";
        document.getElementById("avatarShapeSelect").value = data.avatar_shape || "circle";
        document.getElementById("fontStyleSelect").value = data.font_style || "sans";
        document.getElementById("bannerUrlInput").value = data.banner_url || "";
        document.getElementById("audioUrlInput").value = data.audio_url || "";
        document.getElementById("audioTitleInput").value = data.audio_title || "";
        document.getElementById("showViewsInput").checked = Boolean(data.show_views);

        const acc = /^#[0-9a-fA-F]{6}$/.test(data.accent_color || "") ? data.accent_color : "#ef4444";
        const sec = /^#[0-9a-fA-F]{6}$/.test(data.secondary_color || "") ? data.secondary_color : "#991b1b";
        const emb = /^#[0-9a-fA-F]{6}$/.test(data.embed_color || "") ? data.embed_color : "#dc2626";
        accentPicker.value = acc;
        accentHex.value = acc;
        secPicker.value = sec;
        secHex.value = sec;
        embedPicker.value = emb;
        embedHex.value = emb;

        opacityInput.value = data.card_opacity ?? 78;
        opacityVal.textContent = opacityInput.value;
        glowInput.value = data.glow_intensity ?? 75;
        glowVal.textContent = glowInput.value;

        draftTags = Array.isArray(data.tags) ? [...data.tags] : [];
        renderTagChips();

        saveCodeInput.value = unlockedCode;
        formMsg.textContent = "";
        formMsg.className = "msg";

        linksEditor.innerHTML = "";
        (data.links || []).forEach(createLinkRow);
      }

      function openGate() {
        gateCodeInput.value = "";
        gateMsg.textContent = "";
        gateMsg.className = "msg";
        gateModal.classList.add("open");
        gateModal.setAttribute("aria-hidden", "false");
        setTimeout(() => gateCodeInput.focus(), 50);
      }

      function closeGate() {
        gateModal.classList.remove("open");
        gateModal.setAttribute("aria-hidden", "true");
      }

      function closeEditor() {
        editorModal.classList.remove("open");
        editorModal.setAttribute("aria-hidden", "true");
        unlockedCode = "";
        saveCodeInput.value = "";
        linksEditor.innerHTML = "";
        draftTags = [];
        tagChips.innerHTML = "";
      }

      openBtn.addEventListener("click", openGate);
      closeGateBtn.addEventListener("click", closeGate);
      cancelGateBtn.addEventListener("click", closeGate);
      gateModal.addEventListener("click", (e) => { if (e.target === gateModal) closeGate(); });

      closeEditorBtn.addEventListener("click", closeEditor);
      cancelEditorBtn.addEventListener("click", closeEditor);
      editorModal.addEventListener("click", (e) => { if (e.target === editorModal) closeEditor(); });

      window.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s" && editorModal.classList.contains("open")) {
          e.preventDefault();
          bioForm.requestSubmit();
        }
      });

      gateForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const code = gateCodeInput.value;
        gateMsg.textContent = "Checking code...";
        gateMsg.className = "msg";

        try {
          const res = await fetch("/api/editor-data", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ passcode: code }),
          });
          const data = await res.json();
          if (!res.ok) {
            gateMsg.textContent = data.error || "Invalid code.";
            gateMsg.className = "msg error";
            return;
          }
          unlockedCode = code;
          closeGate();
          populateEditor(data.bio);
          editorModal.classList.add("open");
          editorModal.setAttribute("aria-hidden", "false");
        } catch {
          gateMsg.textContent = "Network error.";
          gateMsg.className = "msg error";
        }
      });

      addLinkBtn.addEventListener("click", () => createLinkRow());

      bioForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        formMsg.textContent = "Saving...";
        formMsg.className = "msg";

        const links = Array.from(linksEditor.querySelectorAll(".link-editor-row"))
          .map((row) => ({
            icon: row.querySelector(".link-icon-in").value.trim() || "↗",
            label: row.querySelector(".link-label").value.trim(),
            url: row.querySelector(".link-url").value.trim(),
            sub: row.querySelector(".link-sub").value.trim(),
          }))
          .filter((l) => l.label && l.url);

        const payload = {
          passcode: saveCodeInput.value,
          display_name: document.getElementById("displayNameInput").value.trim(),
          handle: document.getElementById("handleInput").value.trim(),
          tagline: document.getElementById("taglineInput").value,
          status_text: document.getElementById("statusInput").value.trim(),
          location: document.getElementById("locationInput").value.trim(),
          embed_title: document.getElementById("embedTitleInput").value.trim(),
          embed_description: document.getElementById("embedDescInput").value.trim(),
          embed_color: embedHex.value.trim(),
          accent_color: accentHex.value.trim(),
          secondary_color: secHex.value.trim(),
          bg_mode: document.getElementById("bgModeSelect").value,
          card_style: document.getElementById("cardStyleSelect").value,
          avatar_shape: document.getElementById("avatarShapeSelect").value,
          font_style: document.getElementById("fontStyleSelect").value,
          card_opacity: Number(opacityInput.value),
          glow_intensity: Number(glowInput.value),
          banner_url: document.getElementById("bannerUrlInput").value.trim(),
          audio_url: document.getElementById("audioUrlInput").value.trim(),
          audio_title: document.getElementById("audioTitleInput").value.trim(),
          show_views: document.getElementById("showViewsInput").checked,
          tags: draftTags,
          links,
        };

        try {
          const res = await fetch("/api/bio", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          const result = await res.json();
          if (!res.ok) {
            formMsg.textContent = result.error || "Could not save changes.";
            formMsg.className = "msg error";
            return;
          }
          formMsg.textContent = "Saved! Reloading...";
          formMsg.className = "msg ok";
          setTimeout(() => window.location.reload(), 350);
        } catch {
          formMsg.textContent = "Network error while saving.";
          formMsg.className = "msg error";
        }
      });
    })();
  </script>
</body>
</html>
"""


@app.get("/")
def index():
    bio = load_bio()
    bio["views"] = int(bio.get("views", 0)) + 1
    save_bio(bio)
    font_css = ALLOWED_FONTS.get(bio.get("font_style", "sans"), ALLOWED_FONTS["sans"])
    formatted_tagline = format_discord_bio(bio.get("tagline", ""))
    pfp_external_url = url_for("static", filename="malicelink.webp", _external=True)
    return render_template_string(
        HTML_TEMPLATE,
        bio=bio,
        font_css=font_css,
        formatted_tagline=formatted_tagline,
        pfp_external_url=pfp_external_url,
        page_url=request.url,
    )


@app.post("/api/editor-data")
def editor_data():
    body = request.get_json(silent=True) or {}
    if not is_authorized(body.get("passcode")):
        return jsonify({"error": "Invalid code."}), 403
    return jsonify({"ok": True, "bio": load_bio()})


@app.post("/api/bio")
def update_bio():
    body = request.get_json(silent=True) or {}
    if not is_authorized(body.get("passcode")):
        return jsonify({"error": "Invalid code."}), 403

    current = load_bio()

    cleaned_links = []
    for item in body.get("links") or []:
        if not isinstance(item, dict):
            continue
        icon = (str(item.get("icon") or "↗").strip() or "↗")[:6]
        label = str(item.get("label") or "").strip()[:80]
        url = sanitize_url(str(item.get("url") or ""))[:500]
        sub = str(item.get("sub") or "").strip()[:120]
        if label and url:
            cleaned_links.append({"icon": icon, "label": label, "url": url, "sub": sub})

    raw_tags = body.get("tags") if isinstance(body.get("tags"), list) else []
    cleaned_tags = []
    for t in raw_tags[:12]:
        tag_str = str(t or "").strip()[:28]
        if tag_str and tag_str not in cleaned_tags:
            cleaned_tags.append(tag_str)

    font_style = body.get("font_style") if body.get("font_style") in ALLOWED_FONTS else "sans"
    avatar_shape = body.get("avatar_shape") if body.get("avatar_shape") in ALLOWED_AVATAR_SHAPES else "circle"
    card_style = body.get("card_style") if body.get("card_style") in ALLOWED_CARD_STYLES else "glass"
    bg_mode = body.get("bg_mode") if body.get("bg_mode") in ALLOWED_BG_MODES else "crimson_embers"

    try:
        card_opacity = max(25, min(100, int(body.get("card_opacity", 78))))
    except (TypeError, ValueError):
        card_opacity = 78

    try:
        glow_intensity = max(0, min(150, int(body.get("glow_intensity", 75))))
    except (TypeError, ValueError):
        glow_intensity = 75

    updated = {
        "display_name": (str(body.get("display_name") or "").strip() or DEFAULT_DATA["display_name"])[:80],
        "handle": str(body.get("handle") or "").strip()[:80],
        "tagline": str(body.get("tagline") or ""),
        "status_text": str(body.get("status_text") or "").strip()[:100],
        "location": str(body.get("location") or "").strip()[:100],
        "embed_title": (str(body.get("embed_title") or "").strip() or DEFAULT_DATA["embed_title"])[:100],
        "embed_description": (
            str(body.get("embed_description") or "").strip() or DEFAULT_DATA["embed_description"]
        )[:240],
        "embed_color": clean_hex(body.get("embed_color"), "#dc2626"),
        "accent_color": clean_hex(body.get("accent_color"), "#ef4444"),
        "secondary_color": clean_hex(body.get("secondary_color"), "#991b1b"),
        "font_style": font_style,
        "avatar_shape": avatar_shape,
        "card_style": card_style,
        "bg_mode": bg_mode,
        "card_opacity": card_opacity,
        "card_blur": current.get("card_blur", 20),
        "glow_intensity": glow_intensity,
        "show_views": bool(body.get("show_views", True)),
        "views": int(current.get("views", 1337)),
        "tags": cleaned_tags,
        "banner_url": sanitize_url(str(body.get("banner_url") or ""))[:500],
        "audio_url": sanitize_url(str(body.get("audio_url") or ""))[:500],
        "audio_title": str(body.get("audio_title") or "").strip()[:80],
        "links": cleaned_links,
    }

    save_bio(updated)
    return jsonify({"ok": True, "bio": updated})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
