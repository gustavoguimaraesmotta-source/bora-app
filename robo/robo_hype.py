"""Robô de tendências do Bora. Roda todo dia no GitHub Actions (grátis).

1. Coleta posts recentes: hashtags e criadores no Instagram, vídeos do YouTube,
   e links do TikTok que os usuários mandaram pelo app (Supabase).
2. Descobre de qual lugar cada post fala: @ do lugar, nome na legenda e, se houver
   chave, a IA do Gemini.
3. Calcula o índice de hype (0-100) e a variação da semana e grava data/hype.json.

Cada fonte só roda se a chave dela estiver configurada (GitHub > Settings > Secrets):
  IG_TOKEN, IG_USER_ID  -> Instagram Graph API
  YT_KEY                -> YouTube Data API
  GEMINI_KEY            -> Gemini API (plano grátis do Google AI Studio)
  SUPABASE_URL, SUPABASE_ANON_KEY -> links do TikTok enviados no app
Sem nenhuma chave, ele só recalcula o hype com o que já tem.
"""
import hashlib, json, math, os, re, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "robo", "config.json"), encoding="utf-8"))
PLACES = json.load(open(os.path.join(ROOT, "data", "places.json"), encoding="utf-8"))
EXTRAS_F = os.path.join(ROOT, "data", "extras.json")  # lugares que a base aberta não tem, achados pelo robô
FALTA_F = os.path.join(ROOT, "data", "faltando.json")  # citados nos posts mas ainda sem endereço
EXTRAS = json.load(open(EXTRAS_F, encoding="utf-8")) if os.path.exists(EXTRAS_F) else []
PLACES += EXTRAS
MENTIONS_F = os.path.join(ROOT, "data", "mentions.json")
VISTOS_F = os.path.join(ROOT, "data", "vistos.json")  # posts já analisados sem lugar: não gasta a IA de novo
HYPE_F = os.path.join(ROOT, "data", "hype.json")
NOW = datetime.now(timezone.utc)

# Supabase: URL e chave pública vêm do config.js do app (não são segredos)
_PUB = {}
try:
    _cfg = open(os.path.join(ROOT, "config.js"), encoding="utf-8").read()
    for _k, _envk in (("supabaseUrl", "SUPABASE_URL"), ("supabaseAnonKey", "SUPABASE_ANON_KEY")):
        _m = re.search(_k + r"\s*:\s*'([^']*)'", _cfg)
        if _m and _m.group(1):
            _PUB[_envk] = _m.group(1)
except OSError:
    pass


def ENV(k):
    v = (os.environ.get(k) or _PUB.get(k) or "").strip()
    if k == "IG_TOKEN" and v:  # colado com espaço/texto a mais: fica só a chave da Meta (começa com EAA)
        m = re.search(r"EAA[A-Za-z0-9]+", v)
        v = m.group(0) if m else v
        print("instagram: chave com", len(v), "caracteres")
    if k == "IG_USER_ID":
        v = re.sub(r"\D", "", v)
    return v or None


def get(url, params=None, timeout=30):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "bora-robo/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # mostra o motivo que a API deu (sem a URL, que tem a chave)
        try:
            err = json.loads(e.read().decode("utf-8")).get("error", {})
            motivo = f"{err.get('message', '')} (code {err.get('code')}, sub {err.get('error_subcode')})"
        except Exception:
            motivo = ""
        raise RuntimeError(f"HTTP {e.code}: {motivo}") from None


def post(url, body, timeout=60, headers=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9@ ]+", " ", s)


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00").replace("+0000", "+00:00"))


# ---------- índice de nomes pra achar o lugar no texto ----------
# Palavras comuns: um nome feito só delas ("Santa", "A Casa", "Café da Manhã") casaria com qualquer texto
COMMON = set("""a o as os de da do das dos e em no na nos nas com por para pra the and of bar bares cafe cafes
pizzaria pizzarias pizza restaurante restaurantes lanchonete boteco botequim padaria sorveteria hamburgueria
hamburguer hamburger burguer burger burgers bar e restaurante cafeteria choperia chopp espetinho acai doces doce
casa casarao santa santo sao bom boa bem gostoso sabor sabores manha tarde noite cozinha mesa quintal varanda
emporio cantina adega espaco point ponto praca rua esquina canto cantinho recanto mineiro mineira mineirinho
mercado feira sushi japones temaki pastel pastelaria churrasco churrascaria grill burgueria lanches lanche
gelato gelateria brunch bistro bistrot pub cervejaria cerveja beer drinks drink lounge club real rei rainha
ouro novo nova velho velha grande pequeno central centro brasil bh belo horizonte agua boca clube amigos
segredo vida amor familia sol lua estrela paraiso jardim arte brasa fogo lenha forno mais best top house fim
jose maria joao fe brigadeiro acaiteria brasileirao beverly hills garden prime gourmet delicia delicias
cidade horas 24 itatiaia estado minas gerais savassi lourdes funcionarios pampulha sion serra mangabeiras
tereza floresta prado gutierrez buritis castelo anchieta cruzeiro agostinho barro preto belvedere carmo
efigenia sagrada caicara eustaquio liberdade afonso pena contorno lagoinha sapucai estacao japao china
italia mexico portugal argentina""".split())
NAO_LUGAR = re.compile(r"\b(atacad\w*|supermercado|hipermercado|shopping|assai|carrefour|atacadao|verdemar|epa|"
                       r"drogaria|farmacia|posto|hotel|igreja|hospital|faculdade|universidade|escola|"
                       r"intercity|ibis|expo|expominas|minascentro|mineirao|arena|estadio|populares?|"
                       r"padaria|panificadora|supermercados?|mercado central|mercado novo|feira|"
                       r"mcdonald|burger king|outback|madero|starbucks|coco bambu|habib|subway|spoleto)\b")

# Redes e marcas grandes: vídeo sobre a marca não é sobre uma loja de BH
REDES = {"starbucks", "mcdonald s", "mcdonalds", "burger king", "subway", "outback", "cacau show", "kopenhagen", "bob s",
         "bobs", "habib s", "habibs", "spoleto", "giraffas", "madero", "kfc", "domino s", "dominos", "pizza hut",
         "china in box", "coco bambu", "chiquinho sorvetes", "brasil cacau", "the coffee", "frango assado",
         # nomes genéricos que dão falso positivo (não são lugar conhecido de BH)
         "na brasa", "the best", "sao jose", "brigadeiro", "acaiteria", "beverly hills", "pizza mais", "brasileirao"}

BY_IG = {p["ig"].lower(): p["k"] for p in PLACES if p.get("ig")}
_by_name = {}
for p in PLACES:
    n = re.sub(r"\s+", " ", norm(p["n"])).strip()
    _by_name.setdefault(n, []).append(p["k"])
NAMES = []
for n, ks in _by_name.items():
    words = n.split()
    if len(ks) > 3 or n in REDES:  # rede com muitas lojas: não dá pra saber de qual unidade o post fala
        continue
    if len(n) < 6 or all(w in COMMON for w in words):
        continue
    NAMES.append((re.compile(r"\b" + re.escape(n) + r"\b"), ks))

# Nome "de verdade" do lugar, sem o tipo: "Nimbos Bar" -> "nimbos", "Hamburgueria Django" -> "django".
# Os posts quase sempre falam só o nome curto (ou o @), então indexa ele também.
TIPOS = set("""bar bares hamburgueria hamburguer hamburger burger burgers burguer burgueria restaurante pizzaria
cafe cafeteria lanchonete lanches boteco botequim choperia pub bistro bistrot cozinha artesanal gourmet sushi temaki
japones japonesa shop house grill steakhouse e and & bh oficial delivery food smash doceria sorveteria gelateria
cervejaria brewery emporio espaco casa de da do""".split())


def nucleo(n):
    w = n.split()
    while w and w[0] in TIPOS:
        w.pop(0)
    while w and w[-1] in TIPOS:
        w.pop()
    return " ".join(w)


_by_core = {}
for n, ks in _by_name.items():
    c = nucleo(n)
    if c and c != n:
        _by_core.setdefault(c, set()).update(ks)
for c, ks in _by_core.items():
    if c in _by_name or c in REDES or len(ks) > 3:  # já é nome de outro lugar, ou ambíguo demais
        continue
    if len(c.replace(" ", "")) < 5 or all(w in COMMON or w in TIPOS for w in c.split()):
        continue
    NAMES.append((re.compile(r"\b" + re.escape(c) + r"\b"), sorted(ks)))
    _by_name.setdefault(c, sorted(ks))
# @ do lugar: o da base e o "compacto" do nome (ex.: @nimbos.bar, @nimbosbar, @nimbos_bh -> nimbos)
def compacto(s):
    s = re.sub(r"[^a-z0-9]", "", s.lower())
    for suf in ("oficial", "official", "delivery", "bh", "bhz", "beaga", "bar", "burger", "burguer", "hamburgueria", "restaurante", "pizzaria", "cafe"):
        if s.endswith(suf) and len(s) - len(suf) >= 4:
            s = s[: -len(suf)]
    return s


BY_HANDLE = {}
for c in list(_by_core) + list(_by_name):
    ks = _by_name.get(c) or sorted(_by_core.get(c, []))
    k = compacto(c)
    if len(k) >= 5 and len(ks) <= 3 and c not in REDES and not all(w in COMMON or w in TIPOS for w in c.split()):
        BY_HANDLE.setdefault(k, ks)


# o texto precisa falar de BH pra valer achar pelo nome (senão "São José" casa com vídeo de qualquer lugar)
BH_RX = re.compile(r"\b(bh|bhz|beaga|belo horizonte|belohorizonte|savassi|lourdes|funcionarios|santa tereza|pampulha|"
                   r"buritis|mangabeiras|santo agostinho|barro preto|santa efigenia|gutierrez|grajau|cidade nova|"
                   r"sion|anchieta|carmo|cruzeiro|mercado central|mercado novo|praca da liberdade|nova lima|contagem)\b")


def match(text, exige_bh=True):
    t = norm(text)
    found = set()
    for h in re.findall(r"@([a-z0-9_.]+)", (text or "").lower()):
        h = h.rstrip(".")
        if h in BY_IG:
            found.add(BY_IG[h])
        elif compacto(h) in BY_HANDLE:
            found.update(BY_HANDLE[compacto(h)])
    if not found and (not exige_bh or BH_RX.search(t)):
        for rx, ks in NAMES:
            if rx.search(t):
                found.update(ks)
    if len(found) > 3:  # texto genérico demais (lista de vários lugares): ignora pra não espalhar hype
        return set()
    return found


GEMINI = "https://generativelanguage.googleapis.com/v1beta"
_MODEL = []


def gemini_model():
    """O modelo de config.json se existir; senão o 'flash-lite' estável mais novo (maior cota grátis), ou o 'flash'."""
    if _MODEL:
        return _MODEL[0]
    req = urllib.request.Request(GEMINI + "/models?pageSize=1000", headers={"x-goog-api-key": ENV("GEMINI_KEY")})
    names = [m["name"].split("/")[-1] for m in json.loads(urllib.request.urlopen(req, timeout=30).read()).get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    pref = CFG.get("gemini_modelo")
    if pref and pref in names:
        pick = pref
    else:
        bad = ("image", "tts", "live", "audio", "preview", "exp", "thinking")
        stable = [n for n in names if "flash" in n and not any(b in n for b in bad)]
        flash = [n for n in stable if "lite" in n] or stable or [n for n in names if "flash" in n] or names

        def ver(n):
            m = re.search(r"(\d+(?:\.\d+)?)", n)
            return float(m.group(1)) if m else 0
        pick = sorted(flash, key=lambda n: (ver(n), "latest" in n), reverse=True)[0]
    _MODEL.append(pick)
    return pick


def gemini(prompt, json_out=False, tentativas=4):
    """Chama o Gemini; se o servidor estiver ocupado (429/5xx) ou demorar, espera e tenta de novo."""
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0}}
    if json_out:
        body["generationConfig"]["responseMimeType"] = "application/json"
    for n in range(tentativas):
        try:
            r = post(f"{GEMINI}/models/{gemini_model()}:generateContent", body,
                     headers={"x-goog-api-key": ENV("GEMINI_KEY")}, timeout=120)
            return r["candidates"][0]["content"]["parts"][0]["text"]
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or n == tentativas - 1:
                raise
        except (TimeoutError, OSError):
            if n == tentativas - 1:
                raise
        time.sleep(10 * (n + 1) ** 2)  # 10s, 40s, 90s


def lugar_por_nome(nome):
    """Nome dito pela IA -> lugar: primeiro o nome exato (até 3 lojas), depois a busca normal."""
    n = re.sub(r"\s+", " ", norm(nome)).strip()
    if n in REDES:
        return set()
    for chave in (n, nucleo(n)):  # "Nimbos Burger" -> "nimbos"
        if chave in REDES:
            return set()
        ks = _by_name.get(chave)
        if ks and len(ks) <= 3:
            return set(ks)
    k = compacto(n)
    if k in BY_HANDLE:
        return set(BY_HANDLE[k])
    return match(nome, exige_bh=False)


ANALISADOS = []  # ids que a IA leu de verdade (lote sem falha)
FALTANDO = []  # (nome dito pela IA, id do post) quando o lugar não está na base


def gemini_match(texts, lote_tam=15, max_lotes=20):
    """Pede pro Gemini o nome do lugar citado em cada legenda sem match direto."""
    if not ENV("GEMINI_KEY") or not texts:
        return {}
    out, ok, falhas, ditos = {}, 0, 0, []
    for i in range(0, min(len(texts), lote_tam * max_lotes), lote_tam):
        lote = texts[i:i + lote_tam]
        prompt = ("Cada texto abaixo é o título/legenda de um vídeo, post ou matéria sobre comida e bebida. Para cada um, liste "
                  "os nomes dos restaurantes, bares, cafés ou lanchonetes de " + CFG["cidade"] + " que ele mostra ou recomenda, "
                  "exatamente como escritos (até 10; num vídeo de lista, todos os da lista). Lista vazia se não citar um lugar "
                  "específico de " + CFG["cidade"] + ". Não invente nomes que não estão no texto. Responda só um JSON: lista de "
                  "objetos {\"i\": numero, \"lugares\": [nomes]}.\n\n" +
                  "\n".join(f"{j}: {re.sub(r'\s+', ' ', t)[:500]}" for j, (_, t) in enumerate(lote)))
        try:
            arr = json.loads(gemini(prompt, json_out=True))
            ok += 1
            ANALISADOS.extend(pid for pid, _ in lote)
            for o in arr:
                if not (isinstance(o, dict) and 0 <= int(o.get("i", -1)) < len(lote)):
                    continue
                nomes = o.get("lugares") or ([o["lugar"]] if o.get("lugar") else [])
                ks_post = set()
                for nome in nomes[:10]:
                    if not isinstance(nome, str):
                        continue
                    ks = lugar_por_nome(nome)
                    ditos.append(f"{nome}{' -> ok' if ks else ' (não está na base)'}")
                    ks_post |= ks
                    if not ks:
                        FALTANDO.append((nome, lote[int(o["i"])][0]))
                if ks_post:
                    out[lote[int(o["i"])][0]] = ks_post
        except Exception as e:  # cota ou formato: segue sem a IA
            falhas += 1
            print("gemini:", e)
        time.sleep(8)
    print(f"gemini: {ok} lotes ok, {falhas} com falha, {len(out)} lugares identificados pela IA")
    if ditos:
        print("gemini citou:", "; ".join(ditos[:30]))
    return out


# ---------- coletores ----------
def instagram():
    tok, uid = ENV("IG_TOKEN"), ENV("IG_USER_ID")
    if not (tok and uid):
        print("instagram: sem chave, pulando"); return []
    base = f"https://graph.facebook.com/{CFG['graph_versao']}"
    fields = "id,caption,permalink,timestamp,like_count,comments_count,media_type"
    posts = []
    # criadores primeiro: são poucas chamadas e o sinal mais forte (a Meta limita chamadas por hora)
    for user in CFG["instagram_criadores"]:
        try:
            q = f"business_discovery.username({user}){{media.limit(25){{{fields}}}}}"
            for m in get(f"{base}/{uid}", {"fields": q, "access_token": tok})["business_discovery"]["media"]["data"]:
                posts.append({"src": "ig", "id": m["id"], "t": m.get("timestamp"), "txt": m.get("caption") or "",
                              "url": m.get("permalink"), "eng": (m.get("like_count") or 0) + 2 * (m.get("comments_count") or 0),
                              "autor": user.lower()})
        except Exception as e:
            print("criador", user, e)
    for tag in CFG["instagram_hashtags"][:30]:
        try:
            hid = get(f"{base}/ig_hashtag_search", {"user_id": uid, "q": tag, "access_token": tok})["data"][0]["id"]
            for edge in ("recent_media", "top_media"):
                for m in get(f"{base}/{hid}/{edge}", {"user_id": uid, "fields": fields, "limit": 50, "access_token": tok}).get("data", []):
                    posts.append({"src": "ig", "id": m["id"], "t": m.get("timestamp"), "txt": m.get("caption") or "",
                                  "url": m.get("permalink"), "eng": (m.get("like_count") or 0) + 2 * (m.get("comments_count") or 0),
                                  "autor": None})
        except Exception as e:
            print("hashtag", tag, e)
    print("instagram:", len(posts), "posts")
    return posts


def youtube():
    key = ENV("YT_KEY")
    if not key:
        print("youtube: sem chave, pulando"); return []
    after = (NOW - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    vids = {}
    for q in CFG["youtube_buscas"]:
        try:
            r = get("https://www.googleapis.com/youtube/v3/search", {"part": "snippet", "q": q, "type": "video", "regionCode": "BR",
                    "relevanceLanguage": "pt", "publishedAfter": after, "maxResults": 50, "key": key})
            for it in r.get("items", []):
                s = it["snippet"]
                vids[it["id"]["videoId"]] = {"src": "yt", "id": it["id"]["videoId"], "t": s["publishedAt"],
                                             "txt": s["title"] + " " + s.get("description", ""), "autor": s["channelId"],
                                             "url": "https://youtu.be/" + it["id"]["videoId"], "eng": 0}
        except Exception as e:
            print("youtube", q, e)
    ids = list(vids)
    for i in range(0, len(ids), 50):
        try:
            for it in get("https://www.googleapis.com/youtube/v3/videos", {"part": "statistics", "id": ",".join(ids[i:i + 50]), "key": key})["items"]:
                st = it["statistics"]
                vids[it["id"]]["eng"] = int(st.get("likeCount", 0)) + 2 * int(st.get("commentCount", 0)) + int(st.get("viewCount", 0)) // 100
        except Exception as e:
            print("youtube stats", e)
    print("youtube:", len(vids), "vídeos")
    return list(vids.values())


def noticias():
    """Matérias e blogs pelo RSS do Google Notícias: grátis, sem chave."""
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime
    itens, corte = {}, NOW - timedelta(days=30)
    for q in CFG.get("noticias_buscas", []):
        try:
            url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
                {"q": q + " when:30d", "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"})
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (bora-robo)"})
            root = ET.fromstring(urllib.request.urlopen(req, timeout=30).read())
            for it in root.iter("item"):
                link, titulo = it.findtext("link") or "", it.findtext("title") or ""
                try:
                    t = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc)
                except Exception:
                    continue
                if not link or t < corte:
                    continue
                desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")
                fonte = it.findtext("source") or ""
                # tira o nome do veículo ("... - Itatiaia"): senão "Bar Itatiaia" ganha hype de toda matéria da rádio
                if len(fonte) >= 4:
                    titulo = titulo.replace(" - " + fonte, " ")
                    desc = desc.replace(fonte, " ")
                pid = "nw" + re.sub(r"\W", "", norm(titulo))[:60]  # mesma matéria em buscas diferentes = um item só
                itens[pid] = {"src": "nw", "id": pid, "t": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                              "txt": titulo + " " + desc, "autor": fonte or None, "url": link, "eng": 0}
        except Exception as e:
            print("noticias", q, e)
        time.sleep(1)
    print("notícias:", len(itens), "matérias")
    return list(itens.values())


def tiktok_links():
    url, key = ENV("SUPABASE_URL"), ENV("SUPABASE_ANON_KEY")
    if not (url and key):
        print("tiktok: sem supabase, pulando"); return []
    since = urllib.parse.quote((NOW - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    req = urllib.request.Request(f"{url}/rest/v1/links?select=id,place_k,url,created_at&created_at=gte.{since}",
                                 headers={"apikey": key, "Authorization": "Bearer " + key})
    rows = json.loads(urllib.request.urlopen(req, timeout=30).read())
    out = []
    for r in rows:
        autor = None
        try:  # oEmbed público do TikTok: título e autor, sem chave
            o = get("https://www.tiktok.com/oembed", {"url": r["url"]})
            autor = o.get("author_unique_id") or o.get("author_name")
        except Exception:
            pass
        out.append({"src": "tt", "id": "tt" + str(r["id"]), "t": r["created_at"], "txt": "", "url": r["url"],
                    "eng": 10, "autor": autor, "k": [r["place_k"]]})
    print("tiktok (usuários):", len(out), "links")
    return out


def fotos(hype):
    """Fotos recentes do Instagram do próprio lugar, para os lugares em alta."""
    tok, uid = ENV("IG_TOKEN"), ENV("IG_USER_ID")
    if not (tok and uid):
        return
    base = f"https://graph.facebook.com/{CFG['graph_versao']}"
    top = sorted((p for p in PLACES if p.get("ig") and str(p["k"]) in hype), key=lambda p: -hype[str(p["k"])]["hype"])
    for p in top[:CFG["fotos_top_lugares"]]:
        try:
            q = f"business_discovery.username({p['ig']}){{followers_count,media.limit(9){{media_url,thumbnail_url,permalink,media_type}}}}"
            bd = get(f"{base}/{uid}", {"fields": q, "access_token": tok})["business_discovery"]
            h = hype[str(p["k"])]
            h["seg"] = bd.get("followers_count")
            h["fotos"] = [{"u": m.get("thumbnail_url") or m.get("media_url"), "l": m["permalink"]}
                          for m in bd["media"]["data"] if (m.get("thumbnail_url") or m.get("media_url"))][:6]
        except Exception as e:
            print("fotos", p["ig"], e)


# ---------- índice ----------
def peso(m):
    """Post da semana vale 1; de 1 a 2 semanas, 0,5; mais velho (até 30 dias), 0,25."""
    d = (NOW - ts(m["t"])).days
    return 1 if d < 7 else 0.5 if d < 14 else 0.25


TEMA = [("burger", r"burg|hamb|smash"), ("pizza", r"pizz"), ("jap", r"sushi|japon|temaki|ramen|poke"),
        ("cafe", r"\bcafe\b|cafeteria|coffee|espresso"), ("doce", r"doce|sobremesa|gelato|sorvete|brigadeiro|bolo"),
        ("mex", r"mexican|taco|burrito"), ("brunch", r"brunch"), ("bar", r"\bbar\b|boteco|chopp|cerveja|drink")]


def temas(ms):
    """Categorias que os posts sobre o lugar mais citam (ex.: Nimbos é bar, mas o hype é do hambúrguer)."""
    cont = {}
    for m in ms:
        for c in m.get("c") or []:
            cont[c] = cont.get(c, 0) + 1
    return sorted(c for c, n in cont.items() if n >= max(1, len(ms) * 0.3)) or None


FATOR = {"pf": 0.35, "ls": 4}  # post do próprio lugar vale menos; ranking/premiação com fonte vale bem mais que 1 post


def criador(m):
    """Quem falou do lugar é outra pessoa (não o próprio perfil, nem ranking/pesquisa)."""
    a = m.get("autor") or ""
    return bool(a) and not a.startswith(("@", "lista:", "pesquisa:"))


def score(ms, w=lambda m: 1):
    # post/matéria de lista (vários lugares) vale metade pra cada lugar
    raw = sum(w(m) * FATOR.get(m["src"], 1) * (1 if len(m.get("k") or [1]) <= 1 else 0.5) * (math.log1p(m["eng"]) + 1) for m in ms)
    raw *= 1 + 0.3 * max(0, len({m["autor"] for m in ms if criador(m)}) - 1)
    if len(ms) == 1:  # um post só não é hype: precisa de vários falando
        raw *= 0.5
    return round(100 * (1 - math.exp(-raw / 12)))


def checar_chaves():
    """Mostra no log quais fontes estão ligadas e se a chave do Gemini responde."""
    print("fontes:", {"instagram": bool(ENV("IG_TOKEN") and ENV("IG_USER_ID")), "youtube": bool(ENV("YT_KEY")),
                      "gemini": bool(ENV("GEMINI_KEY")), "supabase": bool(ENV("SUPABASE_URL") and ENV("SUPABASE_ANON_KEY"))})
    if ENV("GEMINI_KEY"):
        try:
            resp = gemini("Responda só: ok").strip()[:20]
            print("gemini: chave OK, modelo", gemini_model(), "respondeu:", resp)
        except urllib.error.HTTPError as e:
            print("gemini: ERRO", e.code, e.read().decode("utf-8", "ignore")[:300])
        except Exception as e:
            print("gemini: ERRO:", e)


# ---------- lugares que faltam na base ----------
BBOX_BH = (-44.07, -20.06, -43.85, -19.77)  # oeste, sul, leste, norte
END_RX = re.compile(r"((?:rua|r\.|avenida|av\.|alameda|al\.|pra[cç]a|p[cç]\.|rodovia)\s+[^\n|•·,;]{3,60}?(?:,?\s*n?[º°.]?\s*\d{1,5})?)(?=$|[\n|•·;,-])", re.I)


def nominatim(q, nome=None):
    """Busca grátis no OpenStreetMap, só dentro de BH (1 pedido por segundo, como a política deles pede).
    Com nome: só aceita se o resultado for um estabelecimento com esse nome (não uma rua 'Rio Casca' pro bar 'Casca')."""
    time.sleep(1.2)
    r = get("https://nominatim.openstreetmap.org/search", {
        "format": "json", "limit": 3, "countrycodes": "br", "bounded": 1,
        "viewbox": f"{BBOX_BH[0]},{BBOX_BH[3]},{BBOX_BH[2]},{BBOX_BH[1]}", "q": q})
    for x in r or []:
        if nome:
            if x.get("class") in ("highway", "place", "boundary", "landuse", "railway"):
                continue
            achado = norm(x.get("display_name", "").split(",")[0])
            chaves = [w for w in norm(nucleo(norm(nome))).split() if len(w) >= 4 and w not in COMMON] or norm(nome).split()
            if not any(re.search(r"\b" + re.escape(w) + r"\b", achado) for w in chaves):
                continue
        return float(x["lat"]), float(x["lon"]), x.get("display_name", "")
    return None


def bio_instagram(handle):
    tok, uid = ENV("IG_TOKEN"), ENV("IG_USER_ID")
    if not (tok and uid):
        return None
    q = f"business_discovery.username({handle}){{name,username,biography,website}}"
    return get(f"https://graph.facebook.com/{CFG['graph_versao']}/{uid}", {"fields": q, "access_token": tok})["business_discovery"]


def localizar(e):
    """Acha o endereço: 1) OpenStreetMap pelo nome; 2) endereço escrito na bio do Instagram do lugar."""
    achou = nominatim(f"{e['nome']}, Belo Horizonte", nome=e['nome'])
    if achou:
        return achou + (None,)
    for h in e.get("handles", [])[:2]:
        try:
            bd = bio_instagram(h)
        except Exception as ex:
            print("descobrir: bio de", h, ex)
            continue
        bio = (bd or {}).get("biography") or ""
        for end in END_RX.findall(bio):
            achou = nominatim(f"{end.strip()}, Belo Horizonte")
            if achou:
                return achou + (bd.get("username") or h,)
    return None


def descobrir_lugares(novos, corte):
    """Junta os lugares que a IA citou e não estão na base; com 2+ posts, procura o endereço e põe no mapa."""
    falta = json.load(open(FALTA_F, encoding="utf-8")) if os.path.exists(FALTA_F) else {}
    by_id = {p["id"]: p for p in novos}
    for nome, pid in FALTANDO:
        chave = re.sub(r"\s+", " ", norm(nome)).strip()
        if len(chave) < 4 or chave in REDES or all(w in COMMON or w in TIPOS for w in chave.split()):
            continue
        if NAO_LUGAR.search(chave) or is_rede(chave):  # mercado, shopping, rede grande: não é lugar pra ir comer/beber
            continue
        p = by_id.get(pid)
        if not p:
            continue
        e = falta.setdefault(chave, {"nome": nome.strip(), "posts": [], "handles": []})
        if pid not in [x["id"] for x in e["posts"]]:
            e["posts"].append({"src": p["src"], "id": pid, "t": p["t"], "url": p["url"], "eng": p["eng"], "autor": p["autor"],
                               "c": sorted({cat for cat, rx in TEMA if re.search(rx, norm(p.get("txt") or ""))})})
        alvo = compacto(chave)
        for h in re.findall(r"@([a-z0-9_.]+)", (p.get("txt") or "").lower()):
            h = h.rstrip(".")
            if (compacto(h).startswith(alvo) or alvo.startswith(compacto(h))) and len(compacto(h)) >= 4 and h not in e["handles"]:
                e["handles"].append(h)
    # some quem não foi citado nos últimos 30 dias
    for e in falta.values():
        e["posts"] = [x for x in e["posts"] if ts(x["t"]) >= corte]
    falta = {k: e for k, e in falta.items() if e["posts"]}
    novas, achados, tentados = [], [], 0
    ja = {x["id"] for x in EXTRAS}
    for chave, e in sorted(falta.items(), key=lambda kv: -len(kv[1]["posts"])):
        if len(e["posts"]) < 2 or tentados >= 12:
            continue
        if e.get("tentou") and NOW - ts(e["tentou"]) < timedelta(days=7):
            continue
        tentados += 1
        e["tentou"] = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
        loc = localizar(e)
        if not loc:
            continue
        lat, lng, addr, ig = loc
        pid = "extra:" + chave
        if pid in ja:
            continue
        cont = {}
        for x in e["posts"]:
            for c in x["c"]:
                cont[c] = cont.get(c, 0) + 1
        cat = max(cont, key=cont.get) if cont else "bar"
        k = 900000 + int(hashlib.md5(chave.encode()).hexdigest(), 16) % 90000  # código fixo pro mesmo nome
        EXTRAS.append({"k": k, "id": pid, "n": e["nome"], "cat": cat, "lat": round(lat, 6), "lng": round(lng, 6),
                       "addr": addr.split(", Região")[0][:120], "ig": ig or (e["handles"][0] if e["handles"] else None),
                       "site": None, "tel": None, "conf": 0, "extra": True})
        for x in e["posts"]:
            novas.append({**x, "k": [k]})
        achados.append(e["nome"])
        e["posts"] = []  # já virou lugar: as menções foram pro mapa
    falta = {k: e for k, e in falta.items() if e["posts"]}
    json.dump(falta, open(FALTA_F, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(EXTRAS, open(EXTRAS_F, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    top = sorted(falta.items(), key=lambda kv: -len(kv[1]["posts"]))[:15]
    print("descobrir: novos no mapa:", achados or "nenhum", "| ainda sem endereço:",
          "; ".join(f"{e['nome']} ({len(e['posts'])})" for _, e in top))
    return novas


SUGERIDOS_F = os.path.join(ROOT, "data", "sugeridos.json")  # o que o robô já fez com cada sugestão do app
CAT_OK = {"burger", "bar", "jap", "pizza", "mex", "cafe", "brunch", "doce"}


def sugestoes():
    """Lugares que as pessoas sugerem no app: o robô confere se existe em BH (mapa ou bio do Instagram) e põe no mapa.
    Sugestão não dá hype: só faz o lugar aparecer; o hype vem dos posts."""
    url, key = ENV("SUPABASE_URL"), ENV("SUPABASE_ANON_KEY")
    if not (url and key):
        return
    feitos = json.load(open(SUGERIDOS_F, encoding="utf-8")) if os.path.exists(SUGERIDOS_F) else {}
    since = urllib.parse.quote((NOW - timedelta(days=60)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    try:
        req = urllib.request.Request(f"{url}/rest/v1/sugestoes?select=id,nome,ig,bairro,cat,created_at&created_at=gte.{since}&order=id",
                                     headers={"apikey": key, "Authorization": "Bearer " + key})
        rows = json.loads(urllib.request.urlopen(req, timeout=30).read())
    except Exception as e:
        print("sugestões: não li a tabela:", e)
        return
    ja = {x["id"] for x in EXTRAS}
    res, tentados = {}, 0
    for r in rows:
        sid = str(r["id"])
        st = feitos.get(sid, {})
        if st.get("fim") or st.get("tentativas", 0) >= 3 or tentados >= 15:
            continue
        nome = re.sub(r"\s+", " ", (r.get("nome") or "")).strip()[:80]
        chave = norm(nome).strip()
        ig = re.sub(r"[^a-z0-9_.]", "", (r.get("ig") or "").lower().lstrip("@")).strip(".")[:30] or None
        if len(chave) < 3 or chave in REDES or NAO_LUGAR.search(chave) or is_rede(chave):
            feitos[sid] = {"fim": "recusado"}
            continue
        if lugar_por_nome(nome) or (ig and ig in BY_IG):
            feitos[sid] = {"fim": "já no mapa"}
            continue
        if "extra:" + chave in ja:
            feitos[sid] = {"fim": "já no mapa"}
            continue
        tentados += 1
        st["tentativas"] = st.get("tentativas", 0) + 1
        bairro = (r.get("bairro") or "").strip()[:60]
        loc = nominatim(f"{nome}, {bairro}, Belo Horizonte", nome=nome) if bairro else None
        loc = (loc + (None,)) if loc else localizar({"nome": nome, "handles": [ig] if ig else []})
        if not loc:
            feitos[sid] = st
            res[nome] = "sem endereço"
            continue
        lat, lng, addr, ig2 = loc
        k = 900000 + int(hashlib.md5(chave.encode()).hexdigest(), 16) % 90000
        cat = r.get("cat") if r.get("cat") in CAT_OK else next((c for c, rx in TEMA if re.search(rx, chave)), "bar")
        EXTRAS.append({"k": k, "id": "extra:" + chave, "n": nome, "cat": cat, "lat": round(lat, 6), "lng": round(lng, 6),
                       "addr": addr.split(", Região")[0][:120], "ig": ig2 or ig, "site": None, "tel": None, "conf": 0,
                       "extra": True, "sug": True})
        ja.add("extra:" + chave)
        feitos[sid] = {"fim": "no mapa"}
        res[nome] = "no mapa"
    json.dump(feitos, open(SUGERIDOS_F, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(EXTRAS, open(EXTRAS_F, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("sugestões:", len(rows), "na tabela |", res or "nada novo")


def is_rede(chave):
    try:  # mesma lista de franquias do importador
        from importar_lugares import is_franquia
        if is_franquia(chave):
            return True
    except Exception:
        pass
    return any(chave == r or chave.startswith(r + " ") for r in REDES)


# ---------- pesquisa na web, como uma pessoa faria ----------
def gemini_busca(prompt, tentativas=3):
    """Gemini com a Busca Google ligada (grátis na cota do Gemini): acha listas, TikToks, posts e matérias, novos ou antigos."""
    body = {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0.2}}
    erro = None
    for modelo in modelos_busca():
        for n in range(tentativas):
            try:
                r = post(f"{GEMINI}/models/{modelo}:generateContent", body, headers={"x-goog-api-key": ENV("GEMINI_KEY")}, timeout=180)
                c = r["candidates"][0]
                txt = "".join(p.get("text", "") for p in c["content"]["parts"])
                fontes = [ch.get("web", {}).get("title", "") for ch in (c.get("groundingMetadata") or {}).get("groundingChunks", [])]
                return txt, fontes, modelo
            except urllib.error.HTTPError as e:
                erro = f"{modelo}: HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:300]}"
                if modelo not in _BUSCA_ERROS:
                    _BUSCA_ERROS.add(modelo)
                    print("pesquisa web: erro no", erro)
                if e.code not in (429, 500, 502, 503, 504) or "billing" in erro:
                    _BUSCA_RUINS.add(modelo)  # sem cota grátis de busca / não serve: nem tenta de novo
                    break
            except Exception as e:
                erro = f"{modelo}: {e}"
            time.sleep(15 * (n + 1))
    raise RuntimeError(erro)


_BUSCA_ERROS, _BUSCA_RUINS, _MODELOS = set(), set(), []


def modelos_busca():
    """Modelos 'flash' que existem hoje na conta (o Google aposenta modelos antigos), do mais novo pro mais velho."""
    if not _MODELOS:
        try:
            req = urllib.request.Request(GEMINI + "/models?pageSize=1000", headers={"x-goog-api-key": ENV("GEMINI_KEY")})
            names = [m["name"].split("/")[-1] for m in json.loads(urllib.request.urlopen(req, timeout=30).read()).get("models", [])
                     if "generateContent" in m.get("supportedGenerationMethods", [])]
        except Exception:
            names = []
        bad = ("image", "tts", "live", "audio", "exp", "thinking", "embedding")
        flash = [n for n in names if "flash" in n and not any(b in n for b in bad)]

        def ver(n):
            m = re.search(r"(\d+(?:\.\d+)?)", n)
            return float(m.group(1)) if m else 0
        flash.sort(key=lambda n: (ver(n), "lite" not in n, "preview" not in n), reverse=True)
        _MODELOS.extend(dict.fromkeys([gemini_model()] + flash[:4]))
        print("pesquisa web: modelos", _MODELOS)
    return [m for m in _MODELOS if m not in _BUSCA_RUINS]


def pesquisa_web():
    """Pesquisa todo dia coisas como 'top hambúrguer de BH TikTok' e 'hamburgueria nova BH'. Cada lugar citado vira uma
    menção da fonte 'web' (vale pela pesquisa, não por data do post); quem não está no mapa é localizado e entra."""
    if not ENV("GEMINI_KEY"):
        return []
    out, novos_mapa, sem_end, erros = [], [], [], 0
    ja = {x["id"] for x in EXTRAS}
    for cat, q in CFG.get("pesquisas_web", []):
        prompt = (f"Pesquise na internet (TikTok, Instagram, YouTube, blogs e matérias, de agora e dos últimos 2 anos): {q}. "
                  f"Quero os lugares de {CFG['cidade']} que mais aparecem nesses vídeos, posts e listas, os que a galera mais comenta "
                  "e os novos que estão bombando. Só lugares que existem e ficam em Belo Horizonte (ou Nova Lima). Sem redes grandes "
                  "nem franquias nacionais. Até 15, do mais citado pro menos. Responda SÓ um JSON, sem texto antes ou depois: "
                  "[{\"nome\": \"nome do lugar\", \"instagram\": \"@perfil ou null\", \"bairro\": \"bairro ou null\", "
                  "\"endereco\": \"rua e número ou null\", \"citacoes\": quantas fontes diferentes citam (número)}]")
        src = "web"
        try:
            if not modelos_busca():
                # sem cota grátis de busca: NÃO usa a memória da IA (testado em 06/12: inventou lugares e errou endereços)
                print("pesquisa web: busca do Google sem cota grátis nesta conta; pulando")
                break
            if modelos_busca():
                txt, fontes, modelo = gemini_busca(prompt)
            else:
                # busca do Google sem cota grátis: usa o que a IA já sabe dos lugares famosos (de graça), marcado à parte
                src, fontes, modelo = "ia", [], gemini_model()
                txt = gemini(f"Do que você sabe da internet (TikTok, Instagram, YouTube, blogs, matérias): {q}. "
                             f"Liste os lugares de {CFG['cidade']} mais famosos e comentados nesse tema, incluindo os que "
                             "viralizaram. Só lugares que você tem certeza que existem em Belo Horizonte (ou Nova Lima); "
                             "não invente. Sem redes grandes nem franquias nacionais. Até 15, do mais famoso pro menos. "
                             "Responda SÓ um JSON: [{\"nome\": \"...\", \"instagram\": \"@perfil ou null\", \"bairro\": "
                             "\"bairro ou null\", \"endereco\": \"rua e número ou null\", \"citacoes\": 1}]", json_out=True)
            m = re.search(r"\[.*\]", txt, re.S)
            arr = json.loads(m.group(0)) if m else []
        except Exception as e:
            erros += 1
            print("pesquisa web", q, "->", str(e)[:300])
            if erros >= 3:
                print("pesquisa web: muitos erros, parando")
                break
            continue
        tiktok = sum(1 for f in fontes if "tiktok" in f.lower())
        print(f"pesquisa web [{modelo}] {q}: {len(arr)} lugares, {len(fontes)} fontes ({tiktok} TikTok)")
        for pos, o in enumerate(arr[:15]):
            if not isinstance(o, dict) or not o.get("nome"):
                continue
            nome = re.sub(r"\s+", " ", str(o["nome"])).strip()[:80]
            chave = norm(nome).strip()
            if len(chave) < 3 or chave in REDES or NAO_LUGAR.search(chave) or is_rede(chave):
                continue
            ig = re.sub(r"[^a-z0-9_.]", "", str(o.get("instagram") or "").lower().lstrip("@")).strip(".")[:30] or None
            if ig in ("null", "none"):
                ig = None
            ks = lugar_por_nome(nome) or (({BY_IG[ig]}) if ig and ig in BY_IG else set())
            if not ks and ig and compacto(ig) in BY_HANDLE:
                ks = set(BY_HANDLE[compacto(ig)])
            if not ks:
                pid = "extra:" + chave
                k = 900000 + int(hashlib.md5(chave.encode()).hexdigest(), 16) % 90000
                if pid not in ja:
                    end, bairro = str(o.get("endereco") or "").strip(), str(o.get("bairro") or "").strip()
                    loc = None
                    if end and end.lower() != "null":
                        loc = nominatim(f"{nome}, {end}, Belo Horizonte", nome=nome)  # só vale se o mapa tiver o lugar com esse nome
                    if not loc and bairro and bairro.lower() != "null":
                        loc = nominatim(f"{nome}, {bairro}, Belo Horizonte", nome=nome)
                    loc = (loc + (None,)) if loc else localizar({"nome": nome, "handles": [ig] if ig else []})
                    if not loc:
                        sem_end.append(nome)
                        continue
                    lat, lng, addr, ig2 = loc
                    EXTRAS.append({"k": k, "id": pid, "n": nome, "cat": cat, "lat": round(lat, 6), "lng": round(lng, 6),
                                   "addr": (end if end and end.lower() != "null" else addr.split(", Região")[0])[:120],
                                   "ig": ig2 or ig, "site": None, "tel": None, "conf": 0, "extra": True})
                    ja.add(pid)
                    novos_mapa.append(nome)
                ks = {k}
            out.append({"src": src, "id": src + hashlib.md5((q + "|" + chave).encode()).hexdigest()[:16],
                        "t": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "url": "https://www.tiktok.com/search?q=" + urllib.parse.quote(nome + " bh"),
                        "eng": max(5, 80 - 6 * pos) * max(1, min(int(re.sub(r"\D", "", str(o.get("citacoes") or "1")) or 1), 5)),
                        "autor": "pesquisa:" + q, "k": sorted(ks), "c": [cat]})
        time.sleep(4)
    json.dump(EXTRAS, open(EXTRAS_F, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("pesquisa web:", len(out), "citações | novos no mapa:", novos_mapa or "nenhum", "| sem endereço:", sem_end or "nenhum")
    return out


# ---------- lugares bombados com fonte (data/curadoria.json) ----------
CURADORIA_F = os.path.join(ROOT, "data", "curadoria.json")
_FONTES = {}


def lugar_exato(nome):
    """Só nome igual: 'Nimbos' = 'Nimbos Bar', 'Sal15 Burger' = 'Sal15 Burger and Shop'; 'American Bulls' NÃO é 'American Burger'."""
    n = re.sub(r"\s+", " ", norm(nome)).strip()
    c = nucleo(n)
    for chave in (n, c):
        if chave and (_by_name.get(chave) or _by_core.get(chave)):
            ks = set(_by_name.get(chave) or _by_core.get(chave))
            if len(ks) <= 3:
                return ks
    ks = set()
    for nb, kk in _by_name.items():
        if nb.startswith(n + " ") or (len(c) >= 5 and nucleo(nb) == c):
            ks.update(kk)
    return ks if 0 < len(ks) <= 3 else set()


def peso_lista(fonte, pos):
    if fonte == "bf":  # top 50 do Brasil: quanto mais alto, mais vale
        return max(60, 420 - 10 * int(pos or 50))
    return {1: 300, 2: 200, 3: 150, 4: 100}.get(int(pos or 4), 80)


def perfil_instagram(handle):
    """Posts recentes do Instagram do próprio lugar: curtidas e comentários de verdade (business_discovery, grátis)."""
    tok, uid = ENV("IG_TOKEN"), ENV("IG_USER_ID")
    q = (f"business_discovery.username({handle}){{username,followers_count,biography,"
         "media.limit(10){id,like_count,comments_count,timestamp,permalink}}")
    return get(f"https://graph.facebook.com/{CFG['graph_versao']}/{uid}", {"fields": q, "access_token": tok})["business_discovery"]


def curadoria():
    """Cada lugar da lista com fonte vira: 1 menção 'ls' (ranking/matéria, renovada todo dia enquanto estiver na lista)
    + menções 'pf' (posts do próprio Instagram nos últimos 30 dias). Quem não está no mapa é conferido e entra."""
    if not os.path.exists(CURADORIA_F):
        return []
    cur = json.load(open(CURADORIA_F, encoding="utf-8"))
    _FONTES.update(cur.get("fontes", {}))
    fontes, out, novos_mapa, sem_end, perfis, erros_ig = cur.get("fontes", {}), [], [], [], 0, 0
    ja = {x["id"]: x for x in EXTRAS}
    by_k = {p["k"]: p for p in PLACES}
    ig_ok = bool(ENV("IG_TOKEN") and ENV("IG_USER_ID"))
    corte = NOW - timedelta(days=30)
    for e in cur.get("lugares", []):
        nome, cat, ig = e["nome"], e.get("cat", "bar"), (e.get("ig") or "").lower() or None
        chave = norm(nome).strip()
        if is_rede(chave):
            continue
        ks = (({BY_IG[ig]}) if ig and ig in BY_IG else set()) or lugar_exato(nome)
        pid = "extra:" + chave
        if not ks and pid in ja:
            ks = {ja[pid]["k"]}
        if not ks:
            loc = None
            if e.get("endereco"):  # endereço dado pela própria fonte (matéria/ranking): vale sem conferir o nome
                loc = nominatim(f"{e['endereco']}, Belo Horizonte")
                loc = (loc[0], loc[1], e["endereco"], None) if loc else None
            loc = loc or localizar({"nome": nome, "handles": [ig] if ig else []})
            if not loc:
                sem_end.append(nome)
                continue
            lat, lng, addr, ig2 = loc
            k = 900000 + int(hashlib.md5(chave.encode()).hexdigest(), 16) % 90000
            EXTRAS.append({"k": k, "id": pid, "n": nome, "cat": cat, "lat": round(lat, 6), "lng": round(lng, 6),
                           "addr": addr.split(", Região")[0][:120], "ig": ig2 or ig, "site": None, "tel": None,
                           "conf": 0, "extra": True})
            ja[pid] = EXTRAS[-1]
            novos_mapa.append(nome)
            ks = {k}
        ks = sorted(ks)
        f = fontes.get(e.get("fonte"), {})
        out.append({"src": "ls", "id": "ls" + hashlib.md5((str(e.get("fonte")) + "|" + chave).encode()).hexdigest()[:16],
                    "t": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), "url": f.get("url"), "eng": peso_lista(e.get("fonte"), e.get("pos")),
                    "autor": "lista:" + str(e.get("fonte")), "k": ks, "c": [cat]})
        # Instagram do lugar: o da lista ou o da base (só se for um lugar só)
        h = ig or (by_k[ks[0]].get("ig") if len(ks) == 1 and ks[0] in by_k else None)
        if not (h and ig_ok) or erros_ig >= 3:
            continue
        try:
            bd = perfil_instagram(h)
            perfis += 1
        except Exception as ex:
            erros_ig += 1 if "limit" in str(ex).lower() else 0
            print("curadoria: perfil", h, str(ex)[:150])
            continue
        for m in (bd.get("media") or {}).get("data", []):
            try:
                t = datetime.strptime(m["timestamp"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if t < corte:
                continue
            out.append({"src": "pf", "id": "pf" + str(m["id"]), "t": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "url": m.get("permalink"),
                        "eng": int(m.get("like_count") or 0) + 2 * int(m.get("comments_count") or 0),
                        "autor": "@" + h, "k": ks, "c": [cat]})
    json.dump(EXTRAS, open(EXTRAS_F, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("curadoria:", sum(1 for m in out if m["src"] == "ls"), "lugares com fonte |", perfis, "perfis lidos,",
          sum(1 for m in out if m["src"] == "pf"), "posts | novos no mapa:", novos_mapa or "nenhum", "| sem endereço:", sem_end or "nenhum")
    return out


def main():
    checar_chaves()
    try:
        sugestoes()
    except Exception as e:  # sugestão é bônus: não derruba o robô
        print("sugestões falhou:", e)
    mentions =json.load(open(MENTIONS_F, encoding="utf-8")) if os.path.exists(MENTIONS_F) else []
    vistos = json.load(open(VISTOS_F, encoding="utf-8")) if os.path.exists(VISTOS_F) else {}
    known = {m["id"] for m in mentions} | set(vistos)
    coletados = []
    for fonte in (instagram, youtube, noticias, tiktok_links):
        try:
            coletados += fonte()
        except Exception as e:  # uma fonte com problema não derruba as outras
            print(fonte.__name__, "falhou:", e)
    novos = [p for p in coletados if p["id"] not in known and p.get("t")]
    sem = []
    for p in novos:
        if "k" not in p:
            p["k"] = sorted(match(p["txt"]))
            if not p["k"] and p["txt"]:
                sem.append((p["id"], p["txt"]))
    g = gemini_match(sem)
    for p in novos:
        if p["id"] in g:
            p["k"] = sorted(g[p["id"]])
    for p in novos:
        if p["k"]:
            m = {k: p[k] for k in ("src", "id", "t", "url", "eng", "autor", "k")}
            m["c"] = sorted({cat for cat, rx in TEMA if re.search(rx, norm(p.get("txt") or ""))})  # do que o post fala
            mentions.append(m)
    corte = NOW - timedelta(days=30)
    try:
        mentions += descobrir_lugares(novos, corte)
    except Exception as e:  # descoberta é bônus: não derruba o robô
        print("descobrir lugares falhou:", e)
    try:
        cur = curadoria()
        if cur:  # a lista com fonte vale como está hoje: tira as menções de lista antigas antes de pôr as novas
            mentions = [m for m in mentions if m["src"] != "ls"]
        web = cur + pesquisa_web()
        if web:  # a pesquisa de hoje substitui a anterior: lugar que sumiu das listas perde o hype de web aos poucos
            idx = {m["id"]: m for m in mentions}
            for w in web:
                if w["id"] in idx:
                    idx[w["id"]].update(w)
                else:
                    mentions.append(w)
    except Exception as e:
        print("pesquisa web falhou:", e)
    mentions = [m for m in mentions if ts(m["t"]) >= corte]
    tpost = {p["id"]: p["t"] for p in novos}
    for pid in ANALISADOS:
        if pid in tpost and pid not in g:
            vistos[pid] = tpost[pid]
    vistos = {pid: t for pid, t in vistos.items() if ts(t) >= corte - timedelta(days=5)}
    json.dump(vistos, open(VISTOS_F, "w", encoding="utf-8"), separators=(",", ":"))
    print("menções novas com lugar:", sum(1 for p in novos if p["k"]), "| total 30 dias:", len(mentions))

    per = {}
    for m in mentions:
        for k in m["k"]:
            per.setdefault(str(k), []).append(m)
    hype = {}
    for k, ms in per.items():
        d = lambda m: (NOW - ts(m["t"])).days
        mv = [m for m in ms if m["src"] not in ("ls", "web")]  # ranking/lista é renovado todo dia: não entra no "subiu/caiu"
        w1 = [m for m in mv if d(m) < 7]
        w0 = [m for m in mv if 7 <= d(m) < 14]
        # hype = últimos 30 dias, com a semana atual pesando mais; delta = esta semana contra a anterior
        s1, s0 = score(w1), score(w0)
        cnt = lambda src: sum(1 for m in ms if m["src"] == src)
        hype[k] = {"hype": score(ms, peso), "delta": s1 - s0, "ig": cnt("ig"), "yt": cnt("yt"), "tt": cnt("tt"), "nw": cnt("nw"), "web": cnt("web"), "ls": cnt("ls"), "pf": cnt("pf"),
                   "listas": sorted({_FONTES.get(m["autor"][6:], {}).get("nome", "") for m in ms if m["src"] == "ls"} - {""}) or None,
                   "cr": len({m["autor"] for m in ms if criador(m)}),
                   "posts": [m["url"] for m in sorted(ms, key=lambda m: (-peso(m), -m["eng"])) if m.get("url")][:3],
                   "serie": [score([m for m in mv if 7 * i <= d(m) < 7 * (i + 1)]) for i in range(4)][::-1], "cats": temas(ms)}
    hype = {k: v for k, v in hype.items() if v["hype"] > 0 or v["delta"] != 0}
    fotos(hype)
    json.dump(mentions, open(MENTIONS_F, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump({"atualizado": NOW.isoformat(timespec="minutes"), "lugares": hype},
              open(HYPE_F, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("lugares com hype:", len(hype))


if __name__ == "__main__":
    main()
