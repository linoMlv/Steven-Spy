# Utilisation

STEVEN se pilote **entièrement en langage naturel** depuis Discord. Aucune commande slash, aucun préfixe, aucune syntaxe spéciale — tu parles à un collègue.

---

## 1. Démarrer le bot

```bash
.venv/bin/python main.py
```

Le processus reste au premier plan. Pour le détacher :

```bash
# Option A : nohup
nohup .venv/bin/python main.py > logs/bot.log 2>&1 &

# Option B : systemd user service (recommandé) — cf. operations.md
```

Tant que le bot tourne :
- Il répond à tes messages dans le channel configuré.
- Il draine la file `pending_alerts` (SQLite) toutes les 5 s et poste les alertes accumulées.

Si tu l'arrêtes, les alertes **s'accumulent quand même** dans la file (le cron continue à les produire) et seront livrées à son redémarrage.

---

## 2. Premiers messages — vérification

> **toi** : `bonjour`
>
> **steven** : *Bonjour. Je suis prêt à surveiller des sources pour toi. Dis-moi ce que tu veux monitorer.*

Le texte exact varie — c'est une réponse libre du LLM. Pas de réponse ? Voir [operations.md#le-bot-ne-répond-pas](operations.md#le-bot-ne-répond-pas).

---

## 3. Scénario principal : ajouter une source

### 3.1 Formulation recommandée

Plus ta demande est précise, moins la boucle TDD itère (= moins de tokens, plus rapide).

**Minimum viable :**
> `surveille https://hnrss.org/newest toutes les heures`

**Idéal :**
> `surveille le flux RSS https://hnrss.org/newest toutes les 30 minutes. Alerte-moi en urgence quand il y a un article sur Rust ou WebAssembly. Ignore les posts promotionnels.`

Les trois éléments utiles :
1. **L'URL ou la description de la source** (RSS, page HTML, API…).
2. **La fréquence** (toutes les X minutes/heures, ou une expression cron directe).
3. **Les critères de pertinence** — mots-clés, thèmes, sujets à ignorer. Ils sont stockés dans `sources.criteria` et ré-injectés dans le prompt du scorer à chaque exécution.

### 3.2 Ce que fait l'agent (en arrière-plan)

Pendant que tu vois *"STEVEN est en train d'écrire..."* :

1. Analyse l'URL et choisit une stratégie (`feedparser` pour RSS, `httpx + BeautifulSoup` pour HTML, etc.).
2. Écrit un script dans `tmp_scripts/<slug>.py`.
3. L'exécute dans la sandbox Docker (`docker run --rm --network=bridge steven-sandbox …`).
4. Lit la sortie : doit être une **liste JSON** d'items `{title, url, content, published}`.
5. Si erreur → lit `stderr`, patche la ligne fautive, relance. Jusqu'à 15 itérations (configurable).
6. Script vert → `promote_script` : déplacement vers `scripts/`, insertion SQLite, ajout au crontab.
7. Réponse texte à toi (une seule, finale).

**Durée typique** : 10–30 secondes pour un RSS standard, 1–3 minutes pour un site HTML avec JS léger, échec pour les sites fortement protégés (Cloudflare, etc.) — dans ce cas ajouter Playwright comme tool, voir [customization.md#ajouter-un-tool](customization.md#ajouter-un-tool).

### 3.3 Réponse attendue

> *Surveillance activée pour `https://hnrss.org/newest`.*
> *Script : `scripts/hnrss_newest.py`*
> *Fréquence : toutes les 30 min (`*/30 * * * *`)*
> *Source ID : 3*
> *Tu recevras une alerte pour tout article mentionnant Rust ou WebAssembly.*

---

## 4. Recevoir des alertes

À chaque tick cron, le `runner.py` :
1. Lance le script dans la sandbox.
2. Pour chaque item retourné :
   - **Dédoublonnage** via ChromaDB (similarité ≥ 0.92 = ignoré).
   - **Scoring** 1–10 via LLM + `prompts/analysis_criteria.md` + critères spécifiques de la source.
   - Si score ≥ seuil (défaut 7) → ligne dans `pending_alerts`.

Le bot draine la file dans les 5 s et tu vois dans le channel :

> 🚨 **Alerte 9/10** — Rust 1.84 released with major async improvements
> *La version intègre une refonte du scheduler Tokio-compatible...*
> *Pertinence : annonce officielle, thématique Rust suivie*
> https://blog.rust-lang.org/...

Format défini dans `notifiers/base.py::format_alert`.

---

## 5. Gérer les sources existantes

STEVEN n'a pas de commande "list/delete" intégrée : tu lui parles. Il dispose en interne des tools `query_sources`, `query_events`, `unpromote_script` pour répondre.

> `quelles sources tu surveilles ?`

L'agent appelle `query_sources()` et te résume la liste (id, url, cron, critères).

> `combien d'alertes 9+ cette semaine ?`

L'agent appelle `query_events(min_score=9, since_hours=168)` et compte.

> `arrête de surveiller hnrss`

L'agent récupère le `source_id` via `query_sources`, puis appelle `unpromote_script(source_id)` qui :
- retire l'entrée crontab,
- supprime le fichier dans `scripts/`,
- marque la source inactive en DB (les events historiques restent disponibles).

---

## 6. Récap périodique

Par défaut, une synthèse est générée **tous les lundis à 8h** (`alerts.recap_cron`). Elle contient :
- Les events de score ≥ 7 (rappel des alertes).
- Les events 4–6 (contexte utile non-alerté).
- Stats globales.

Pour déclencher manuellement :
```bash
.venv/bin/python -m scheduler.recap
```

Le récap utilise le template `prompts/recap_format.md` — entièrement personnalisable (voir [customization](customization.md#personnalité-des-prompts)).

**Installation du cron du recap** : automatique au premier démarrage de `main.py` (idempotent — ré-exécuter le bot ne crée pas de doublon). L'entrée porte le commentaire `steven:recap`.

---

## 7. Exemples de formulations testées

| Intention | Phrase |
|---|---|
| Surveillance simple | `surveille https://example.com/blog chaque heure` |
| Avec critères | `surveille le RSS de la NASA et alerte-moi uniquement pour Artémis, SpaceX ou un lancement commercial` |
| Fréquence fine | `surveille https://status.example.com toutes les 2 min, alerte immédiate à tout downtime` |
| Multi-source | `surveille ces 3 blogs : {url1}, {url2}, {url3}, fréquence 1h chacun` → l'agent créera 3 scripts |
| Introspection | `combien d'alertes de niveau 10 cette semaine ?` → requête SQL via tools |
| Ajustement | `baisse à 30 min la source NASA` → modifier la cron |

---

## 8. Mémoire persistante (durée de vie illimitée)

STEVEN ne se souvient **pas** d'un message au suivant — chaque demande démarre dans un contexte neuf (constitution + mémoire + ton message). Mais il peut **mémoriser durablement** des préférences via deux tools :

> *"retiens que pour tous les blogs, le cron par défaut c'est toutes les heures"*

→ il appelle `remember(...)` et stocke la règle dans SQLite. Au prochain `surveille ce blog`, il appliquera `0 * * * *` automatiquement.

Autres exemples :
- *"retiens ma clé API pour service X : `xyz123`"*
- *"par défaut ignore les sites en .ru"*
- *"mes critères 10/10 incluent toujours les CVE critiques"*

Pour voir/oublier :
> *"qu'est-ce que tu as en mémoire ?"* → il liste les entrées avec leurs IDs.
> *"oublie l'entrée 4"* → `forget(4)`.

Inspecter en SQL :
```bash
sqlite3 data/steven.db "SELECT * FROM memories"
```

## 9. Limites opérationnelles

- **Pas de mémoire conversationnelle** : si tu fais référence à "ce qu'on disait avant", il ne sait pas. Reformule, ou demande-lui de `remember`.
- **Refus des hors-sujet** : tu lui demandes une recette de cuisine ou un poème → il refuse poliment et te ramène à la mission. Pour relâcher cette contrainte, éditer `prompts/system_core.md`.
- **Pas de streaming** : le bot répond en une seule fois après la boucle TDD complète.
- **Une requête à la fois** : un `threading.Lock` sérialise les demandes. Pendant une boucle TDD longue, tes autres messages attendent.
- **Sites dynamiques** : la sandbox ne contient pas Chromium. Sites rendus client-side → ajouter Playwright (voir customization).

---

## 10. Diagnostic rapide côté utilisateur

| Symptôme | Cause probable |
|---|---|
| *"STEVEN est en train d'écrire…"* persiste plusieurs minutes | Boucle TDD en cours — normal sur site complexe. Après 10 min, vérifier logs. |
| Le bot répond "Limite d'itérations atteinte" | Augmenter `llm.max_iterations` ou reformuler plus précisément. |
| Aucune alerte ne remonte | Voir [operations.md#aucune-alerte-ne-remonte](operations.md#aucune-alerte-ne-remonte). |
| Le bot me répond en anglais | Le LLM suit ta langue d'écriture. Reformule en français — ou édite `prompts/system_core.md` pour imposer le français. |
