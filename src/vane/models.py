"""Domain models, state serialization, and calibrated FA507NU fan curves."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .i18n import i18n

THEMES = ("graphite", "midnight", "nord", "amber", "light")
PROFILES = ("quiet", "balanced", "performance")
GPU_MODES = ("eco", "hybrid", "ultimate")
AURA_MODES = (
    (0, "aura_static"),
    (1, "aura_breathing"),
    (2, "aura_cycle"),
    (3, "aura_strobe"),
)

# Curated sophisticated RGB swatches (non-childish, industrial & architectural tones)
CURATED_SWATCHES: list[tuple[str, tuple[int, int, int]]] = [
    ("Titanium White", (235, 240, 255)),
    ("Warm Amber", (245, 158, 11)),
    ("TUF Signal Orange", (249, 115, 22)),
    ("Crimson Ember", (225, 29, 72)),
    ("Ice Cyan", (56, 189, 248)),
    ("Cobalt Blue", (59, 130, 246)),
    ("Emerald Mint", (16, 185, 129)),
    ("Amethyst Violet", (139, 92, 246)),
]

# Calibrated 8-point curves: list of (temp_c, speed_pct)
# Engineered specifically for ASUS TUF A15 FA507NU (Ryzen 7 7735HS + RTX 4050)
FAN_PRESETS: dict[str, dict[str, list[tuple[int, int]]]] = {
    "silent_zero": {
        "cpu": [
            (42, 0),
            (50, 0),
            (56, 12),
            (63, 20),
            (70, 30),
            (77, 42),
            (84, 56),
            (90, 72),
        ],
        "gpu": [
            (40, 0),
            (48, 0),
            (54, 14),
            (61, 24),
            (68, 34),
            (74, 46),
            (80, 60),
            (86, 75),
        ],
    },
    "ac_balanced": {
        "cpu": [
            (42, 0),
            (50, 14),
            (58, 25),
            (65, 36),
            (72, 48),
            (78, 60),
            (84, 73),
            (90, 85),
        ],
        "gpu": [
            (40, 0),
            (48, 16),
            (55, 28),
            (62, 42),
            (68, 54),
            (74, 67),
            (80, 79),
            (85, 90),
        ],
    },
    "ac_turbo": {
        "cpu": [
            (40, 14),
            (48, 26),
            (56, 38),
            (64, 52),
            (71, 66),
            (77, 78),
            (83, 90),
            (89, 100),
        ],
        "gpu": [
            (40, 18),
            (47, 30),
            (54, 44),
            (61, 58),
            (68, 72),
            (74, 84),
            (79, 94),
            (84, 100),
        ],
    },
    "max_cool": {
        "cpu": [
            (20, 30),
            (42, 44),
            (50, 58),
            (58, 70),
            (65, 82),
            (72, 90),
            (78, 96),
            (84, 100),
        ],
        "gpu": [
            (20, 32),
            (42, 46),
            (50, 60),
            (58, 74),
            (64, 84),
            (70, 92),
            (75, 98),
            (80, 100),
        ],
    },
    "full_blast": {
        "cpu": [
            (20, 100),
            (30, 100),
            (40, 100),
            (50, 100),
            (60, 100),
            (70, 100),
            (80, 100),
            (90, 100),
        ],
        "gpu": [
            (20, 100),
            (30, 100),
            (40, 100),
            (50, 100),
            (60, 100),
            (70, 100),
            (80, 100),
            (90, 100),
        ],
    },
}

DEFAULT_PROFILE_PRESET = {
    "quiet": "silent_zero",
    "balanced": "ac_balanced",
    "performance": "ac_turbo",
}


def sanitize_curve(points: list[list[int] | tuple[int, int]]) -> list[list[int]]:
    """Ensure 8 monotonically non-decreasing (temp_c, speed_pct) points safe for ASUS EC.

    Temperature range is 20..98°C (matching ASUS EC factory tables where point 1 starts at 20°C).
    """
    cleaned: list[list[int]] = []
    for idx in range(8):
        if idx < len(points) and len(points[idx]) >= 2:
            t = int(round(points[idx][0]))
            p = int(round(points[idx][1]))
        else:
            t = 25 + idx * 9
            p = idx * 14
        t = max(20, min(98, t))
        p = max(0, min(100, p))
        cleaned.append([t, p])

    # If user set point 1 to near-max (>= 95%), anchor point 1 at 20°C so EC never
    # interpolates down when chip temperature is currently below point 1.
    if cleaned[0][1] >= 95:
        cleaned[0][0] = 20

    # Enforce monotonic non-decreasing temperatures (at least +1°C separation where possible)
    for i in range(1, 8):
        if cleaned[i][0] <= cleaned[i - 1][0]:
            cleaned[i][0] = min(98, cleaned[i - 1][0] + 1)
        if cleaned[i][1] < cleaned[i - 1][1]:
            cleaned[i][1] = cleaned[i - 1][1]

    # Backward pass in case top clamped at 98°C
    for i in range(6, -1, -1):
        if cleaned[i][0] >= cleaned[i + 1][0]:
            cleaned[i][0] = max(20, cleaned[i + 1][0] - 1)
        if cleaned[i][1] > cleaned[i + 1][1]:
            cleaned[i][1] = cleaned[i + 1][1]

    return cleaned


@dataclass
class ProfileFanConfig:
    enabled: bool = False
    cpu: list[list[int]] = field(default_factory=list)
    gpu: list[list[int]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "cpu": self.cpu, "gpu": self.gpu}

    @classmethod
    def from_dict(cls, data: dict[str, Any], profile: str = "balanced") -> ProfileFanConfig:
        preset_key = DEFAULT_PROFILE_PRESET.get(profile, "ac_balanced")
        preset = FAN_PRESETS[preset_key]
        cpu_raw = data.get("cpu") or preset["cpu"]
        gpu_raw = data.get("gpu") or preset["gpu"]
        return cls(
            enabled=bool(data.get("enabled", False)),
            cpu=sanitize_curve(cpu_raw),
            gpu=sanitize_curve(gpu_raw),
        )


DEFAULT_SAVED_COLORS: list[list[int]] = [
    [235, 240, 255],  # Titanium White
    [245, 158, 11],   # Warm Amber
    [249, 115, 22],   # Signal Orange
    [225, 29, 72],    # Crimson Ember
    [56, 189, 248],   # Ice Cyan
    [16, 185, 129],   # Emerald Mint
]


def sanitize_saved_colors(raw: Any) -> list[list[int]]:
    if not isinstance(raw, list):
        return [list(c) for c in DEFAULT_SAVED_COLORS]
    out: list[list[int]] = []
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            try:
                rgb = [max(0, min(255, int(item[i]))) for i in range(3)]
                if rgb not in out:
                    out.append(rgb)
            except (TypeError, ValueError):
                continue
    return out[:24] if out else [list(c) for c in DEFAULT_SAVED_COLORS]


@dataclass
class AuraConfig:
    brightness: int = 3
    mode: int = 0  # 0=Static, 1=Breathing, 2=Color Cycle, 3=Strobe
    red: int = 235
    green: int = 240
    blue: int = 255
    speed: int = 1  # 0=Slow, 1=Medium, 2=Fast
    boot: bool = True
    awake: bool = True
    sleep: bool = False  # Default off on sleep so laptop doesn't blink all night
    shutdown: bool = False
    saved_colors: list[list[int]] = field(
        default_factory=lambda: [list(c) for c in DEFAULT_SAVED_COLORS]
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AuraConfig:
        has_saved = "saved_colors" in data
        return cls(
            brightness=max(0, min(3, int(data.get("brightness", 3)))),
            mode=max(0, min(3, int(data.get("mode", 0)))),
            red=max(0, min(255, int(data.get("red", 235)))),
            green=max(0, min(255, int(data.get("green", 240)))),
            blue=max(0, min(255, int(data.get("blue", 255)))),
            speed=max(0, min(2, int(data.get("speed", 1)))),
            boot=bool(data.get("boot", True)),
            awake=bool(data.get("awake", True)),
            sleep=bool(data.get("sleep", False)),
            shutdown=bool(data.get("shutdown", False)),
            saved_colors=(
                sanitize_saved_colors(data.get("saved_colors"))
                if has_saved
                else [list(c) for c in DEFAULT_SAVED_COLORS]
            ),
        )


@dataclass
class PersistentConfig:
    language: str = field(default_factory=lambda: i18n.lang)
    theme: str = "graphite"
    sidebar_collapsed: bool = False
    profile: str = "balanced"
    charge_limit: int = 80
    panel_overdrive: bool = True
    desired_gpu_mode: str = "hybrid"
    hotkey_profile: str = "auto"
    aura: AuraConfig = field(default_factory=AuraConfig)
    fan_curves: dict[str, ProfileFanConfig] = field(
        default_factory=lambda: {
            p: ProfileFanConfig.from_dict({}, p) for p in PROFILES
        }
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "theme": self.theme,
            "sidebar_collapsed": self.sidebar_collapsed,
            "profile": self.profile,
            "charge_limit": self.charge_limit,
            "panel_overdrive": self.panel_overdrive,
            "desired_gpu_mode": self.desired_gpu_mode,
            "hotkey_profile": self.hotkey_profile,
            "aura": self.aura.to_dict(),
            "fan_curves": {k: v.to_dict() for k, v in self.fan_curves.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PersistentConfig:
        fc_raw = data.get("fan_curves") or {}
        fan_curves = {
            p: ProfileFanConfig.from_dict(fc_raw.get(p) or {}, p)
            for p in PROFILES
        }
        profile = data.get("profile", "balanced")
        if profile not in PROFILES:
            profile = "balanced"
        gpu_mode = data.get("desired_gpu_mode", "hybrid")
        if gpu_mode not in GPU_MODES:
            gpu_mode = "hybrid"
        theme = data.get("theme", "graphite")
        if theme not in THEMES:
            theme = "graphite"
        return cls(
            language=data.get("language", i18n.lang) if data.get("language") in ("tr", "en") else i18n.lang,
            theme=theme,
            sidebar_collapsed=bool(data.get("sidebar_collapsed", False)),
            profile=profile,
            charge_limit=max(40, min(100, int(data.get("charge_limit", 80)))),
            panel_overdrive=bool(data.get("panel_overdrive", True)),
            desired_gpu_mode=gpu_mode,
            hotkey_profile=str(data.get("hotkey_profile", "auto")),
            aura=AuraConfig.from_dict(data.get("aura") or {}),
            fan_curves=fan_curves,
        )
