"""WCAG 2.x contrast checks for theme tokens (warnings in the admin, never blocking)."""

from __future__ import annotations

from dataclasses import dataclass

# (foreground, background, minimum ratio, what it is)
PAIRS: tuple[tuple[str, str, float, str], ...] = (
    ("text", "bg", 4.5, "Metin / arka plan"),
    ("text", "surface", 4.5, "Metin / kart"),
    ("text", "surface-2", 4.5, "Metin / ikincil yüzey"),
    ("text-muted", "bg", 4.5, "Soluk metin / arka plan"),
    ("text-muted", "surface", 4.5, "Soluk metin / kart"),
    ("on-primary", "primary", 4.5, "Buton metni / ana renk"),
    ("primary", "bg", 3.0, "Ana renk / arka plan"),
    ("focus", "bg", 3.0, "Odak halkası / arka plan"),
    ("hd-gate-text", "hd-gate", 3.0, "Kapı numarası / pasif rozet"),
    ("hd-gate-text-active", "hd-personality", 3.0, "Kapı numarası / kişilik"),
    ("hd-gate-text-active", "hd-design", 3.0, "Kapı numarası / tasarım"),
    ("hd-personality", "bg", 3.0, "Kişilik çizgisi / arka plan"),
    ("hd-design", "bg", 3.0, "Tasarım çizgisi / arka plan"),
    ("wheel-planet", "surface", 4.5, "Gezegen simgesi / kart"),
    ("wheel-planet-outer", "surface", 4.5, "Dış çember simgesi / kart"),
    ("wheel-angle", "surface", 3.0, "ASC / MC ekseni / kart"),
    ("wheel-aspect-soft", "surface", 3.0, "Uyumlu açı / kart"),
    ("wheel-aspect-hard", "surface", 3.0, "Gergin açı / kart"),
)


def _channel(c: int) -> float:
    s = c / 255
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@dataclass(frozen=True, slots=True)
class ContrastIssue:
    label: str
    foreground: str
    background: str
    ratio: float
    required: float

    def __str__(self) -> str:
        return f"{self.label}: {self.ratio:.2f}:1 (en az {self.required:g}:1 önerilir)"


def contrast_issues(tokens: dict[str, str]) -> list[ContrastIssue]:
    issues = []
    for fg, bg, required, label in PAIRS:
        ratio = contrast_ratio(tokens[fg], tokens[bg])
        if ratio < required:
            issues.append(ContrastIssue(label, fg, bg, ratio, required))
    return issues
