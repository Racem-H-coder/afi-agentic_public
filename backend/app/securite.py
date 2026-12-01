"""API hardening, pure ASGI (no dependency): security headers, body size caps (413), per-IP rate limit (429).
Settings are read from the environment on every request (see .env.example)."""
import ipaddress
import os
import time
from collections import deque

from starlette.responses import JSONResponse

PREFIXE = "/api/marches"
KO = 1024
# Max body per route (bytes). The routes keep their own, more precise check (same value): this cap stops the
# request while it is still being received, before the framework buffers it in memory.
MARGE = 64 * KO
LIMITES_CORPS = {
    PREFIXE + "/voix/transcrire": 25 * 1024 * KO + MARGE,   # audio (Groq free tier: 25 MB per file)
    PREFIXE + "/documents/analyser": 15 * 1024 * KO + MARGE,  # PDF / DOCX / XLSX
    PREFIXE + "/offres/comparer": 5 * 1024 * KO,            # JSON or CSV / XLSX (100 offers at most)
}
CORPS_DEFAUT = 512 * KO  # every other body is small JSON (chat message <= 4000 characters + history)

# Rate-limit group per path prefix -> (environment variable, default requests per window)
GROUPES = [(PREFIXE + "/chat", "chat", 30), (PREFIXE + "/voix/transcrire", "voix", 10),
           (PREFIXE + "/documents/analyser", "docs", 10), (PREFIXE + "/offres/comparer", "offres", 10),
           (PREFIXE + "/admin/", "admin", 20)]

CSP = "default-src 'none'; frame-ancestors 'none'"  # an API serves JSON only; /docs (Swagger CDN) is left out
EN_TETES = [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
            (b"referrer-policy", b"no-referrer")]
SANS_CSP = ("/docs", "/redoc", "/openapi.json")


class CorpsTropGros(Exception):
    pass


def origines_cors() -> list[str]:
    """CORS_ORIGINS (comma-separated); default = the Vite dev server. A wildcard is refused at startup."""
    o = [x.strip() for x in os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if x.strip()]
    if any("*" in x for x in o):
        raise ValueError("CORS_ORIGINS ne peut pas contenir « * » : listez les origines autorisées.")
    return o


def _entier(nom: str, defaut: int) -> int:
    try:
        return int(os.environ.get(nom, ""))
    except ValueError:
        return defaut


def de_confiance(adresse: str) -> bool:
    """Is `adresse` one of TRUSTED_PROXIES (comma-separated IPs or CIDR ranges; default 127.0.0.1)?"""
    for p in os.environ.get("TRUSTED_PROXIES", "127.0.0.1").split(","):
        p = p.strip()
        if p and p == adresse:
            return True
        try:
            if p and ipaddress.ip_address(adresse) in ipaddress.ip_network(p, strict=False):
                return True
        except ValueError:
            pass
    return False


class Securite:
    # ponytail: sliding window in process memory (one worker); a shared store (Redis) or the reverse proxy
    # (nginx limit_req) when the API runs several workers.
    def __init__(self, app):
        self.app = app
        self.appels: dict[tuple, deque] = {}

    @staticmethod
    def _ip(scope) -> str:
        """Client address of the rate limit. X-Forwarded-For is read only if RATE_LIMIT_TRUST_PROXY is on AND the peer that
        opened the connection is a trusted proxy (TRUSTED_PROXIES, default 127.0.0.1); then the rightmost hop that is not
        itself a trusted proxy (what our proxy saw; hops added to the left by the client are never used)."""
        pair = (scope.get("client") or ("inconnue", 0))[0]
        if os.environ.get("RATE_LIMIT_TRUST_PROXY", "").lower() in ("1", "true", "on") and de_confiance(pair):
            sauts = [x.strip() for k, v in scope["headers"] if k == b"x-forwarded-for"
                     for x in v.decode("latin-1").split(",") if x.strip()]
            for x in reversed(sauts):
                if not de_confiance(x):
                    return x
            return sauts[0] if sauts else pair  # every hop is one of our proxies: the leftmost is the client
        return pair

    def _limite(self, scope) -> int | None:
        """Seconds to wait if this request exceeds its group's limit, else None."""
        if os.environ.get("RATE_LIMIT", "on").lower() in ("off", "0", "false") or scope["method"] == "OPTIONS":
            return None
        chemin = scope["path"]
        for prefixe, groupe, defaut in GROUPES:
            if chemin.startswith(prefixe):
                break
        else:
            return None
        n, fenetre = _entier(f"RATE_LIMIT_{groupe.upper()}", defaut), _entier("RATE_LIMIT_WINDOW_S", 60)
        t = time.monotonic()
        file = self.appels.setdefault((groupe, self._ip(scope)), deque())
        while file and file[0] <= t - fenetre:
            file.popleft()
        if len(file) >= n:
            return max(1, int(file[0] + fenetre - t) + 1) if file else fenetre
        file.append(t)
        if len(self.appels) > 10_000:  # forget the IPs whose window is empty
            self.appels = {k: v for k, v in self.appels.items() if v and v[-1] > t - fenetre}
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        csp = not scope["path"].startswith(SANS_CSP)
        debut = False

        async def envoyer(msg):
            nonlocal debut
            if msg["type"] == "http.response.start":
                debut = True
                msg = {**msg, "headers": [*msg["headers"], *EN_TETES, *([(b"content-security-policy", CSP.encode())] if csp else [])]}
            await send(msg)

        async def repondre(code: int, detail: str, **entetes):
            await JSONResponse({"detail": detail}, status_code=code, headers=entetes)(scope, receive, envoyer)

        attente = self._limite(scope)
        if attente is not None:
            return await repondre(429, "trop de requêtes : réessayez dans quelques instants.", **{"Retry-After": str(attente)})
        maxi = LIMITES_CORPS.get(scope["path"], CORPS_DEFAUT)
        message = f"corps de requête trop volumineux ({maxi // (1024 * KO) or '< 1'} Mo au plus)."
        for k, v in scope["headers"]:
            if k == b"content-length" and v.isdigit() and int(v) > maxi:
                return await repondre(413, message)
        recus = 0

        async def recevoir():
            nonlocal recus
            msg = await receive()
            recus += len(msg.get("body", b"")) if msg["type"] == "http.request" else 0
            if recus > maxi:  # chunked body without a Content-Length, or a lying one
                raise CorpsTropGros
            return msg

        try:
            await self.app(scope, recevoir, envoyer)
        except CorpsTropGros:
            if not debut:
                await repondre(413, message)
