/**
 * Vue "Analyse → Origine des objets" pour Parkform.
 * Affiche la provenance de chaque entité (calque, regle, modele, non renseignée)
 * et le score de confiance uniquement lorsqu'il provient du modèle.
 */

const SOURCE_META = {
    calque: { label: "Calque", symbol: "■", cls: "src-calque" },
    regle: { label: "Règle", symbol: "◆", cls: "src-regle" },
    modele: { label: "Modèle", symbol: "●", cls: "src-modele" },
    "non renseignée": { label: "Non renseignée", symbol: "○", cls: "src-unknown" },
};

function esc(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function normalizeSource(feature) {
    const s = (feature?.source || "").toLowerCase().trim();
    if (s === "calque" || s === "regle" || s === "modele") return s;
    return "non renseignée";
}

function formatConfidence(source, confidence) {
    if (source !== "modele" || typeof confidence !== "number" || !Number.isFinite(confidence)) {
        return "—";
    }
    return `${(confidence * 100).toFixed(0)} %`;
}

export function renderVisionDetails(container, features = [], options = {}) {
    if (!container) return;
    const onSelect = typeof options.onSelect === "function" ? options.onSelect : null;

    const list = Array.isArray(features) ? features : [];
    const counts = { calque: 0, regle: 0, modele: 0, "non renseignée": 0 };
    for (const f of list) {
        counts[normalizeSource(f)] += 1;
    }

    const rowsHtml = list.length
        ? list
            .map((f, idx) => {
                const src = normalizeSource(f);
                const meta = SOURCE_META[src];
                const conf = formatConfidence(src, f.confidence);
                return `
            <tr data-feature-idx="${idx}" class="${onSelect ? "clickable-row" : ""}">
              <td><span class="badge ${meta.cls}" title="${esc(meta.label)}">${meta.symbol} ${esc(meta.label)}</span></td>
              <td><code>${esc(f.id || "—")}</code></td>
              <td>${esc(f.kind || "—")}</td>
              <td>${esc(f.layer || "—")}</td>
              <td class="num">${esc(conf)}</td>
            </tr>`;
            })
            .join("")
        : `<tr><td colspan="5" class="empty">Aucun objet détecté pour cette étude.</td></tr>`;

    const stats = options.stats || null;
    let modelSummary = "";
    if (stats) {
        const statusLabels = {
            absent: "Modèle absent (repli sur les règles)",
            utilise: `Modèle utilisé : ${stats.appels_modele ?? 0} appel(s), ${stats.predictions_retenues ?? 0} prédiction(s) retenue(s)`,
            disponible_non_appele: "Modèle disponible, non sollicité sur ce plan",
            non_sollicite: "Modèle non sollicité (mode calques seuls)",
        };
        modelSummary = statusLabels[stats.modele_statut] || "Statut du modèle non renseigné";
    } else {
        modelSummary = counts.modele > 0
            ? `Modèle sollicité : ${counts.modele} prédiction(s) retenue(s).`
            : "Aucune prédiction du modèle retenue sur ce plan (modèle absent ou non sollicité).";
    }

    container.innerHTML = `
    <section class="vision-details">
      <h3>Origine des objets</h3>
      <p class="vision-legend">
        <span class="badge src-calque">■ Calque (${counts.calque})</span>
        <span class="badge src-regle">◆ Règle (${counts.regle})</span>
        <span class="badge src-modele">● Modèle (${counts.modele})</span>
        ${counts["non renseignée"] ? `<span class="badge src-unknown">○ Non renseignée (${counts["non renseignée"]})</span>` : ""}
      </p>
      <p class="vision-model-status">${modelSummary}</p>
      <div class="vision-table-wrap">
        <table class="vision-table">
          <thead>
            <tr>
              <th>Origine</th>
              <th>ID</th>
              <th>Classe</th>
              <th>Calque</th>
              <th>Confiance</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </section>`;

    if (onSelect) {
        container.querySelectorAll("tbody tr[data-feature-idx]").forEach((tr) => {
            tr.addEventListener("click", () => {
                const idx = Number(tr.getAttribute("data-feature-idx"));
                if (Number.isInteger(idx) && list[idx]) {
                    onSelect(list[idx]);
                }
            });
        });
    }
}