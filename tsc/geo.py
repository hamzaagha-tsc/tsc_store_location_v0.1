"""Pincode geocoding and the Leaflet map.

The old React app carried an eight-tier geocoding waterfall plus hand-maintained
coordinate correction tables, because its store coordinates were unreliable. The
stores API now supplies correct coordinates for every store and computes
distances server-side, so this module only has to locate the *searched* pincode.

Resolution order:
  1. exact store pincode match  (offline, free, most searches hit this)
  2. bundled offline area directory
  3. postalpincode.in + Nominatim geocoding of the post office
  4. city-centroid fallback
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import requests

from . import config, sources
from .stores import Store

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# City centroids, used only when nothing more precise resolves.
CITY_COORDS: dict[str, tuple[float, float]] = {
    "mumbai": (19.0760, 72.8777), "thane": (19.2183, 72.9781),
    "navi mumbai": (19.0330, 73.0297), "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946), "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090), "noida": (28.5355, 77.3910),
    "gurgaon": (28.4595, 77.0266), "gurugram": (28.4595, 77.0266),
    "ghaziabad": (28.6692, 77.4538), "faridabad": (28.4089, 77.3178),
    "pune": (18.5204, 73.8567), "chennai": (13.0827, 80.2707),
    "hyderabad": (17.3850, 78.4867), "kolkata": (22.5726, 88.3639),
    "ahmedabad": (23.0225, 72.5714), "surat": (21.1702, 72.8311),
    "jaipur": (26.9124, 75.7873), "lucknow": (26.8467, 80.9462),
    "kochi": (9.9312, 76.2673), "cochin": (9.9312, 76.2673),
    "visakhapatnam": (17.6868, 83.2185), "vizag": (17.6868, 83.2185),
    "coimbatore": (11.0168, 76.9558), "chandigarh": (30.7333, 76.7794),
    "bhubaneswar": (20.2961, 85.8245), "mysore": (12.2958, 76.6394),
    "mysuru": (12.2958, 76.6394), "indore": (22.7196, 75.8577),
    "guwahati": (26.1158, 91.7086), "patna": (25.5941, 85.1376),
    "nagpur": (21.1458, 79.0882), "vadodara": (22.3072, 73.1812),
    "rajkot": (22.3039, 70.8022), "nashik": (19.9975, 73.7898),
    "ludhiana": (30.9010, 75.8573), "madurai": (9.9252, 78.1198),
    "vijayawada": (16.5062, 80.6480), "guntur": (16.3067, 80.4365),
    "kanpur": (26.4499, 80.3319), "bhopal": (23.2599, 77.4126),
    "goa": (15.2993, 74.1240), "panaji": (15.4909, 73.8278),
    "salem": (11.6643, 78.1460), "tiruppur": (11.1085, 77.3411),
    "hubballi": (15.3647, 75.1240), "belgaum": (15.8497, 74.4977),
    "sangli": (16.8524, 74.5815), "kolhapur": (16.7050, 74.2433),
    "puducherry": (11.9416, 79.8083), "pondicherry": (11.9416, 79.8083),
    "vellore": (12.9165, 79.1325), "kakinada": (16.9891, 82.2475),
    "warangal": (17.9689, 79.5941), "karimnagar": (18.4386, 79.1288),
    "tirupati": (13.6288, 79.4192), "sambhajinagar": (19.8762, 75.3433),
    "aurangabad": (19.8762, 75.3433), "tiruchirappalli": (10.7905, 78.7047),
    "nanded": (19.1383, 77.3210), "ballari": (15.1394, 76.9214),
}


@lru_cache(maxsize=1)
def _area_directory() -> list[dict]:
    path = DATA_DIR / "pincode_areas.json"
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def states() -> list[str]:
    return [entry["state"] for entry in _area_directory()]


def areas_for_state(state: str) -> list[dict]:
    for entry in _area_directory():
        if entry["state"].lower() == (state or "").lower():
            return entry["areas"]
    return []


def clean_pincode(value: str) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())[:6]


def _nominatim(query: str) -> tuple[float, float] | None:
    try:
        response = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "json", "limit": 1},
            headers={"User-Agent": "TheSleepCompanyStoreLocator/3.0 (internal tool)"},
            timeout=8,
        )
        if response.status_code != 200:
            return None
        data = response.json()
        if not data:
            return None
        lat, lon = float(data[0]["lat"]), float(data[0]["lon"])
    except Exception:
        return None
    # Keep results inside the Indian bounding box.
    return (lat, lon) if 5 <= lat <= 39 and 60 <= lon <= 100 else None


def _prefix_centroid(pincode: str, store_list: list[Store] | None
                     ) -> tuple[float, float] | None:
    """Centroid of our own stores sharing this pincode's 3-digit prefix.

    A postal prefix covers roughly a city or district, so this is accurate
    enough to rank stores and, unlike the network lookups, cannot fail or be
    rate-limited. It needs no maintenance: it is derived from the store list.
    """
    prefix = pincode[:3]
    points = [
        (s.lat, s.lon) for s in (store_list or [])
        if s.lat and s.lon and s.pincode[:3] == prefix
    ]
    if not points:
        return None
    return (sum(p[0] for p in points) / len(points),
            sum(p[1] for p in points) / len(points))


def coords_for_pincode(pincode: str, store_list: list[Store] | None = None
                       ) -> tuple[float, float] | None:
    """Best-effort coordinates for a searched pincode."""
    pincode = clean_pincode(pincode)
    if len(pincode) != 6:
        return None

    # 1. Stores sitting on this exact pincode. Averaging them avoids making
    #    whichever store happens to be listed first a trivial 0.0 km winner.
    exact = [
        (s.lat, s.lon) for s in (store_list or [])
        if s.pincode == pincode and s.lat and s.lon
    ]
    if exact:
        return (sum(p[0] for p in exact) / len(exact),
                sum(p[1] for p in exact) / len(exact))

    # 2. Bundled offline directory.
    for entry in _area_directory():
        for area in entry["areas"]:
            if area["pincode"] == pincode:
                hit = _nominatim(f"{area['name']}, {entry['state']}, India")
                if hit:
                    return hit

    # 3. Postal API -> geocode the post office, then its district.
    offices = sources.lookup_pincode(pincode)
    if offices:
        office = offices[0]
        for query in (
            f"{office['city']}, {office['district']}, India",
            f"{office['district']}, {office['state']}, India",
        ):
            hit = _nominatim(query)
            if hit:
                return hit
        key = office["district"].lower().strip()
        if key in CITY_COORDS:
            return CITY_COORDS[key]

    # 4. Offline fallbacks, so a rate-limited or unreachable geocoder never
    #    leaves the search unrankable (pincode 110001 used to fail here).
    hit = _prefix_centroid(pincode, store_list)
    if hit:
        return hit

    offline_city = city_for_pincode(pincode).lower().strip()
    return CITY_COORDS.get(offline_city)


def city_for_pincode(pincode: str) -> str:
    """District/city name for a pincode, or '' when unknown."""
    pincode = clean_pincode(pincode)
    if len(pincode) != 6:
        return ""
    for entry in _area_directory():
        for area in entry["areas"]:
            if area["pincode"] == pincode:
                name = area["name"]
                if "(" in name and ")" in name:
                    return name[name.index("(") + 1: name.index(")")].strip()
                return entry["state"]
    offices = sources.lookup_pincode(pincode)
    return offices[0]["district"] if offices else ""


_CITY_ALIASES = [
    {"vizag", "visakhapatnam"}, {"bengaluru", "bangalore"},
    {"kochi", "cochin", "ernakulam"}, {"secunderabad", "hyderabad"},
    {"gurgaon", "gurugram"}, {"guwahati", "gauhati"},
    {"pondicherry", "puducherry"}, {"baroda", "vadodara"},
    {"calcutta", "kolkata"}, {"bombay", "mumbai"}, {"madras", "chennai"},
    {"mysore", "mysuru"}, {"sambhajinagar", "aurangabad"},
    {"trichy", "tiruchirappalli"}, {"hubli", "hubballi"},
]


def cities_equivalent(a: str, b: str) -> bool:
    norm_a = "".join(ch for ch in (a or "").lower() if ch.isalnum())
    norm_b = "".join(ch for ch in (b or "").lower() if ch.isalnum())
    if not norm_a or not norm_b:
        return False
    if norm_a == norm_b:
        return True
    return any(norm_a in group and norm_b in group for group in _CITY_ALIASES)


# --------------------------------------------------------------------------
# Map
# --------------------------------------------------------------------------

_MARKER_COLOURS = {
    "pincode": "#10b981",   # emerald - the searched point
    "nearest": "#f43f5e",   # rose    - best match
    "nearby": "#4f46e5",    # indigo  - within radius
}


def _pin_icon(colour: str, large: bool = False):
    import folium

    size = 36 if large else 30
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{colour}" '
        f'stroke="#fff" stroke-width="1.4" width="{size}" height="{size}">'
        '<path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7z'
        'm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z"/></svg>'
    )
    return folium.DivIcon(
        html=f'<div style="filter:drop-shadow(0 4px 6px rgba(0,0,0,.18))">{svg}</div>',
        icon_size=(size, size),
        icon_anchor=(size // 2, size),
    )


def render_map(origin: tuple[float, float] | None, pincode: str,
               nearest: Store | None, nearby: list[Store], height: int = 380):
    """Draw the Leaflet map. Returns False when there is nothing to plot."""
    import folium
    from streamlit_folium import st_folium

    points: list[tuple[float, float]] = []
    fmap = folium.Map(
        location=list(origin) if origin else [20.5937, 78.9629],
        zoom_start=11,
        tiles="OpenStreetMap",
        control_scale=False,
        zoom_control=True,
    )

    if origin:
        points.append(origin)
        folium.Marker(
            list(origin),
            icon=_pin_icon(_MARKER_COLOURS["pincode"], large=True),
            popup=folium.Popup(
                f"<b>Searched Pincode: {pincode}</b><br>"
                "<span style='font-size:11px;color:#64748b'>Your searched area</span>",
                max_width=240,
            ),
        ).add_to(fmap)

    def add(store: Store, kind: str) -> None:
        if not (store.lat and store.lon):
            return
        points.append((store.lat, store.lon))
        distance = f"{store.distance:.1f} km away<br>" if store.distance is not None else ""
        phone = (
            f"<a href='tel:{store.phone}' style='color:#4f46e5;font-weight:700'>"
            f"Call {store.phone}</a>" if store.phone else ""
        )
        folium.Marker(
            [store.lat, store.lon],
            icon=_pin_icon(_MARKER_COLOURS[kind], large=(kind == "nearest")),
            popup=folium.Popup(
                f"<b style='font-size:13px'>{store.display_name}</b>"
                f"<div style='font-size:11px;color:#64748b;margin:4px 0'>{store.address}</div>"
                f"<div style='font-size:11px'>{distance}{phone}</div>",
                max_width=260,
            ),
        ).add_to(fmap)

    if nearest:
        add(nearest, "nearest")
    for store in nearby:
        add(store, "nearby")

    if not points:
        return False

    if len(points) > 1:
        lats = [p[0] for p in points]
        lons = [p[1] for p in points]
        fmap.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(40, 40))

    st_folium(fmap, height=height, use_container_width=True,
              returned_objects=[], key=f"map_{pincode}_{len(points)}")
    return True
