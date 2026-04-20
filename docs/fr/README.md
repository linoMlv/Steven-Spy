# Documentation STEVEN

**STEVEN** (System for Treatment and Extraction of Vital Event Networks) est un agent IA autonome qui surveille des sources d'information, code lui-même ses scripts de scraping en TDD, filtre sémantiquement les doublons et délivre des alertes ciblées.

## Sommaire

1. **[installation.md](installation.md)** — prérequis, dépendances, sandbox Docker, premier démarrage.
2. **[configuration.md](configuration.md)** — `config.yaml` et `.env` ligne par ligne.
3. **[usage.md](usage.md)** — dialoguer avec le bot, scénarios concrets, commandes naturelles, récaps.
4. **[architecture.md](architecture.md)** — vue technique : pipeline, boucle TDD, file d'attente d'alertes, base de données.
5. **[customization.md](customization.md)** — personnaliser prompts, ajouter des tools, créer de nouveaux notifiers.
6. **[operations.md](operations.md)** — exploitation : cron, logs, troubleshooting, sécurité, sauvegarde.

## Choisir par besoin

- Je veux **démarrer rapidement** → [installation](installation.md) puis [usage](usage.md).
- Je veux **changer la personnalité** du bot → [customization.md#personnalité](customization.md#personnalité-des-prompts).
- Je veux **ajouter Telegram** ou **un autre canal** → [customization.md#notifiers](customization.md#ajouter-un-notifier).
- Je veux **donner une nouvelle capacité** à l'agent (ex. Playwright) → [customization.md#tools](customization.md#ajouter-un-tool).
- **Un script cron n'envoie rien sur Discord** → [operations.md#troubleshooting](operations.md#troubleshooting).

## Vocabulaire

| Terme | Sens dans STEVEN |
|---|---|
| **Source** | Une URL surveillée, associée à un script de scraping et une expression cron. |
| **Script** | Fichier Python qui extrait les données d'une source. Deux états : `tmp_scripts/` (brouillon) → `scripts/` (production). |
| **Tool** | Fonction appelable par le LLM via function-calling (ex. `write_file`, `test_script`). |
| **Notifier** | Canal de communication bidirectionnel (dialogue + alertes) — Discord par défaut. |
| **Event** | Une nouvelle extraite d'une source, notée 1–10 par le LLM. |
| **Alert** | Un event dont le score dépasse le seuil configuré → envoyé au notifier. |
| **Recap** | Synthèse périodique des events non-alertés. |
| **Sandbox** | Conteneur Docker isolé dans lequel tout script utilisateur s'exécute. |

## Référence rapide des fichiers clés

```
config.yaml                    → comportement
.env                           → secrets
prompts/system_core.md         → constitution de l'agent
prompts/analysis_criteria.md   → critères d'évaluation
prompts/recap_format.md        → format des récaps
main.py                        → démarrage du bot
scheduler/runner.py            → exécuté par cron
```
