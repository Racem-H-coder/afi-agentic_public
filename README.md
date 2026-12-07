# AFI-Pilot — Assistant IA pour le cycle de vie des marchés publics

**Préparer, suivre et expliquer les marchés publics avec des calculs traçables et une décision humaine.**

AFI-Pilot est un prototype développé pour le **hackathon ESPRIT × AFI**, thème 2. Il accompagne la passation, le suivi d'exécution et le pilotage de la Direction Générale : règles explicites, sources citées, tableaux de bord et projets de documents à valider.

Le corpus porte sur le décret tunisien n° 2014-1039, consolidé avec le décret 2018-416. Le projet ne constitue pas une validation juridique de la réglementation actuellement applicable, ni un système habilité à décider d'un marché public.

[Démarrage synthétique](#démarrage-sur-données-synthétiques) · [Architecture](#architecture) · [Configuration](#modèles-et-voix) · [Tests](#tests-et-vérifications) · [Sécurité](#sécurité-confidentialité-et-limites)

## Fonctions principales

| Espace | Apport |
|---|---|
| Cockpit DG | Indicateurs, alertes, échéances, criticité détaillée et synthèse de suivi. |
| Préparation et passation | Contrôles de procédure et de seuil, commissions et fiche de préparation. |
| Exécution | Pénalités, avenants, variations et suivi d'avancement. |
| Assistant | Questions en français, arabe, tunisien, arabizi et anglais ; contexte de dialogue, précisions et sources étiquetées. |
| Documents et offres | Champs extraits de PDF, DOCX ou XLSX, passages justificatifs et comparaison informative. Aucun OCR intégré pour les PDF scannés. |
| Projets de documents | Fiches, PV, avenants et notes portant **« PROJET À VALIDER »**. |
| Audit | Questions, outils, sources, signalements et traçabilité des propositions de saisie. |

**La décision reste humaine.** Le logiciel ne doit ni éliminer une offre, ni attribuer, approuver, signer, notifier ou payer un marché. Les champs de décision sont exclus des saisies proposées par l'assistant.

## Architecture

```mermaid
flowchart TD
    UI[React / TypeScript : cockpit, simulateurs, assistant] --> API[API FastAPI]
    API --> GUARD[Périmètre et non-substitution]
    GUARD --> ROUTE[Intentions et paramètres : lexique, règles, LLM facultatif]
    ROUTE --> RULES[Moteur de règles Python]
    RULES --> DATA[(SQLite : données ingérées et audit)]
    ROUTE --> CORPUS[Recherche BM25 dans le corpus juridique]
    RULES --> RESULT[Résultat, formule, entrées et sources]
    CORPUS --> RESULT
    RESULT --> TEXT[Gabarits ou rédaction LLM contrôlée]
    TEXT --> UI
```

Le chat, les simulateurs, le cockpit et les documents réutilisent `backend/app/marches/rules/`. Les calculs métier sont exécutés en Python ; le LLM peut aider au classement d'intention, à l'extraction et à la rédaction. Les sorties sont contrôlées, notamment sur les valeurs et références.

Les réponses distinguent **Réglementaire**, **Contractuel**, **Interne AFI** et **Indicatif**. Les scores de criticité et hypothèses internes ne sont pas des obligations légales.

**Stack :** Python, FastAPI, Pydantic, pandas / openpyxl, SQLite, BM25, client OpenAI-compatible pour Groq ou Ollama ; React 19, TypeScript, Vite 8, Tailwind CSS et Recharts.

## Démarrage sur données synthétiques

Ce parcours génère des fichiers fictifs. Il ne nécessite ni Excel interne de l'AFI, ni clé API, ni modèle local.

Prérequis : Git, **Python 3.13+** (3.13 utilisé au développement), **Node.js 22.12+** et npm. Commandes pour **PowerShell** ; sous Linux/macOS, adapter les chemins et la syntaxe des variables.

### 1. Installer et préparer l'API

```powershell
git clone https://github.com/Racem-H-coder/afi-agentic_public.git
cd afi-agentic_public
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Copy-Item .env.example .env

cd backend
..\.venv\Scripts\python.exe scripts/donnees_synthetiques.py data/synthetique/raw
$env:AFI_RAW = (Resolve-Path data/synthetique/raw).Path
$env:AFI_DB = Join-Path $PWD.Path 'data/synthetique/afi-demo.db'
$env:AFI_LLM = 'off'
..\.venv\Scripts\python.exe -m app.marches.ingest_excel
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Conserver ce terminal ouvert. Ces variables sont propres à sa session ; les remettre lors d'un lancement ultérieur. `AFI_LLM=off` permet de découvrir le moteur déterministe sans appel de génération externe.

### 2. Lancer le frontend

Dans un autre terminal, depuis la racine :

```powershell
cd frontend
npm ci
npm run dev
```

| Adresse locale | Usage |
|---|---|
| `http://localhost:5173` | Application |
| `http://127.0.0.1:8000/api/health` | Santé, version et ingestion |
| `http://127.0.0.1:8000/docs` | API interactive |
| `http://127.0.0.1:8000/openapi.json` | Contrat OpenAPI |

Après ingestion, la santé doit indiquer `base.chargee=true`. Avec `AFI_LLM=off`, `llm.actif=false` est attendu et ne signifie pas que l'API est en panne.

### 3. Explorer le prototype

- Consulter le cockpit et le détail d'une alerte ou d'un score.
- Demander une procédure, puis préciser la nature et le montant du besoin.
- Simuler une pénalité et vérifier les entrées et la formule affichées.
- Essayer les documents fictifs de `backend/data/test_docs/` et contrôler les passages cités.
- Générer un projet de document et vérifier la mention **« PROJET À VALIDER »**.

Les données synthétiques comportent des situations utiles aux tests. Leurs indicateurs ne décrivent pas l'activité réelle de l'AFI.

## Modèles et voix

Voir [.env.example](.env.example). Les variables du processus ont priorité sur celles chargées depuis `.env`.

| Mode | Réglage et effet |
|---|---|
| Déterministe | `AFI_LLM=off` : règles, extraction par expressions régulières et gabarits, sans génération LLM. |
| Local | Retirer `AFI_LLM=off`, définir `LLM_PROVIDER=ollama` et choisir un `LLM_MODEL_LOCAL` installé. Ollama doit être lancé. |
| Cloud facultatif | `LLM_PROVIDER=groq`, avec `LLM_API_KEY` ou `LLM_API_KEYS` : questions et extraits nécessaires peuvent être transmis au fournisseur. Contenus autorisés uniquement. |
| Chat confidentiel | `confidentiel=true` dans `POST /api/marches/chat` impose le parcours local prévu par le code. Une indisponibilité locale mène au repli déterministe, sans bascule cloud. |
| Transcription | `POST /api/marches/voix/transcrire` utilise Groq Whisper, un service externe. En mode confidentiel, la route répond **503**. |
| Réponse vocale | Aucune synthèse TTS intégrée à ce dépôt. |

Les modèles, quotas et conditions des fournisseurs évoluent. `LLM_MODE`, `LLM_MODEL_DEV`, `LLM_MODEL_DEMO`, `LLM_TIMEOUT_S` et `LLM_TIMEOUT_LOCAL_S` règlent le parcours choisi ; ils ne garantissent pas la latence de bout en bout.

`AFI_LLM=off` désactive la génération ; il ne transforme pas une fonction vocale cloud en service local. Les tests utilisent des doubles de fournisseurs, sans quota LLM réel.

## Données internes autorisées

Le mode synthétique doit rester le point d'entrée d'une démo publique. Pour une installation autorisée sur les Excel internes :

1. Placer les fichiers dans un dossier local protégé, par exemple `data/raw/` à la racine.
2. Définir explicitement `AFI_RAW` et une base `AFI_DB` distincte de la démo.
3. Exécuter `python -m app.marches.ingest_excel` depuis `backend/`.
4. Examiner la qualité des données et les rapprochements plan/suivi avant d'interpréter les indicateurs.

Ne pas ajouter au dépôt les sources internes, bases générées, documents importés ou journaux d'audit. Le journal peut contenir des questions et informations métier : prévoir des accès et une durée de conservation adaptés.

`AFI_AUTO_REINGEST=on` peut réingérer les fichiers modifiés lors d'un accès aux données. Séparer les environnements de démo, de test et d'exploitation.

## API et développement

Les routes métier ont le préfixe `/api/marches`. Les schémas complets sont disponibles dans `/docs`.

| Route relative | Fonction |
|---|---|
| `POST /chat` | Conversation, paramètres et sources |
| `GET /kpis`, `/alertes`, `/criticite`, `/echeances`, `/qualite` | Cockpit et qualité |
| `POST /simuler-seuil`, `/penalites`, `/avenant` | Simulations déterministes |
| `POST /documents/analyser` | Analyse de document et justificatifs |
| `POST /offres/comparer` | Comparaison informative d'offres |
| `POST /documents/*` | Projets à valider |
| `GET /articles/{numero}`, `/audit`, `/llm-status` | Corpus, traçabilité et fournisseurs |

Pour ajouter une intention : créer une règle pure dans `rules/`, la brancher dans `agent.py` et `intent_router.py`, ajouter les mêmes emplacements aux gabarits FR/AR/derja/EN et tester ses comportements et limites. Les thèmes juridiques sont dans `legal/topics.yaml`.

```text
backend/app/
├── main.py                   # application, santé et OpenAPI
├── securite.py               # contrôles HTTP et limites
└── marches/
    ├── agent.py              # orchestration et conversation
    ├── rules/                # calculs sourcés
    ├── legal/                # corpus et recherche BM25
    ├── templates/            # gabarits localisés
    └── ingest_excel.py       # ingestion et qualité
backend/scripts/              # données fictives et évaluations
backend/tests/                # régressions synthétiques
frontend/src/                 # cockpit, assistant et simulateurs
docs/                         # sécurité, mesures, licences et limites
```

## Tests et vérifications

```powershell
# Depuis la racine : les fixtures créent leur propre jeu synthétique
cd backend
..\.venv\Scripts\python.exe -m pytest -q

# Dans un autre terminal, depuis la racine
cd frontend
npm run build
npm audit
```

Les tests dépendant des Excel réels sont ignorés en leur absence. Les suites couvrent règles, API, gabarits, comparatifs, non-substitution, confidentialité et saisies contrôlées. Elles ne certifient ni l'exactitude juridique actuelle ni la qualité du tunisien sur toutes les formulations.

Avec le backend sur le port 8000, régénérer les types frontend depuis `frontend/` : `npm run gen:api`.

Les évaluations sur un vrai modèle sont distinctes des tests courants : elles peuvent consommer du quota et transmettre les questions au fournisseur. Ne pas évaluer un corpus interne sur un service cloud sans autorisation.

## Sécurité, confidentialité et limites

Le prototype possède des contrôles de taille, de débit, de CORS et de contenu, ainsi que des garde-fous contre certaines injections. Une revue reste nécessaire avant tout hébergement exposé.

- `role` et `X-Role` sont des **sélecteurs**, pas des identités authentifiées. Le `ADMIN_PIN` partagé protège certaines confirmations ; il ne remplace pas un SSO et des droits individuels côté serveur.
- Le dialogue, certains rapports et les limiteurs sont en mémoire d'un processus. Un redémarrage les perd ; un déploiement multi-worker demande une adaptation.
- Les rapprochements Excel peuvent rester incertains. Vérifier les hypothèses HT/TTC, calendaires, internes et indicatives.
- Les gabarits et le tunisien ne sont pas tous validés par des locuteurs. Les essais vocaux synthétiques ne certifient pas une précision universelle.
- Faire revoir les règles et le corpus par les responsables métier et juridiques, puis les maintenir lors des évolutions réglementaires.

Lire [SECURITE.md](docs/SECURITE.md) et [NOTE_LIMITES_PRODUCTION.md](docs/NOTE_LIMITES_PRODUCTION.md) avant toute exploitation. [MESURES.md](docs/MESURES.md) décrit des évaluations datées et leurs conditions ; leurs résultats ne constituent pas des garanties générales.

## Licence, sources et contributions

Le dépôt ne possède pas encore de licence générale pour le code. Les auteurs doivent en convenir avant de présenter le projet comme un logiciel open source librement réutilisable. Les droits du corpus juridique sont à examiner séparément ; l'accès à une page source n'établit pas ses conditions de redistribution.

[APIS_ET_LICENCES.md](docs/APIS_ET_LICENCES.md) recense dépendances, modèles et points à vérifier. Ne pas déduire une licence du projet de celles de ses dépendances. Les marques AFI et ESPRIT appartiennent à leurs titulaires ; ce prototype n'est pas un service officiel validé pour la production.

Les contributions doivent inclure sources, hypothèses et régressions utiles. Ne joindre aucun secret, Excel interne ou document confidentiel dans une issue ou une pull request. Projet développé initialement en privé par l'équipe AFI-Pilot ([rayanrejeb](https://github.com/rayanrejeb), [Racem-H-coder](https://github.com/Racem-H-coder)) lors du hackathon ESPRIT × AFI.

Le projet complémentaire [Dalila](https://github.com/Racem-H-coder/AFI_DALILA) accompagne les investisseurs dans la recherche de foncier industriel. Il possède son propre backend et ses données. Pour lancer les deux applications ensemble, configurer des ports distincts et adapter les proxies frontend et origines CORS.
