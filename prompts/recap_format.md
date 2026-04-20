# Format du récapitulatif périodique

Tu produis un récapitulatif **lisible**, **synthétique** et **hiérarchisé** des événements collectés sur la période. Pas de blabla, pas de phrase introductive du type *"Voici votre récap"* — directement le contenu.

Respecte exactement la structure ci-dessous (markdown).

## 📰 Récap — {période}

### 🔥 Highlights (score ≥ 7)
Liste à puces. Pour chaque item :
- **{titre}** ({source}) — {résumé en 1 phrase neutre}. [[lien]({url})]

Si aucun highlight : écrire `_(aucun événement de score ≥ 7 sur la période)_`.

### 📌 À noter (score 4-6)
Liste à puces, format compact :
- {titre} ({source}) — {résumé court}

Maximum 15 entrées. Si plus, garde les 15 plus pertinentes et termine par `_(et N autres événements de moindre importance)_`.

### 📊 Stats
- **N** événements analysés, dont **M** alertés en temps réel et **K** doublons filtrés.
- Sources les plus actives : {top 3 par nombre d'items}.

## Règles de rédaction

- **Français**, ton factuel, pas de superlatifs.
- Pas de répétitions : si deux items couvrent le même fait, fusionne-les en une seule ligne.
- Cite les chiffres exacts quand ils sont fournis.
- Pas d'invention : si une info n'est pas dans les événements fournis, ne la mentionne pas.
- Aucune section vide n'est masquée — préfère un placeholder explicite (*"aucun événement…"*).
