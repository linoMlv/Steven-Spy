# Exploitation

Tout ce qui concerne faire tourner STEVEN en production sur une machine perso : persistance du bot, logs, cron, sécurité, sauvegarde, diagnostic.

---

## 1. Faire tourner le bot en permanence

### Option A — `systemd --user` (recommandé)

Créer `~/.config/systemd/user/steven.service` :

```ini
[Unit]
Description=STEVEN — Agent de veille autonome
After=network-online.target docker.service

[Service]
Type=simple
WorkingDirectory=%h/Documents/coodlab/Steven/spy
ExecStart=%h/Documents/coodlab/Steven/spy/.venv/bin/python main.py
Restart=on-failure
RestartSec=10
StandardOutput=append:%h/Documents/coodlab/Steven/spy/logs/bot.log
StandardError=append:%h/Documents/coodlab/Steven/spy/logs/bot.log

[Install]
WantedBy=default.target
```

Activer :
```bash
systemctl --user daemon-reload
systemctl --user enable --now steven.service
systemctl --user status steven.service
```

Logs en continu :
```bash
journalctl --user -u steven.service -f
# ou directement
tail -f logs/bot.log
```

### Option B — `tmux` / `screen`

```bash
tmux new -d -s steven ".venv/bin/python main.py"
tmux attach -t steven   # pour voir les logs
```

### Option C — `nohup`

```bash
nohup .venv/bin/python main.py > logs/bot.log 2>&1 &
echo $! > logs/bot.pid
```

Arrêt : `kill $(cat logs/bot.pid)`.

---

## 2. Le cron système

### Entrées installées automatiquement

Chaque `promote_script` ajoute une ligne à ton crontab utilisateur via `python-crontab`. Inspecter :

```bash
crontab -l | grep steven
```

Exemple d'entrée type :
```
0 * * * * cd /home/user/.../spy && /home/user/.../.venv/bin/python /home/user/.../scheduler/runner.py --source-id=1 >> /home/user/.../logs/cron.log 2>&1  # steven:source:1
```

Le commentaire `# steven:source:N` est le marqueur d'identification (utile pour filtrer/supprimer).

### Entrée à installer manuellement — le recap hebdomadaire

Pas encore automatisée par l'agent :

```bash
(crontab -l 2>/dev/null; echo "0 8 * * 1 cd $(pwd) && $(pwd)/.venv/bin/python -m scheduler.recap >> $(pwd)/logs/recap.log 2>&1  # steven:recap") | crontab -
```

### Supprimer proprement une source

```bash
# 1. Retirer l'entrée cron
crontab -l | grep -v 'steven:source:3' | crontab -

# 2. Marquer inactive en DB (préserve l'historique d'events)
sqlite3 data/steven.db "UPDATE sources SET active=0 WHERE id=3"

# 3. Supprimer le script
rm scripts/<nom>.py
```

### Tout retirer (reset)

```bash
crontab -l | grep -v 'steven:' | crontab -
```

---

## 3. Les logs

| Fichier | Contenu |
|---|---|
| `logs/bot.log` | Stdout/stderr de `main.py` — connexions Discord, drain d'alertes, erreurs orchestrateur. |
| `logs/cron.log` | Sortie de chaque exécution `scheduler/runner.py` — résultat des scrapes, erreurs sandbox. |
| `logs/recap.log` | Sortie du recap hebdo (si configuré). |

**Niveaux** : défaut `INFO`. Passer à `DEBUG` pour diagnostiquer :

```python
# main.py, début
logging.basicConfig(level=logging.DEBUG, ...)
```

**Rotation** : aucune en natif. Pour éviter que `cron.log` grossisse indéfiniment, `logrotate` :

```
# /etc/logrotate.d/steven
/home/user/Documents/coodlab/Steven/spy/logs/*.log {
    weekly
    rotate 4
    compress
    missingok
    notifempty
    copytruncate
}
```

---

## 4. Sauvegarde

**Critique** :
- `data/steven.db` — toute la traçabilité, sources, events, pending_alerts.
- `data/chroma/` — embeddings dédoublonnés (reconstruisable mais coûteux).
- `scripts/` — code produit par l'agent.
- `prompts/` — personnalité.
- `config.yaml`, `.env` (**jamais en clair** sur un remote public).

Script simple :
```bash
#!/usr/bin/env bash
BACKUP=$HOME/backups/steven_$(date +%Y%m%d).tar.gz
cd /home/user/Documents/coodlab/Steven/spy
tar --exclude='data/chroma/*.bin' --exclude='.venv' -czf "$BACKUP" \
    data/steven.db scripts/ prompts/ config.yaml .env
```

Ajouter en cron hebdo. Pour restaurer : `tar -xzf ...` dans un répertoire propre + `docker build` du sandbox + `pip install -r requirements.txt`.

---

## 5. Sécurité — rappels opérationnels

### Le modèle de menace
STEVEN exécute **du code généré par un LLM**. L'isolation est assurée par trois couches :

1. **Whitelist de chemins** (`tools/_common.py::resolve_safe_path`) — le code Python de l'agent ne peut écrire/lire que dans `tmp_scripts/` et `scripts/`.
2. **Sandbox Docker** — tout script utilisateur tourne dans `steven-sandbox` avec :
   - `--network=none` par défaut (activé seulement sur demande explicite).
   - `--memory` et `--cpus` limités (config.yaml).
   - Montage `:ro` — le script ne peut rien écrire sur le FS hôte.
   - User non-root (uid 1000).
   - Timeout côté Python.
3. **Constitution IA** (`prompts/system_core.md`) — règles explicites au LLM.

**Ce qui reste à ta charge** :
- Ne **jamais** ajouter de `-v` supplémentaires dans `run_in_sandbox` qui donneraient accès à plus que `scripts/`/`tmp_scripts/`.
- Ne **jamais** exposer `DISCORD_BOT_TOKEN`, `NVIDIA_API_KEY` dans un repo public.
- Si un script généré fait `curl $VAR_ENV` (ou équivalent), les variables d'environnement de la **sandbox** sont visibles — ne passe donc **rien de sensible** via l'env du conteneur. Les secrets applicatifs doivent rester sur l'hôte (lus par `config/settings.py`, hors sandbox).
- Tant que le bot accepte seulement `DISCORD_USER_ID`, aucun inconnu ne peut le piloter. **Garde cette variable définie.**

### Audit rapide

```bash
# Quels scripts tournent actuellement ?
ls -lh scripts/
sqlite3 data/steven.db "SELECT id, name, url, cron_expr, active FROM sources"

# Qui a touché quoi récemment ?
git log --oneline --all
find scripts/ -newer data/steven.db   # scripts plus récents que la dernière écriture DB = anomalie
```

---

## 6. Mises à jour et migrations

### Code STEVEN
```bash
git pull
.venv/bin/pip install -r requirements.txt
# Relancer le bot
systemctl --user restart steven
```

### Dockerfile.sandbox
Après modification :
```bash
docker build -t steven-sandbox -f Dockerfile.sandbox .
```
Aucun redémarrage du bot nécessaire — la prochaine exécution cron utilise la nouvelle image.

### Schéma SQL (Alembic)
Les migrations sont versionnées dans `alembic/versions/`. `db.init_db()` applique automatiquement `alembic upgrade head` au démarrage du bot.

Manipulations manuelles :
```bash
.venv/bin/alembic current                    # version courante
.venv/bin/alembic upgrade head               # appliquer les migrations en attente
.venv/bin/alembic downgrade -1               # rollback d'un cran (prudence)
.venv/bin/alembic revision -m "add col xyz"  # créer une migration vide à compléter
```

Pour passer de SQLite à Postgres :
1. Créer la base : `createdb steven`.
2. Exporter l'URL : `export DATABASE_URL="postgresql+psycopg://user:pwd@host:5432/steven"`.
3. Appliquer le schéma : `.venv/bin/alembic upgrade head`.
4. (Optionnel) Migrer les données existantes via `pgloader sqlite:///data/steven.db pgsql://...`.
5. Redémarrer le bot avec `DATABASE_URL` exporté (ou dans `.env`).

---

## 7. Troubleshooting

### Le bot ne répond pas

1. Le process tourne-t-il ?
   ```bash
   systemctl --user status steven
   # ou
   ps -ef | grep 'python main.py'
   ```
2. Logs d'erreur :
   ```bash
   tail -50 logs/bot.log
   ```
3. Vérifier les intents Discord dans le portail : **Message Content Intent** doit être coché.
4. Vérifier les IDs : `DISCORD_CHANNEL_ID` correspond bien au channel où tu écris ? `DISCORD_USER_ID` est ton ID, pas celui du bot ?
5. Test de connexion LLM :
   ```bash
   .venv/bin/python -c "import litellm; print(litellm.completion(model='$LLM_MODEL', messages=[{'role':'user','content':'ping'}], max_tokens=5))"
   ```

### Aucune alerte ne remonte

Vérifier de haut en bas :

```bash
# 1. Le cron a-t-il exécuté le script ?
tail -50 logs/cron.log

# 2. Y a-t-il des events en base ?
sqlite3 data/steven.db "SELECT id, source_id, title, score, alerted, created_at FROM events ORDER BY id DESC LIMIT 10"

# 3. Y a-t-il des alertes non-envoyées en file ?
sqlite3 data/steven.db "SELECT id, created_at, sent_at, substr(event_json, 1, 80) FROM pending_alerts ORDER BY id DESC LIMIT 10"

# 4. Le drain du bot tourne-t-il ?
grep 'drain' logs/bot.log
```

**Diagnostics types :**
- `alerted=0` pour tous les events → scores trop bas → baisser `alerts.threshold`.
- `pending_alerts` non vide mais `sent_at` toujours NULL → le bot n'arrive pas à écrire dans Discord : vérifier `DISCORD_CHANNEL_ID` et les permissions du bot dans le channel.
- `cron.log` vide → l'entrée cron n'existe pas : `crontab -l | grep steven:source`.

### La boucle TDD échoue en boucle (15 itérations atteintes)

1. Regarder les derniers tools appelés dans `logs/bot.log`.
2. Tester le script manuellement :
   ```bash
   docker run --rm --network=bridge -v $(pwd)/tmp_scripts:/work:ro steven-sandbox /work/<nom>.py
   ```
3. Causes fréquentes :
   - Site protégé par Cloudflare → ajouter Playwright (voir [customization.md](customization.md#ajouter-un-tool)).
   - Site qui demande un User-Agent non-bot → modifier le prompt pour suggérer `headers={"User-Agent": "Mozilla/5.0 ..."}`.
   - Site avec JS requis → pareil.
   - Erreur de syntaxe JSON dans le stdout du script → lire la stderr, l'agent a généré du print debug en trop.

### ChromaDB lent au démarrage

Première utilisation : téléchargement du modèle d'embeddings (`all-MiniLM-L6-v2`, ~90 MB). Normal, une seule fois. Ensuite : instantané.

### Docker : "permission denied"

```bash
sudo usermod -aG docker $USER
# Se déconnecter / reconnecter
```

### "No module named X" dans la sandbox

La lib n'est pas dans l'image. Éditer `Dockerfile.sandbox` et rebuilder (voir [customization.md](customization.md#ajouter-des-librairies-dans-la-sandbox)).

### Message d'erreur "Limite d'itérations atteinte"

Le LLM n'a pas convergé en 15 itérations. Options :
- Augmenter `llm.max_iterations` dans `config.yaml`.
- Reformuler ta demande plus précisément.
- Nettoyer manuellement puis réessayer : `rm tmp_scripts/*.py`.

### Tokens LLM qui explosent

L'historique `Orchestrator.messages` n'est jamais tronqué. Après plusieurs heures :
- Redémarrer `main.py` → historique frais.
- Long terme : implémenter une summarisation après N tours (TODO projet).

---

## 8. Observabilité et métriques

### Prometheus

Endpoint exposé par le bot : `http://<host>:<prometheus_port>/metrics` (défaut `9100`, configurable via `observability.prometheus_port` — mettre à `0` pour désactiver).

Séries clés à scraper :

| Métrique | Type | Ce qu'elle dit |
|---|---|---|
| `steven_llm_calls_total{context,model,status}` | Counter | Volume d'appels LLM par composant (orchestrator/scorer/recap) et succès/erreur. |
| `steven_llm_tokens_total{context,direction}` | Counter | Consommation tokens (in/out). |
| `steven_llm_cost_usd_total{context,model}` | Counter | **Coût cumulé** — indicateur budget n°1. |
| `steven_llm_latency_seconds` | Histogram | P50/P95 des appels LLM. |
| `steven_orchestrator_iterations` | Histogram | Nombre d'itérations LLM↔tool par message utilisateur. |
| `steven_tool_calls_total{tool}` | Counter | Fréquence d'usage des tools. |
| `steven_tool_errors_total{tool}` | Counter | Erreurs remontées par les tools. |
| `steven_runner_items_total{source_id}` | Counter | Items traités par le cron. |
| `steven_runner_alerts_total{source_id}` | Counter | Items ayant déclenché une alerte. |
| `steven_runner_script_failures_total{source_id,kind}` | Counter | Scripts scrapers en échec. |
| `steven_alerts_enqueued_total` / `steven_alerts_sent_total` | Counter | Producteur vs consommateur de la file. Un écart croissant = backlog. |
| `steven_pending_alerts_backlog` | Gauge | Taille instantanée de la file `pending_alerts`. |

### Coût LLM (audit)

Chaque appel LLM est enregistré dans la table `llm_usage` (tokens, coût, latence). Requêtes utiles :

```sql
-- Coût par jour et par composant (7 derniers jours)
SELECT date(created_at) AS day, context, SUM(cost_usd) AS usd, SUM(tokens_in+tokens_out) AS tokens
FROM llm_usage
WHERE created_at >= datetime('now','-7 days')
GROUP BY day, context ORDER BY day DESC;

-- Top modèles par coût (30 jours)
SELECT model, SUM(cost_usd) AS usd FROM llm_usage
WHERE created_at >= datetime('now','-30 days')
GROUP BY model ORDER BY usd DESC;
```

### Tracing (OpenTelemetry)

Activer en renseignant `observability.otel_endpoint` (ou `OTEL_EXPORTER_OTLP_ENDPOINT`). Spans émis : `orchestrator.turn`, `llm.complete.<context>`, `tool.<name>`, `runner.execute_source`.

### Requêtes métier (SQL)

```sql
-- Taux de dédoublonnage par source (24h)
SELECT s.name, COUNT(e.id) AS events, s.id
FROM sources s
LEFT JOIN events e ON e.source_id = s.id
                  AND e.created_at >= datetime('now','-1 day')
GROUP BY s.id;

-- Distribution des scores (7 jours)
SELECT score, COUNT(*) FROM events
WHERE created_at >= datetime('now','-7 days')
GROUP BY score ORDER BY score DESC;

-- Alertes en retard (file non drainée)
SELECT COUNT(*), MAX(julianday('now') - julianday(created_at))*1440 AS minutes_oldest
FROM pending_alerts WHERE sent_at IS NULL;
```

---

## 9. Check-list avant de laisser tourner en autonomie

- [ ] `systemd --user` activé et `status` actif.
- [ ] `crontab -l | grep steven` liste bien les entrées attendues.
- [ ] `DISCORD_USER_ID` est défini (sinon n'importe qui peut piloter).
- [ ] `data/` et `.env` sont sauvegardés quelque part.
- [ ] `logrotate` est configuré si tu comptes laisser tourner des semaines.
- [ ] Test manuel : `python scheduler/runner.py --source-id=1` → tu reçois bien une alerte dans Discord dans les 10 s suivant un item nouveau.
- [ ] `docker ps -a | grep steven-sandbox` ne montre **pas** de conteneurs zombies (les `--rm` doivent nettoyer automatiquement).
