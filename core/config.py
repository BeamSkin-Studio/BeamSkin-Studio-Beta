
VEHICLE_IDS = {
    "autobello": "Autobello Piccolina",
    "atv": "FPU Wydra",
    "barstow": "Gavril Barstow",
    "bastion": "Bruckell Bastion",
    "bluebuck": "Gavril Bluebuck",
    "bolide": "Civetta Bolide",
    "burnside": "Burnside Special",
    "covet": "Ibishu Covet",
    "citybus": "Wentward DT40L",
    "bx": "Ibishu BX-Series",
    "dryvan": "Dry Van Trailer",
    "dumptruck": "Hirochi HT-55",
    "etk800": "ETK 800 Series",
    "etkc": "ETK K Series",
    "etki": "ETK I Series",
    "eu_trailers": "FPU Box Trailer",
    "fullsize": "Gavril Grand Marshal",
    "hopper": "Ibishu Hopper",
    "lansdale": "Soliad Lansdale",
    "legran": "Bruckell Legran",
    "midsize": "Newer Ibishu Pessima",
    "miramar": "Ibishu Miramar",
    "moonhawk": "Bruckell Moonhawk",
    "md_series": "Gavril MD-Series",
    "midtruck": "Autobello Stambecco",
    "nine": "Bruckell Nine",
    "percheron": "Cherrier Percheron",
    "pessima": "Older Ibishu Pessima",
    "pickup": "Gavril D Series",
    "pigeon": "Ibishu Pigeon",
    "racetruck": "SP Dunekicker",
    "roamer": "Gavril Roamer",
    "rockbouncer": "SP Rockbasher",
    "sbr": "Hirochi SBR4",
    "starlander": "Hirochi Starlander",
    "scintilla": "Civetta Scintilla",
    "sunburst2": "Hirochi Sunburst",
    "us_semi": "Gavril T Series",
    "utv": "Hirochi Aurata",
    "van": "Gavril H Series",
    "vivace": "Cherrier FCV",
    "wendover": "Soliad Wendover",
    "wigeon": "Ibishu Wigeon",
    "wl40": "Hirochi WL-40"
}

SINGLE_LAYER_VARIANTS = {
    "vivace:ardente": True,
    "eu_trailers:s": True,
}


_USER_VARIANT_CACHE: dict = {"mtime": None, "data": {}}


def user_variant_info(carid: str, variant_suffix: str) -> dict:
    if not carid or not variant_suffix:
        return {}
    try:
        import json
        import os
        from core.settings import get_vehicles_dir
        path = os.path.join(get_vehicles_dir(), "added_vehicles.json")
        mtime = os.path.getmtime(path) if os.path.exists(path) else None
        if mtime != _USER_VARIANT_CACHE["mtime"]:
            data = {}
            if mtime is not None:
                with open(path, "r", encoding="utf-8") as f:
                    data = (json.load(f) or {}).get("__variants__", {}) or {}
            _USER_VARIANT_CACHE.update(mtime=mtime, data=data)
        info = _USER_VARIANT_CACHE["data"].get(
            f"{carid.strip().lower()}__{variant_suffix.strip().lower()}")
        return info if isinstance(info, dict) else {}
    except Exception as e:
        print(f"[WARNING] user_variant_info: {type(e).__name__}: {e}")
        return {}


def user_variant_suffixes(carid: str) -> list[str]:
    if not carid:
        return []
    user_variant_info(carid, "_")
    prefix = f"{carid.strip().lower()}__"
    return sorted(key[len(prefix):] for key in _USER_VARIANT_CACHE["data"]
                  if isinstance(key, str) and key.lower().startswith(prefix))


def is_single_layer_variant(carid: str, variant_suffix: str) -> bool:
    if not variant_suffix:
        return True
    key = f"{carid.lower()}:{variant_suffix.strip().lower()}"
    if key in SINGLE_LAYER_VARIANTS:
        return SINGLE_LAYER_VARIANTS[key]
    return bool(user_variant_info(carid, variant_suffix).get("single_layer", False))


REBADGE_VEHICLES = {
    "vivace:ardente": "Cherrier Ardente",
}


def get_rebadges_for(base_carid: str) -> dict:
    prefix = f"{base_carid.lower()}:"
    return {
        key[len(prefix):]: name
        for key, name in REBADGE_VEHICLES.items()
        if key.startswith(prefix)
    }


def is_rebadge_suffix(base_carid: str, suffix: str) -> bool:
    key = f"{base_carid.lower()}:{suffix.strip().lower()}"
    return key in REBADGE_VEHICLES


VARIANT_LABELS = {
    "eu_trailers:": "3-Axle Semi",
    "eu_trailers:s": "2-Axle Drawbar",
}


def get_variant_label(carid: str, suffix: str, default: str) -> str:
    key = f"{carid.lower()}:{(suffix or '').strip().lower()}"
    if key in VARIANT_LABELS:
        return VARIANT_LABELS[key]
    return user_variant_info(carid, suffix).get("label") or default
