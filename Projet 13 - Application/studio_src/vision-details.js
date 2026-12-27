import './vision-details.css';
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

function modelStatus(stats) {
    if (!stats?.modele_statut) return "Historique des appels au modèle non renseigné.";
    const status = {
        absent: "Modèle indisponible, règles seules",
        utilise: "Modèle sollicité",
        disponible_non_appele: "Modèle disponible, non sollicité",
        non_sollicite: "Modèle non sollicité",
    }[stats.modele_statut] || "État inconnu";
    return status + " · Appels " + (stats.appels_modele ?? "—") +
        " · Prédictions retenues " + (stats.predictions_retenues ?? "—");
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
            <tr data-feature-idx="${idx}" class="${onSelect && f.geometry ? "clickable-row" : ""}">
              <td><span class="badge ${meta.cls}" title="${esc(meta.label)}">${meta.symbol} ${esc(meta.label)}</span></td>
              <td>${onSelect && f.geometry
                ? `<button type="button" class="vision-locate" aria-label="Localiser ${esc(f.id)} sur le plan">${esc(f.id)} · Voir</button>`
                : `<code>${esc(f.id || "—")}</code>`}</td>
              <td>${esc(f.kind || "—")}</td>
              <td>${esc(f.layer || "—")}</td>
              <td class="num">${esc(conf)}</td>
            </tr>`;
            })
            .join("")
        : `<tr><td colspan="5" class="empty">Aucun objet détecté pour cette étude.</td></tr>`;

    container.innerHTML = `
    <section class="block vision-details">
      <h3>Origine des objets</h3>
      <p class="vision-legend">
        <span class="badge src-calque">■ Calque (${counts.calque})</span>
        <span class="badge src-regle">◆ Règle (${counts.regle})</span>
        <span class="badge src-modele">● Modèle (${counts.modele})</span>
        ${counts["non renseignée"] ? `<span class="badge src-unknown">○ Non renseignée (${counts["non renseignée"]})</span>` : ""}
      </p>
      <p class="vision-model-status">${esc(modelStatus(options.stats))}</p>
      <p>Les calques et les règles sont prioritaires. La confiance concerne chaque prédiction retenue, à partir de 80 %. Elle ne mesure pas la précision sur le plan.</p>
      ${options.demo ? "<p>Ce dessin synthétique illustre les trois sources. Il ne mesure pas la qualité sur un parking réel.</p>" : ""}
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
                if (Number.isInteger(idx) && list[idx]?.geometry) {
                    onSelect(list[idx]);
                }
            });
        });
    }
}
const modeNames = ['Calques seuls', 'Calques + règles', 'Calques + règles + modèle'];
const ratio = value => value == null ? '—' : (100 * value).toLocaleString('fr-FR', { maximumFractionDigits: 2 }) + ' %';

function table(headers, rows) {
    const cells = (items, tag) => items.map(v => `<${tag}>${esc(v ?? '—')}</${tag}>`).join('');
    return `<div class="vision-table-wrap"><table class="vision-table">
        <thead><tr>${cells(headers, 'th')}</tr></thead>
        <tbody>${rows.map(row => `<tr>${cells(row, 'td')}</tr>`).join('')}</tbody>
    </table></div>`;
}

function metricTable(title, values) {
    return table([title, 'Correctes', 'Erronées', 'Manquées', 'Précision', 'Rappel', 'F1'],
        Object.entries(values).map(([key, v]) => [
            key, v.correctes, v.erronees, v.manquees, ratio(v.precision), ratio(v.rappel), ratio(v.f1),
        ]));
}

function counts(features, field) {
    const result = new Map();
    for (const f of features) {
        const key = f[field] || 'Non renseigné';
        result.set(key, (result.get(key) || 0) + 1);
    }
    return Object.fromEntries(result);
}

function details(mode) {
    const ev = mode.evaluation;
    return `<details><summary>${mode.nom} · décompte et objets</summary>
      ${table(['Classe', 'Objets identifiés'], Object.entries(mode.classes))}
      ${table(['Calque', 'Objets identifiés'], Object.entries(mode.calques))}
      ${ev ? metricTable('Classe évaluée', ev.par_classe)
        + table(['Calque évalué', 'Correctes', 'Erronées', 'Manquées'],
            Object.entries(ev.par_calque).map(([k, m]) => [k, m.correctes, m.erronees, m.manquees]))
        + table(['Détection', 'Référence', 'Classe', 'Calque', 'Statut', 'IoU'],
            ev.reperes.map(r => [r.id, r.reference, r.classe, r.calque,
                {correctes: 'Correcte', erronees: 'Erronée', manquees: 'Manquée'}[r.statut], ratio(r.iou)]))
        : ''}
    </details>`;
}

export function renderVisionCompare(container, studies, preview) {
    const verified = studies.every(s => s.evaluation?.reperes);
    const modes = studies.map((s, i) => ({
        nom: modeNames[i],
        parametres: s.parametres,
        classes: counts(s.features, 'kind'),
        calques: counts(s.features, 'layer'),
        origines: counts(s.features, 'source'),
        vision_stats: s.plan.vision_stats,
        surface_disponible_m2: s.surface_disponible_m2,
        evaluation: verified ? s.evaluation : null,
    }));
    const cards = modes.map((mode, i) => `<section class="block">
        <h3>${mode.nom}</h3>
        <canvas class="technical" width="760" height="480" aria-label="${mode.nom}"></canvas>
        <strong>${studies[i].features.length} objets · ${esc(mode.surface_disponible_m2)} m² libres</strong>
        <p>Calques ${mode.origines.calque || 0} · Règles ${mode.origines.regle || 0} · Modèle ${mode.origines.modele || 0}</p>
        <small>${esc(modelStatus(mode.vision_stats))}</small>
    </section>`).join('');
    container.innerHTML = `<p>${esc(studies[0].plan.fichier)} · Mêmes réglages de lecture, sauf la détection. Les hypothèses OpenCV sont en orange.</p>
      <div class="two">${cards}</div>
      ${verified ? `<h3>Contrôle des hypothèses OpenCV · plan annoté en mètres</h3>
        <p>✓ Correcte · × Erronée · ? Manquée. Une détection doit recouvrir une annotation de même classe
        (intersection sur union, IoU ≥ ${ratio(modes[0].evaluation.seuil_iou)}). Un tiret indique une mesure indéfinie.</p>
        ${metricTable('Mode', Object.fromEntries(modes.map(m => [m.nom, m.evaluation.total])))}`
        : '<p>Aucune annotation vérifiée pour ce dessin et cette unité. La comparaison décrit les objets reconnus, sans estimation de précision.</p>'}
      ${modes.map(details).join('')}
      <button class="outline" type="button" id="vision-download">Télécharger le rapport JSON</button>`;
    container.querySelectorAll('canvas').forEach((canvas, i) =>
        preview(canvas, studies[i], null, true, { markers: modes[i].evaluation?.reperes }));
    container.querySelector('#vision-download').onclick = () => {
        const report = { plan: studies[0].plan.fichier, plan_sha256: studies[0].sha256,
            unite: studies[0].plan.unite_source, annotations_verifiees: verified, modes };
        const link = document.createElement('a');
        link.href = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type: 'application/json'}));
        link.download = 'comparaison-vision.json';
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    };
}
