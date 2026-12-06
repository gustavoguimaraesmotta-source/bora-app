"""Importa restaurantes, bares e afins reais de Belo Horizonte da base aberta Overture Maps.

Grátis, sem chave. Roda no GitHub Actions (ver .github/workflows/importar-lugares.yml)
e grava data/places.json, que o app lê.
"""
import json, os, re, subprocess, sys, unicodedata

BBOX = "-44.07,-20.06,-43.85,-19.77"  # Belo Horizonte (oeste, sul, leste, norte)
MIN_CONF = 0.5

# categoria do Overture -> categoria do app
CATS = {
    "burger": {"burger_restaurant", "hamburger_restaurant", "burgers"},
    "bar": {"bar", "pub", "sports_bar", "cocktail_bar", "beer_bar", "wine_bar", "brewery", "lounge",
            "beer_garden", "dive_bar", "gastropub", "brewpub", "speakeasy", "hookah_bar", "tiki_bar", "karaoke"},
    "jap": {"japanese_restaurant", "sushi_restaurant", "ramen_restaurant", "izakaya", "poke_restaurant", "japanese", "sushi"},
    "pizza": {"pizza_restaurant", "pizzeria", "pizza"},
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




def cat_candidates(p):
    """Todas as categorias que o Overture der (formato antigo 'categories' e novo 'taxonomy')."""
    out = []
    for field in ("categories", "taxonomy"):
        c = as_obj(p.get(field))
        if isinstance(c, dict):
            out.append(c.get("primary"))
            for k in ("hierarchy", "alternate", "alternates"):
                v = as_obj(c.get(k)) or []
                out.extend(v if isinstance(v, list) else [v])
        elif isinstance(c, str):
            out.append(c)
    out.append(p.get("basic_category"))
    return [str(x) for x in out if x]


def pick_cat(cands):
    # a categoria mais específica primeiro (hambúrguer antes de "bar"/"cafe" genéricos)
    for x in cands:
        if x in LOOKUP and x not in ("bar", "cafe"):
            return LOOKUP[x]
    return next((LOOKUP[x] for x in cands if x in LOOKUP), None)


# Franquias, redes e fast food: o app é só pra lugares locais de BH
FRANQUIAS = set("""mcdonalds|mc donalds|burger king|bobs|habibs|subway|kfc|popeyes|giraffas|spoleto|china in box|pizza hut|
dominos|dominos pizza|starbucks|cacau show|kopenhagen|brasil cacau|chocolates brasil cacau|havanna|outback|
outback steakhouse|madero|jeronimo|coco bambu|applebees|abbraccio|fogo de chao|olive garden|chiquinho sorvetes|
sodie doces|amor aos pedacos|the best acai|oakberry|kalzone|divino fogao|ragazzo|casa do pao de queijo|rei do mate|
frans cafe|nespresso|montana grill|griletto|vivenda do camarao|gendai|koni|koni store|yogoberry|milky moo|mr cheney|
the fifties|johnny rockets|hard rock cafe|tgi fridays|patroni|lugano|chocolates lugano|dengo|bacio di latte|
mais1 cafe|mais 1 cafe|cheirin bao|cheirinho bao|dunkin|dunkin donuts|krispy kreme|cinnabon|taco bell|wendys|
carls jr|bullguer|china box|pizza prime|ofner|bauducco""".replace("\n", "").split("|"))
# Não conta repetição de nome: "Bar do João" são bares diferentes, e casas de BH com várias unidades continuam.


def name_key(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s.replace("'", ""))).strip()


NOME_CAT = [("burger", r"burg|hamb|smash"), ("pizza", r"pizz"), ("jap", r"sushi|japon|temaki|ramen|izakaya|poke"),
            ("cafe", r"\bcaf[eé]|coffee|cafeteria"), ("doce", r"doce|gelat|sorvet|brigadeir|confeitar|a[cç]a[ií]"),
            ("mex", r"mexic|taco|burrito"), ("brunch", r"brunch"), ("bar", r"\bbar\b|boteco|botequim|choperia|pub\b|cervej")]


def extra_cats(cands, name, principal):
    """Outras categorias do lugar (ex.: Nimbos é bar e também hamburgueria), pela base e pelo nome."""
    s = {LOOKUP[c] for c in cands if c in LOOKUP}
    s |= {cat for cat, rx in NOME_CAT if re.search(rx, name, re.I)}
    s.discard(principal)
    return sorted(s) or None


def is_franquia(name):
    k = name_key(name)
    return any(k == f or k.startswith(f + " ") for f in FRANQUIAS)


def is_chain_brand(p):
    b = as_obj(p.get("brand"))
    if isinstance(b, dict):
        if b.get("wikidata"):  # marca conhecida nacional/internacional
            return True
    return False


def main(src="places.geojson", out="data/places.json"):
    if not os.path.exists(src):
        subprocess.run(["overturemaps", "download", f"--bbox={BBOX}", "-f", "geojson", "--type=place", "-o", src], check=True)
    with open(src, encoding="utf-8") as f:
        feats = json.load(f)["features"]
    print("lugares no recorte:", len(feats))
    if feats:
        print("campos de exemplo:", sorted(feats[0].get("properties", {}).keys()))
    # mantém o código curto (k) de cada lugar entre importações: salvos, avaliações e votos dependem dele
    old = {}
    if os.path.exists(out):
        try:
            old = {x["id"]: x["k"] for x in json.load(open(out, encoding="utf-8"))}
        except Exception:
            old = {}
    next_k = max(old.values(), default=0) + 1
    places, seen, miss, fora = [], set(), {}, {}
    # diagnóstico: como a base aberta registra lugares que deveriam estar no app
    procurar = os.environ.get("PROCURAR", "nimbos|zonzo|juicy|foraster|ferris|sal 15")
    for ft in feats:
        p = ft.get("properties", {})
        nm = (as_obj(p.get("names")) or {}).get("primary") if isinstance(as_obj(p.get("names")), dict) else None
        if nm and re.search(procurar, nm, re.I):
            print("ACHADO:", nm, "| conf", p.get("confidence"), "| cats", cat_candidates(p)[:6], "| brand", bool(is_chain_brand(p)))
    for ft in feats:
        p = ft.get("properties", {})
        cands = cat_candidates(p)
        app = pick_cat(cands)
        if not app and any(w in " ".join(cands) for w in ("restaurant", "fast_food", "food", "bar", "pub")):
            # restaurante genérico / fast food com nome que diz o que é (ex.: "Hamburgueria X", "X Burger")
            nm0 = (as_obj(p.get("names")) or {}).get("primary") if isinstance(as_obj(p.get("names")), dict) else ""
            app = next((cat for cat, rx in NOME_CAT if re.search(rx, nm0 or "", re.I)), None)
        if not app:
            if any(w in " ".join(cands) for w in ("restaurant", "food", "bar", "cafe", "dessert")):
                miss[cands[0]] = miss.get(cands[0], 0) + 1
            continue
        if (p.get("confidence") or 0) < MIN_CONF:
            continue
        names = as_obj(p.get("names")) or {}
        name = names.get("primary") if isinstance(names, dict) else None
        if not name:
            continue
        # fast food de rede sai pela lista/marca; hamburgueria local marcada como "fast food" na base continua
        if is_franquia(name) or is_chain_brand(p):
            fora["franquia/fast food"] = fora.get("franquia/fast food", 0) + 1
            continue
        lng, lat = ft["geometry"]["coordinates"][:2]
        key = (unicodedata.normalize("NFKD", name).lower(), round(lat, 4), round(lng, 4))
        if key in seen:
            continue
        seen.add(key)
        addr = first(p.get("addresses")) or {}
        pid = p.get("id") or ft.get("id")
        if pid in old:
            k = old[pid]
        else:
            k, next_k = next_k, next_k + 1
        places.append({
            "k": k, "id": pid, "n": name.strip(), "cat": app, "cats": extra_cats(cands, name, app),
            "lat": round(lat, 6), "lng": round(lng, 6),
            "addr": (addr.get("freeform") if isinstance(addr, dict) else None),
            "ig": ig_handle(p.get("socials"), p.get("websites")),
            "site": first(p.get("websites")),
            "tel": first(p.get("phones")),
            "conf": round(p.get("confidence") or 0, 2),
        })
    print("fora do app:", fora)
    places.sort(key=lambda x: x["k"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in places) + "\n]\n")
    by = {}
    for x in places:
        by[x["cat"]] = by.get(x["cat"], 0) + 1
    print("gravados:", len(places), by, "com instagram:", sum(1 for x in places if x["ig"]))
    print("categorias de comida sem correspondência (top 25):", sorted(miss.items(), key=lambda x: -x[1])[:25])


if __name__ == "__main__":
    main(*sys.argv[1:])
