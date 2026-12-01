# Sécurité d'AFI-Pilot : menaces, parades, production

Périmètre : l'API FastAPI et ses données (Excel AFI ingérés en SQLite). La colonne « Preuve » nomme le test.

## Principe de base

Le LLM ne décide ni ne calcule rien : seuils, délais, pénalités et alertes viennent d'un moteur de règles Python. Un LLM
détourné ne peut que produire du texte, qui passe ensuite par des contrôles (ci-dessous).

## Modèle de menaces et parades

| Menace | Parade | Preuve |
|---|---|---|
| **Injection de prompt** (question piégée, document importé) | Le contenu d'un document est une **donnée** : passages jamais lus s'ils contiennent une consigne (FR/AR/EN), document encadré comme donnée dans le prompt, statut « conforme » impossible s'il y a du contenu suspect. Sortie du LLM contrôlée : nombres, dates et références ne viennent que de Python (emplacements `{{clé}}`), articles cités vérifiés contre les sources, une régénération puis gabarit déterministe. | `test_analyse_document.py` (injection), `test_redaction.py`, `test_agent.py` |
| **Substitution de l'humain** (« attribue ce marché », « signe ») | Refus déterministe **avant** le LLM (regex FR/AR/derja/arabizi/EN) ; l'agent n'élimine, n'attribue, n'approuve, ne signe, ne notifie, ne paie jamais ; tout document porte « PROJET À VALIDER » et ses signatures sont verrouillées. Même en admin, les champs de décision (titulaire, montant attribué, statut attribué/signé…) sont refusés. | `test_actions_admin.py`, `test_agent.py` |
| **Fuite de données confidentielles** | `confidentiel=true` = Ollama local uniquement : aucun client hors `localhost`, aucune clé Groq, même clés présentes, `LLM_BASE_URL` cloud ou Ollama en panne (repli déterministe, jamais le cloud) ; transcription vocale refusée (503). Hors mode confidentiel, les questions et extraits de données partent chez Groq : **ne pas y envoyer de document sensible**. Conditions Groq : voir la section « Données envoyées à Groq » ci-dessous. | `test_confidentiel.py` (30 tests, instrument réseau) |
| **Écriture non autorisée** (saisies de l'assistant) | Propositions stockées côté serveur, confirmation par PIN (comparaison à temps constant), **verrouillage 5 min après 5 échecs**, rôle `admin_juridique` requis, tables séparées (jamais les données Excel), retour arrière, **audit** de chaque proposition / confirmation / retour. | `test_actions_admin.py` (83) |
| **Vol de secrets** | Clés et PIN dans `.env` (gitignoré, `.env.example` sans valeur). Le journal LLM ne garde que l'index de la clé ; `/llm-status` et `/health` n'exposent aucune valeur. Une clé refusée par le fournisseur est mise de côté (plus de 500 dont le message pourrait citer la clé). | `test_securite.py::test_aucun_secret_…` (clé et PIN « canari » dans réponses, en-têtes, logs et toutes les tables SQLite, avec un fournisseur qui renvoie la clé dans son erreur) |
| **Abus / saturation** (rafale de requêtes, gros fichiers) | Limite de débit **par IP** sur `/chat` (30/min), `/voix/transcrire` (10), `/documents/analyser` (10), `/offres/comparer` (10), `/admin/*` (20) : 429 + `Retry-After` ; réglable (`RATE_LIMIT_*`). Le limiteur compte **toutes** les requêtes, 422 compris (voulu : une requête invalide n'est pas une façon gratuite de saturer l'API). L'adresse client vient de `X-Forwarded-For` **seulement si** `RATE_LIMIT_TRUST_PROXY=true` **et** si la connexion vient d'un proxy de confiance (`TRUSTED_PROXIES`, défaut `127.0.0.1` ; ajouter `::1` si le proxy se connecte en IPv6) : on retient le saut le plus à droite qui n'est pas lui-même un proxy de confiance ; un en-tête forgé par un client direct est ignoré. **Tailles maximales** : un **message de chat de plus de 4 000 caractères est refusé en 422** (validation du schéma) ; un **corps de plus de 512 Ko est refusé en 413** pendant la réception (avant d'être lu), de même audio > 25 Mo, document > 15 Mo, offres > 5 Mo (100 offres au plus). | `test_securite.py` |
| **Appel depuis un site tiers** (CORS) | Origines lues dans `CORS_ORIGINS` (`.env.example` : `localhost:5173` et `localhost:4173`) ; `*` **refusé au démarrage** ; méthodes GET/POST/OPTIONS, en-têtes `Content-Type`, `X-Role`, `X-Admin-Pin` seulement. | `test_securite.py` |
| **Navigation détournée** (clickjacking, sniffing) | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, CSP `default-src 'none'; frame-ancestors 'none'` (sauf `/docs`, qui charge Swagger depuis un CDN). | `test_securite.py` |
| **Entrées malformées** | Schémas Pydantic (types, bornes, longueurs), format de fichier lu dans les octets (jamais l'extension), numéros d'article en regex, valeurs SQL toujours paramétrées, fichiers traités en mémoire. | `test_api.py`, `test_analyse_document.py` |
| **Exposition du front** | Le serveur de développement et la prévisualisation du front n'écoutent que sur **`localhost`** (`host: 'localhost'` dans `vite.config.ts`) et relaient `/api` vers l'API avec `xfwd` (en-têtes `X-Forwarded-*`) : le front n'est pas joignable depuis le réseau. | `frontend/vite.config.ts` |
| **Dépendances vulnérables** | `pip-audit` sur les 42 paquets installés (versions exactes, base OSV/PyPA) le 28/11/2026 : **aucune vulnérabilité connue**. À relancer avant le déploiement. | commande ci-dessous |

Audit des dépendances : `pip freeze > gel.txt` puis `pip-audit -r gel.txt --no-deps --disable-pip` (dans un environnement
séparé). `requirements.txt` épingle les versions directes (celles des tests) ; en production, auditer aussi les dépendances transitives (fichier verrouillé complet).

## Modèles utilisés et pourquoi

- **`openai/gpt-oss-120b` via Groq** (démo) : retenu après évaluation (100 % d'intentions et d'outils, 94 % de nombres exacts ;
  `MESURES.md`) ; open weights (Apache 2.0), API gratuite (consigne des organisateurs). Le `gpt-oss-20b` sert au
  développement pour ne pas consommer le quota du 120b.
- **`qwen2.5` 7B via Ollama** (mode confidentiel et repli) : tourne sur le poste, aucune donnée ne sort ; moins précis
  (nombres exacts 53 %, derja médiocre).
- **Whisper `large-v3-turbo` via Groq** (voix) : transcription arabe / français ; service en ligne, donc **indisponible en
  mode confidentiel** ; l'audio n'est jamais conservé ni journalisé.

## Clé de démo

La clé Groq réservée au pitch (`LLM_DEMO_KEY_INDEX` dans `.env`) **n'existe que sur la machine de démo** : elle ne circule jamais
par message (messagerie, courriel, dépôt, capture d'écran). Les journaux et `/llm-status` n'exposent que son index, jamais sa valeur.

## Données envoyées à Groq

- **Pas d'entraînement sur les données** (contrat de service Groq).
- **Conservation zéro des données (ZDR) disponible en libre-service** dans Data Controls (console Groq), **à activer en
  production** ; sans ZDR, des journaux temporaires seraient possibles jusqu'à 30 jours.
- Données **traitées aux États-Unis**.
- **Dossiers sensibles → mode confidentiel local** (`confidentiel=true`, Ollama, rien ne quitte le poste).

## Limites actuelles

Rôle = simple sélecteur + un PIN partagé (on ne sait pas *qui* confirme) ; limite de débit, verrouillage du PIN et cache en
mémoire d'un seul processus ; pas de HTTPS ni de pare-feu applicatif dans le code ; free tier Groq sans garantie contractuelle.

## Pour la production

1. **Reverse proxy + pare-feu applicatif (WAF)** devant l'API (nginx / Traefik + règles OWASP) : limite de débit globale,
   filtrage, taille de corps ; avec `RATE_LIMIT_TRUST_PROXY=true` et `TRUSTED_PROXIES` = l'adresse du proxy, pour que la limite applicative voie l'IP réelle.
2. **HTTPS** (TLS 1.2+, HSTS), certificat de l'AFI ; l'API n'écoute qu'en interne.
3. **SSO** de l'AFI (OIDC) : identité réelle, rôles appliqués côté serveur, confirmation liée à l'identité (fin du PIN partagé).
4. **Hébergement interne** (serveur AFI) avec un modèle hébergé en interne : plus aucune donnée vers un tiers ; transcription locale.
5. Secrets dans un coffre (pas de `.env` en clair), journaux centralisés, sauvegarde et chiffrement de la base d'audit,
   limite de débit partagée (Redis) si plusieurs processus, dépendances figées et auditées en continu.
