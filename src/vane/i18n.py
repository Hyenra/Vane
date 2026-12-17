"""Bilingual (Turkish / English) instant localization system."""

from __future__ import annotations

import locale
from typing import Callable

STRINGS: dict[str, dict[str, str]] = {
    "tr": {
        "app_title": "Vane",
        "nav_dashboard": "Genel Bakış",
        "nav_fans": "Fan Eğrileri",
        "nav_aura": "Klavye Aura",
        "nav_system": "GPU ve Sistem",
        "daemon_connected": "Servis Aktif",
        "daemon_readonly": "Salt Okunur (Servis Kapalı)",
        "daemon_start_hint": "Tam donanım kontrolü için arka plan servisini etkinleştirin.",
        "sec_power_profile": "PERFORMANS VE SOĞUTMA MODU",
        "sec_power_sub": "Fn + F5 kısayolu veya aşağıdan anlık geçiş yapabilirsiniz",
        "profile_quiet": "Sessiz",
        "profile_quiet_desc": "Düşük akustik iz, pasif/sessiz günlük kullanım",
        "profile_balanced": "Dengeli",
        "profile_balanced_desc": "Günlük iş ve oyun için ideal güç/ısı dengesi",
        "profile_performance": "Turbo",
        "profile_performance_desc": "Tam watt limiti ve agresif soğutma performansı",
        "profile_manual": "Özel Eğri Aktif",
        "sec_telemetry": "CANLI DONANIM TELEMETRİSİ",
        "cpu_temp": "CPU Sıcaklığı",
        "gpu_temp": "GPU Sıcaklığı",
        "cpu_fan": "CPU Fanı",
        "gpu_fan": "GPU Fanı",
        "dgpu_sleeping": "D3cold Uyku (0W)",
        "dgpu_disabled": "Eco Kapalı",
        "dgpu_active": "Aktif",
        "rpm_unit": "RPM",
        "sec_gpu_mode": "EKRAN KARTI (GPU) MODU",
        "sec_gpu_sub": "MUX anahtarı ve harici NVIDIA RTX güç yönetimi",
        "gpu_eco": "Eco",
        "gpu_eco_desc": "NVIDIA dGPU tamamen kapatılır, maksimum pil ömrü",
        "gpu_hybrid": "Hibrit (Standart)",
        "gpu_hybrid_desc": "AMD iGPU ekranı sürer, gerektiğinde RTX devreye girer",
        "gpu_ultimate": "Ultimate (MUX)",
        "gpu_ultimate_desc": "Ekran doğrudan NVIDIA GPU'ya bağlanır (Yeniden başlatma gerekir)",
        "gpu_pending_reboot": "MUX değişikliği kaydedildi. Etkili olması için sistemi yeniden başlatın.",
        "gpu_pending_eco": "Wayland oturumu NVIDIA DRM kullandığı için Eco mod bir sonraki oturum/açılışta devreye girecek.",
        "sec_battery": "PİL SAĞLIĞI VE EKRAN",
        "battery_limit": "Maksimum Şarj Limiti",
        "battery_limit_desc": "Pili sürekli prizde kullanırken hücre ömrünü korur",
        "bat_60": "%60 Maksimum Ömür",
        "bat_80": "%80 Dengeli Koruma",
        "bat_100": "%100 Tam Kapasite",
        "panel_od": "Panel Overdrive",
        "panel_od_desc": "144Hz panel tepki süresini hızlandırır (Ghosting azaltma)",
        "kbd_sleep_anim": "Uyku Modunda Klavye Işığı",
        "kbd_sleep_anim_desc": "Laptop uykudayken yanıp sönen klavye animasyonunu aç/kapat",
        "sec_fan_studio": "8 NOKTALI DONANIM FAN EĞRİSİ",
        "sec_fan_sub": "Noktaları sürükleyerek mevcut güç profiline özel donanım eğrisi tanımlayın",
        "fan_custom_toggle": "Bu Profil İçin Özel Fan Eğrisini Etkinleştir",
        "fan_bios_auto": "BIOS Otomatik",
        "fan_custom_active": "Özel Eğri",
        "fan_apply": "Eğriyi Uygula",
        "fan_reset_bios": "BIOS Varsayılanı",
        "fan_preset_label": "Hazır Kalibrasyonlar:",
        "preset_silent_zero": "Sıfır-RPM Sessiz",
        "preset_ac_balanced": "Armoury Dengeli",
        "preset_ac_turbo": "Armoury Turbo",
        "preset_max_cool": "Maks. Soğutma",
        "preset_full_blast": "%100 Tam Hız",
        "full_fan_btn": "Tam Hız Fan (%100)",
        "full_fan_active": "Tam Hız Aktif (%100)",
        "osd_full_fan": "Tam Hız (%100)",
        "fan_cpu_curve": "CPU Fan Eğrisi (PWM1)",
        "fan_gpu_curve": "GPU Fan Eğrisi (PWM2)",
        "axis_temp": "Sıcaklık (°C)",
        "axis_pwm": "Fan Hızı (%)",
        "sec_aura": "AURA KLAVYE AYDINLATMASI",
        "sec_aura_sub": "Fn + F4 ile efektler, Fn + Yukarı/Aşağı ile parlaklık arasında geçiş yapılır",
        "aura_brightness": "Parlaklık Seviyesi",
        "bright_0": "Kapalı",
        "bright_1": "Düşük",
        "bright_2": "Orta",
        "bright_3": "Yüksek",
        "aura_effect": "Aydınlatma Efekti",
        "aura_static": "Sabit",
        "aura_breathing": "Nefes Alma",
        "aura_cycle": "Renk Döngüsü",
        "aura_strobe": "Çakar (Strobe)",
        "aura_color": " Özel Renk ve Hız",
        "aura_speed": "Efekt Hızı",
        "speed_0": "Yavaş",
        "speed_1": "Orta",
        "speed_2": "Hızlı",
        "aura_presets": "Şık Renk Paleti",
        "osd_test_btn": "OSD Bildirimini Test Et",
        "osd_profile_title": "Performans Modu",
        "osd_aura_title": "Aura Aydınlatma",
        "osd_brightness_title": "Klavye Parlaklığı",
        "osd_gpu_title": "GPU Modu",
        "osd_touchpad_on": "Touchpad Açık",
        "osd_touchpad_off": "Touchpad Kapalı",
        "osd_mic_muted": "Mikrofon Sessiz",
        "osd_mic_unmuted": "Mikrofon Açık",
        "status_applied": "Donanıma uygulandı",
        "hotkeys_status": "Donanım Kısayolları",
        "hotkeys_ready": "Özel Tuş • Fn+F5 • Klavye Efekt Aktif",
    },
    "en": {
        "app_title": "Vane",
        "nav_dashboard": "Overview",
        "nav_fans": "Fan Curves",
        "nav_aura": "Keyboard Aura",
        "nav_system": "GPU & System",
        "daemon_connected": "Daemon Active",
        "daemon_readonly": "Read-Only (Daemon Offline)",
        "daemon_start_hint": "Enable the system service for full hardware write access.",
        "sec_power_profile": "PERFORMANCE & THERMAL PROFILE",
        "sec_power_sub": "Switch instantly below or press Fn + F5 anywhere",
        "profile_quiet": "Silent",
        "profile_quiet_desc": "Minimal acoustic footprint, passive/whisper everyday use",
        "profile_balanced": "Balanced",
        "profile_balanced_desc": "Optimal power and acoustics for daily work & gaming",
        "profile_performance": "Turbo",
        "profile_performance_desc": "Full package power budget & proactive thermal headroom",
        "profile_manual": "Custom Curve Active",
        "sec_telemetry": "LIVE HARDWARE TELEMETRY",
        "cpu_temp": "CPU Temperature",
        "gpu_temp": "GPU Temperature",
        "cpu_fan": "CPU Fan",
        "gpu_fan": "GPU Fan",
        "dgpu_sleeping": "D3cold Sleep (0W)",
        "dgpu_disabled": "Eco Disabled",
        "dgpu_active": "Active",
        "rpm_unit": "RPM",
        "sec_gpu_mode": "GRAPHICS (GPU) ROUTING",
        "sec_gpu_sub": "Hardware MUX switch and discrete NVIDIA RTX power state",
        "gpu_eco": "Eco",
        "gpu_eco_desc": "Powers off NVIDIA dGPU completely for maximum battery runtime",
        "gpu_hybrid": "Hybrid (Standard)",
        "gpu_hybrid_desc": "AMD iGPU drives display with on-demand RTX offload",
        "gpu_ultimate": "Ultimate (MUX)",
        "gpu_ultimate_desc": "Routes internal display directly to NVIDIA GPU (Reboot required)",
        "gpu_pending_reboot": "MUX mode queued in firmware. Reboot the system to apply.",
        "gpu_pending_eco": "Wayland compositor holds NVIDIA DRM; Eco mode will engage on next session/boot.",
        "sec_battery": "BATTERY HEALTH & DISPLAY",
        "battery_limit": "Charge Limit Threshold",
        "battery_limit_desc": "Extends Li-ion cycle lifespan when plugged into AC power",
        "bat_60": "60% Max Lifespan",
        "bat_80": "80% Balanced Care",
        "bat_100": "100% Full Travel",
        "panel_od": "Panel Overdrive",
        "panel_od_desc": "Accelerates 144Hz LCD pixel response time to reduce ghosting",
        "kbd_sleep_anim": "Sleep Keyboard Animation",
        "kbd_sleep_anim_desc": "Toggle keyboard pulsing effect while the laptop is suspended",
        "sec_fan_studio": "8-POINT HARDWARE FAN CURVES",
        "sec_fan_sub": "Drag control nodes to program EC fan curves for the selected thermal mode",
        "fan_custom_toggle": "Enable Custom Hardware Fan Curve for This Profile",
        "fan_bios_auto": "BIOS Auto",
        "fan_custom_active": "Custom Curve",
        "fan_apply": "Apply Curve",
        "fan_reset_bios": "BIOS Default",
        "fan_preset_label": "Calibrated Presets:",
        "preset_silent_zero": "Zero-RPM Silent",
        "preset_ac_balanced": "Armoury Balanced",
        "preset_ac_turbo": "Armoury Turbo",
        "preset_max_cool": "Max Airflow",
        "preset_full_blast": "100% Full Blast",
        "full_fan_btn": "Full Speed Fan (100%)",
        "full_fan_active": "Full Blast Active (100%)",
        "osd_full_fan": "Full Speed (100%)",
        "fan_cpu_curve": "CPU Fan Curve (PWM1)",
        "fan_gpu_curve": "GPU Fan Curve (PWM2)",
        "axis_temp": "Temperature (°C)",
        "axis_pwm": "Fan Speed (%)",
        "sec_aura": "AURA KEYBOARD LIGHTING",
        "sec_aura_sub": "Cycle effects with Fn + F4 and brightness with Fn + Up/Down",
        "aura_brightness": "Backlight Brightness",
        "bright_0": "Off",
        "bright_1": "Low",
        "bright_2": "Medium",
        "bright_3": "High",
        "aura_effect": "Lighting Effect",
        "aura_static": "Static",
        "aura_breathing": "Breathing",
        "aura_cycle": "Color Cycle",
        "aura_strobe": "Strobe",
        "aura_color": "Accent Color & Speed",
        "aura_speed": "Animation Speed",
        "speed_0": "Slow",
        "speed_1": "Medium",
        "speed_2": "Fast",
        "aura_presets": "Curated Swatches",
        "osd_test_btn": "Preview OSD Overlay",
        "osd_profile_title": "Performance Mode",
        "osd_aura_title": "Aura Lighting",
        "osd_brightness_title": "Keyboard Brightness",
        "osd_gpu_title": "GPU Mode",
        "osd_touchpad_on": "Touchpad Enabled",
        "osd_touchpad_off": "Touchpad Disabled",
        "osd_mic_muted": "Microphone Muted",
        "osd_mic_unmuted": "Microphone Live",
        "status_applied": "Applied to hardware",
        "hotkeys_status": "Hardware Hotkeys",
        "hotkeys_ready": "Control Key • Fn+F5 • Lighting Active",
    },
}


class I18n:
    """Reactive localization manager with live TR/EN switching."""

    def __init__(self, lang: str | None = None) -> None:
        if lang in ("tr", "en"):
            self._lang = lang
        else:
            import os
            env_loc = (
                os.environ.get("LC_ALL")
                or os.environ.get("LANG")
                or (locale.getlocale()[0] or "")
            ).lower()
            self._lang = "tr" if env_loc.startswith("tr") else "en"
        self._listeners: list[Callable[[str], None]] = []

    @property
    def lang(self) -> str:
        return self._lang

    def set_lang(self, lang: str) -> None:
        if lang in ("tr", "en") and lang != self._lang:
            self._lang = lang
            for cb in list(self._listeners):
                cb(self._lang)

    def subscribe(self, callback: Callable[[str], None]) -> None:
        if callback not in self._listeners:
            self._listeners.append(callback)

    def t(self, key: str) -> str:
        table = STRINGS.get(self._lang, STRINGS["en"])
        return table.get(key, STRINGS["en"].get(key, key))


i18n = I18n()
