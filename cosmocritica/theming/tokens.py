"""Design tokens: the single list of themeable values, the presets and CSS rendering.

Every token becomes a CSS custom property ``--cc-<key>``. Tailwind maps its colour
utilities onto these (``@theme inline`` in frontend/css/app.css), and the bodygraph
reads the ``hd-*`` ones, so switching the active theme in the admin recolours the
whole site and every chart without rebuilding assets.

Adding a token here is enough: the admin grows a colour picker for it and saved
themes fall back to the preset value until edited (no migration needed).
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass

HEX = re.compile(r"^#[0-9a-f]{6}$")


@dataclass(frozen=True, slots=True)
class Token:
    key: str
    label: str
    group: str


GROUPS = {
    "site": "Site renkleri",
    "bodygraph": "Bodygraph",
    "centers": "Tanımlı merkez renkleri",
    "wheel": "Astroloji çarkı",
    "effects": "Arka plan efekti",
}

TOKENS: tuple[Token, ...] = (
    Token("bg", "Arka plan", "site"),
    Token("bg-elevated", "Yükseltilmiş arka plan", "site"),
    Token("surface", "Kart yüzeyi", "site"),
    Token("surface-2", "İkincil yüzey", "site"),
    Token("border", "Kenarlık", "site"),
    Token("text", "Metin", "site"),
    Token("text-muted", "Soluk metin", "site"),
    Token("primary", "Ana renk", "site"),
    Token("on-primary", "Ana renk üzerindeki metin", "site"),
    Token("accent", "Vurgu", "site"),
    Token("focus", "Odak halkası", "site"),
    Token("success", "Başarı", "site"),
    Token("warning", "Uyarı", "site"),
    Token("danger", "Hata", "site"),
    Token("hd-personality", "Kişilik (bilinçli) aktivasyon", "bodygraph"),
    Token("hd-design", "Tasarım (bilinçdışı) aktivasyon", "bodygraph"),
    Token("hd-transit", "Transit aktivasyon", "bodygraph"),
    Token("hd-member-1", "1. kişi", "bodygraph"),
    Token("hd-member-2", "2. kişi", "bodygraph"),
    Token("hd-member-3", "3. kişi", "bodygraph"),
    Token("hd-member-4", "4. kişi", "bodygraph"),
    Token("hd-member-5", "5. kişi", "bodygraph"),
    Token("hd-channel", "Pasif kanal", "bodygraph"),
    Token("hd-center-undefined", "Tanımsız merkez dolgusu", "bodygraph"),
    Token("hd-center-stroke", "Merkez çizgisi", "bodygraph"),
    Token("hd-gate", "Pasif kapı rozeti", "bodygraph"),
    Token("hd-gate-text", "Pasif kapı numarası", "bodygraph"),
    Token("hd-gate-text-active", "Aktif kapı numarası", "bodygraph"),
    Token("hd-glow", "Parıltı", "bodygraph"),
    Token("hd-center-head", "Baş", "centers"),
    Token("hd-center-ajna", "Ajna", "centers"),
    Token("hd-center-throat", "Boğaz", "centers"),
    Token("hd-center-g", "G (Kimlik)", "centers"),
    Token("hd-center-heart", "Kalp (Ego)", "centers"),
    Token("hd-center-spleen", "Dalak", "centers"),
    Token("hd-center-solar_plexus", "Solar Pleksus", "centers"),
    Token("hd-center-sacral", "Sakral", "centers"),
    Token("hd-center-root", "Kök", "centers"),
    Token("wheel-fire", "Ateş burçları", "wheel"),
    Token("wheel-earth", "Toprak burçları", "wheel"),
    Token("wheel-air", "Hava burçları", "wheel"),
    Token("wheel-water", "Su burçları", "wheel"),
    Token("wheel-line", "Çark çizgileri", "wheel"),
    Token("wheel-angle", "ASC / MC ekseni", "wheel"),
    Token("wheel-planet", "Gezegen simgeleri", "wheel"),
    Token("wheel-planet-outer", "Dış çember simgeleri (transit, 2. kişi)", "wheel"),
    Token("wheel-aspect-soft", "Uyumlu açılar (üçgen, altmışlık)", "wheel"),
    Token("wheel-aspect-hard", "Gergin açılar (kare, karşıt)", "wheel"),
    Token("wheel-aspect-minor", "Minör açılar", "wheel"),
    Token("fx-1", "Efekt rengi 1", "effects"),
    Token("fx-2", "Efekt rengi 2", "effects"),
)
TOKEN_KEYS = frozenset(t.key for t in TOKENS)


@dataclass(frozen=True, slots=True)
class Font:
    key: str
    label: str
    stack: str
    # Letter-spacing for headings set in this font: tight for text serifs, open for capitals.
    tracking: str = "0.01em"


# Self-hosted variable fonts (latin + latin-ext → full Turkish coverage).
# Keep in sync with frontend/scripts/copy-fonts.mjs.
FONTS: dict[str, Font] = {
    f.key: f
    for f in (
        Font("cinzel", "Cinzel", '"Cinzel Variable", "Cinzel", Georgia, serif', "0.03em"),
        Font("cormorant-garamond", "Cormorant Garamond", '"Cormorant Garamond Variable", Georgia, serif'),
        Font("eb-garamond", "EB Garamond", '"EB Garamond Variable", Georgia, serif'),
        Font("fraunces", "Fraunces", '"Fraunces Variable", Georgia, serif'),
        Font("inter", "Inter", '"Inter Variable", system-ui, sans-serif'),
        Font("manrope", "Manrope", '"Manrope Variable", system-ui, sans-serif'),
        Font(
            "newsreader", "Newsreader", '"Newsreader Variable", "Iowan Old Style", Georgia, serif', "-0.02em"
        ),
        Font("outfit", "Outfit", '"Outfit Variable", system-ui, sans-serif'),
    )
}

BACKGROUND_EFFECTS = {"none": "Yok", "stars": "Yıldızlar", "nebula": "Nebula", "paper": "Kâğıt dokusu"}
COLOR_SCHEMES = {"dark": "Koyu", "light": "Açık"}

DEFAULT_PRESET = "ay-isigi"

PRESETS: dict[str, dict] = {
    "ay-isigi": {
        "name": "Ay Işığı",
        "color_scheme": "light",
        "font_display": "newsreader",
        "font_body": "inter",
        "radius": 14,
        "background_effect": "none",
        "glow_strength": 0.15,
        "tokens": {
            "bg": "#fafaf7", "bg-elevated": "#fdfdfb", "surface": "#fdfdfb", "surface-2": "#f1f0ea",
            "border": "#e4e3dc", "text": "#111111", "text-muted": "#66665f", "primary": "#111111",
            "on-primary": "#fafaf7", "accent": "#5b5a54", "focus": "#111111", "success": "#2f6b45",
            "warning": "#8a5d00", "danger": "#a8322d",
            "hd-personality": "#111111", "hd-design": "#b0413e", "hd-transit": "#3c6496",
            "hd-member-1": "#9a6b2f", "hd-member-2": "#3c6496", "hd-member-3": "#7a4f8f",
            "hd-member-4": "#2f7a72", "hd-member-5": "#b0413e",
            "hd-channel": "#e9e8e1", "hd-center-undefined": "#fdfdfb", "hd-center-stroke": "#a9a89f",
            "hd-gate": "#f1f0ea", "hd-gate-text": "#66665f", "hd-gate-text-active": "#fafaf7",
            "hd-glow": "#c9b98a",
            "hd-center-head": "#e6d49a", "hd-center-ajna": "#a9c2a0", "hd-center-throat": "#cfb08a",
            "hd-center-g": "#e6d49a", "hd-center-heart": "#d08a78", "hd-center-spleen": "#cfb08a",
            "hd-center-solar_plexus": "#cfb08a", "hd-center-sacral": "#d08a78", "hd-center-root": "#cfb08a",
            "wheel-fire": "#b4553a", "wheel-earth": "#5d7d45", "wheel-air": "#a07c2c", "wheel-water": "#3c6496",
            "wheel-line": "#cfcec6", "wheel-angle": "#111111", "wheel-planet": "#111111", "wheel-planet-outer": "#8a3d63",
            "wheel-aspect-soft": "#3c6496", "wheel-aspect-hard": "#b0413e", "wheel-aspect-minor": "#9a998f",
            "fx-1": "#f1f0ea", "fx-2": "#e4e3dc",
        },
    },
    "kozmik-altin": {
        "name": "Kozmik Altın",
        "color_scheme": "dark",
        "font_display": "cinzel",
        "font_body": "inter",
        "radius": 14,
        "background_effect": "stars",
        "glow_strength": 0.7,
        "tokens": {
            "bg": "#0b1020", "bg-elevated": "#111831", "surface": "#151d38", "surface-2": "#1c2647",
            "border": "#2a3560", "text": "#f3ecd9", "text-muted": "#a9a38f", "primary": "#d9b45a",
            "on-primary": "#1a1406", "accent": "#7fb7d9", "focus": "#f0cf7a", "success": "#6fcf97",
            "warning": "#f2c14e", "danger": "#ef6f6c",
            "hd-personality": "#f3ecd9", "hd-design": "#e0565b", "hd-transit": "#6fb6ff",
            "hd-member-1": "#f0c25e", "hd-member-2": "#b48cff", "hd-member-3": "#5fd3c6",
            "hd-member-4": "#ff8fb1", "hd-member-5": "#8fd16a",
            "hd-channel": "#26305a", "hd-center-undefined": "#121a33", "hd-center-stroke": "#3a477a",
            "hd-gate": "#1c2647", "hd-gate-text": "#8d96c0", "hd-gate-text-active": "#0b1020",
            "hd-glow": "#f0cf7a",
            "hd-center-head": "#f2d27a", "hd-center-ajna": "#7fcf9a", "hd-center-throat": "#c99a5b",
            "hd-center-g": "#f2d27a", "hd-center-heart": "#e0565b", "hd-center-spleen": "#c99a5b",
            "hd-center-solar_plexus": "#c99a5b", "hd-center-sacral": "#e0565b", "hd-center-root": "#c99a5b",
            "wheel-fire": "#e0735b", "wheel-earth": "#8fbf6a", "wheel-air": "#e6c86e", "wheel-water": "#6fa8dc",
            "wheel-line": "#3a477a", "wheel-angle": "#d9b45a", "wheel-planet": "#f3ecd9", "wheel-planet-outer": "#f5a3c7",
            "wheel-aspect-soft": "#6fb6ff", "wheel-aspect-hard": "#ef6f6c", "wheel-aspect-minor": "#8d96c0",
            "fx-1": "#1b2a6b", "fx-2": "#3b1d5e",
        },
    },
    "mor-nebula": {
        "name": "Mor Nebula",
        "color_scheme": "dark",
        "font_display": "outfit",
        "font_body": "manrope",
        "radius": 18,
        "background_effect": "nebula",
        "glow_strength": 0.9,
        "tokens": {
            "bg": "#120a24", "bg-elevated": "#1a0f33", "surface": "#211440", "surface-2": "#2b1a52",
            "border": "#3d2a6e", "text": "#efe9ff", "text-muted": "#b3a6d9", "primary": "#c084fc",
            "on-primary": "#1a0b2e", "accent": "#22d3ee", "focus": "#f0abfc", "success": "#4ade80",
            "warning": "#fbbf24", "danger": "#fb7185",
            "hd-personality": "#efe9ff", "hd-design": "#fb7185", "hd-transit": "#22d3ee",
            "hd-member-1": "#f0abfc", "hd-member-2": "#22d3ee", "hd-member-3": "#fbbf24",
            "hd-member-4": "#4ade80", "hd-member-5": "#fb923c",
            "hd-channel": "#34245f", "hd-center-undefined": "#1a0f33", "hd-center-stroke": "#5b3f99",
            "hd-gate": "#2b1a52", "hd-gate-text": "#9d8cc9", "hd-gate-text-active": "#120a24",
            "hd-glow": "#c084fc",
            "hd-center-head": "#fde68a", "hd-center-ajna": "#86efac", "hd-center-throat": "#d8b4fe",
            "hd-center-g": "#fde68a", "hd-center-heart": "#fb7185", "hd-center-spleen": "#d8b4fe",
            "hd-center-solar_plexus": "#d8b4fe", "hd-center-sacral": "#fb7185", "hd-center-root": "#d8b4fe",
            "wheel-fire": "#fb923c", "wheel-earth": "#86efac", "wheel-air": "#fde68a", "wheel-water": "#22d3ee",
            "wheel-line": "#5b3f99", "wheel-angle": "#c084fc", "wheel-planet": "#efe9ff", "wheel-planet-outer": "#f9a8d4",
            "wheel-aspect-soft": "#22d3ee", "wheel-aspect-hard": "#fb7185", "wheel-aspect-minor": "#9d8cc9",
            "fx-1": "#4c1d95", "fx-2": "#0e7490",
        },
    },
    "mistik-kagit": {
        "name": "Mistik Kâğıt",
        "color_scheme": "light",
        "font_display": "fraunces",
        "font_body": "eb-garamond",
        "radius": 6,
        "background_effect": "paper",
        "glow_strength": 0.25,
        "tokens": {
            "bg": "#f4ecdc", "bg-elevated": "#fbf6ec", "surface": "#fffaf0", "surface-2": "#efe3cc",
            "border": "#d8c7a6", "text": "#2b2118", "text-muted": "#6b5a48", "primary": "#8a3b1e",
            "on-primary": "#fff8ee", "accent": "#2f5d62", "focus": "#b8572f", "success": "#3f7d4e",
            "warning": "#9a6a10", "danger": "#a3302a",
            "hd-personality": "#2b2118", "hd-design": "#b8342b", "hd-transit": "#2f5d8a",
            "hd-member-1": "#8a3b1e", "hd-member-2": "#2f5d62", "hd-member-3": "#7a4f9a",
            "hd-member-4": "#b8862b", "hd-member-5": "#4f7a2f",
            "hd-channel": "#e2d5bb", "hd-center-undefined": "#fbf6ec", "hd-center-stroke": "#8c7656",
            "hd-gate": "#efe3cc", "hd-gate-text": "#6b5a48", "hd-gate-text-active": "#fff8ee",
            "hd-glow": "#d9a441",
            "hd-center-head": "#e9c46a", "hd-center-ajna": "#8fbf8f", "hd-center-throat": "#c8955e",
            "hd-center-g": "#e9c46a", "hd-center-heart": "#c8553d", "hd-center-spleen": "#c8955e",
            "hd-center-solar_plexus": "#c8955e", "hd-center-sacral": "#c8553d", "hd-center-root": "#c8955e",
            "wheel-fire": "#b8572f", "wheel-earth": "#4f7a2f", "wheel-air": "#b8862b", "wheel-water": "#2f5d8a",
            "wheel-line": "#8c7656", "wheel-angle": "#8a3b1e", "wheel-planet": "#2b2118", "wheel-planet-outer": "#7a2e5a",
            "wheel-aspect-soft": "#2f5d8a", "wheel-aspect-hard": "#a3302a", "wheel-aspect-minor": "#6b5a48",
            "fx-1": "#e9dcc2", "fx-2": "#d8c7a6",
        },
    },
}  # fmt: skip


class TokenError(ValueError):
    pass


def normalize_color(value: str) -> str:
    """'#ABC' / '#AABBCC' → '#aabbcc'. Anything else is rejected (no CSS injection)."""
    v = (value or "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        v = "#" + "".join(c * 2 for c in v[1:])
    if not HEX.match(v):
        raise TokenError(f"Geçersiz renk: {value!r}")
    return v


def validate_tokens(tokens: dict) -> dict[str, str]:
    unknown = set(tokens) - TOKEN_KEYS
    if unknown:
        raise TokenError(f"Bilinmeyen token: {', '.join(sorted(unknown))}")
    return {k: normalize_color(v) for k, v in tokens.items()}


def resolve_tokens(tokens: dict, base: str = DEFAULT_PRESET) -> dict[str, str]:
    """Saved overrides on top of a preset, so tokens added later always have a value."""
    preset = PRESETS.get(base, PRESETS[DEFAULT_PRESET])["tokens"]
    merged = dict(preset)
    for key, value in tokens.items():
        if key in TOKEN_KEYS:
            with contextlib.suppress(TokenError):
                merged[key] = normalize_color(value)
    return merged


def render_css(
    *,
    tokens: dict[str, str],
    color_scheme: str,
    font_display: str,
    font_body: str,
    radius: int,
    glow_strength: float,
) -> str:
    lines = [f"--cc-{key}:{tokens[key]};" for key in sorted(tokens)]
    lines += [
        f"--cc-font-display:{FONTS.get(font_display, FONTS['inter']).stack};",
        f"--cc-font-body:{FONTS.get(font_body, FONTS['inter']).stack};",
        f"--cc-display-tracking:{FONTS.get(font_display, FONTS['inter']).tracking};",
        f"--cc-radius:{max(0, min(int(radius), 40))}px;",
        f"--cc-glow-strength:{max(0.0, min(float(glow_strength), 1.0)):.2f};",
        f"color-scheme:{'light' if color_scheme == 'light' else 'dark'};",
    ]
    return ":root{" + "".join(lines) + "}\n"


def preset_css(slug: str) -> str:
    p = PRESETS[slug]
    return render_css(
        tokens=resolve_tokens(p["tokens"], slug),
        color_scheme=p["color_scheme"],
        font_display=p["font_display"],
        font_body=p["font_body"],
        radius=p["radius"],
        glow_strength=p["glow_strength"],
    )
