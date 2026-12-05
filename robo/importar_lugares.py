"""Importa restaurantes, bares e afins reais de Belo Horizonte da base aberta Overture Maps.

Grátis, sem chave. Roda no GitHub Actions (ver .github/workflows/importar-lugares.yml)
e grava data/places.json, que o app lê.
"""
import json, os, re, subprocess, sys, unicodedata

BBOX = "-44.07,-20.06,-43.85,-19.77"  # Belo Horizonte (oeste, sul, leste, norte)
MIN_CONF = 0.5

# categoria do Overture -> categoria do app
CATS = {
    "burger": {"burger_restaurant", "hamburger_restaurant"},
    "bar": {"bar", "pub", "sports_bar", "cocktail_bar", "beer_bar", "wine_bar", "brewery", "lounge",
            "beer_garden", "dive_bar", "gastropub", "brewpub", "speakeasy", "hookah_bar", "tiki_bar", "karaoke"},
    "jap": {"japanese_restaurant", "sushi_restaurant", "ramen_restaurant", "izakaya", "poke_restaurant"},
    "pizza": {"pizza_restaurant", "pizzeria"},
    "mex": {"mexican_restaurant", "tex_mex_restaurant", "taco_restaurant"},
    "cafe": {"cafe", "coffee_shop", "coffee_roastery", "tea_room", "coffee_and_tea"},
    "brunch": {"breakfast_and_brunch_restaurant", "brunch_restaurant", "breakfast_restaurant"},
    "doce": {"ice_cream_shop", "dessert_shop", "desserts", "gelato", "patisserie_cake_shop", "chocolatier",
             "frozen_yogurt_shop", "donuts", "acai_bowls", "candy_store", "cupcake_shop"},
}
LOOKUP = {oc: app for app, s in CATS.items() for oc in s}


def as_obj(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


def first(v):
    v = as_obj(v)
    if isinstance(v, list):
        return v[0] if v else None
    return v


def ig_handle(socials, websites):
    for u in (as_obj(socials) or []) + (as_obj(websites) or []):
        m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", str(u))
        if m and m.group(1).lower() not in {"p", "reel", "explore", "accounts"}:
            return m.group(1).rstrip(".")
    return None




def main(src="places.geojson", out="data/places.json"):
    if not os.path.exists(src):
        subprocess.run(["overturemaps", "download", f"--bbox={BBOX}", "-f", "geojson", "--type=place", "-o", src], check=True)
    with open(src, encoding="utf-8") as f:
        feats = json.load(f)["features"]
    print("lugares no recorte:", len(feats))
    places, seen = [], set()
    for ft in feats:
        p = ft.get("properties", {})
        cats = as_obj(p.get("categories")) or {}
        prim = cats.get("primary") if isinstance(cats, dict) else None
        alts = (cats.get("alternate") or []) if isinstance(cats, dict) else []
        basic = p.get("basic_category")
        app = LOOKUP.get(prim) or LOOKUP.get(basic) or next((LOOKUP[a] for a in alts if a in LOOKUP), None)
        if not app:
            continue
        if (p.get("confidence") or 0) < MIN_CONF:
            continue
        names = as_obj(p.get("names")) or {}
        name = names.get("primary") if isinstance(names, dict) else None
        if not name:
            continue
        lng, lat = ft["geometry"]["coordinates"][:2]
        key = (unicodedata.normalize("NFKD", name).lower(), round(lat, 4), round(lng, 4))
        if key in seen:
            continue
        seen.add(key)
        addr = first(p.get("addresses")) or {}
        places.append({
            "id": p.get("id") or ft.get("id"),
            "n": name.strip(),
            "cat": app,
            "lat": round(lat, 6), "lng": round(lng, 6),
            "addr": (addr.get("freeform") if isinstance(addr, dict) else None),
            "ig": ig_handle(p.get("socials"), p.get("websites")),
            "site": first(p.get("websites")),
            "tel": first(p.get("phones")),
            "conf": round(p.get("confidence") or 0, 2),
        })
    places.sort(key=lambda x: (-x["conf"], x["n"]))
    for i, pl in enumerate(places, 1):
        pl["k"] = i  # id curto usado pelo app e pelo robô
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in places) + "\n]\n")
    by = {}
    for x in places:
        by[x["cat"]] = by.get(x["cat"], 0) + 1
    print("gravados:", len(places), by, "com instagram:", sum(1 for x in places if x["ig"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
