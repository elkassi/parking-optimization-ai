// Aide d’accueil réouvrable, version de l’application et fiche structurée du modèle.
const esc = (v) =>
  String(v ?? 'non renseigné').replace(
    /[&<>"']/g,
    (s) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[s],
  );

const fmtMetric = (v) =>
  typeof v === 'number' && !Number.isNaN(v)
    ? v.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : '—';

const shortSha = (v) => (typeof v === 'string' && v.length > 12 ? v.slice(0, 12) : v || 'non renseignée');

async function loadModelCard() {
  try {
    const r = await fetch('/studio-api/model-card');
    if (r.ok) return r.json();
  } catch {
    // Repli sur /studio-api/about si model-card est indisponible
  }
  const r = await fetch('/studio-api/about');
  if (!r.ok) throw new Error('Informations indisponibles.');
  const base = await r.json();
  return {
    version_application: base.version,
    fiche: base.fiche,
    erreur: base.erreur,
    classifieur: {
      disponible: false,
      etat: 'non_disponible',
      detail: 'État du binaire non vérifié par ce point d’entrée.',
    },
    limites_documentees: null,
    avertissement_synthetique:
      'Les métriques (dont le F1) sont mesurées sur des formes synthétiques séparées : elles ne valident pas la précision sur des plans de parkings réels.',
    avertissement_presence:
      'La présence de la fiche JSON ne prouve ni que le classifieur binaire est chargé, ni qu’il a été sollicité sur l’étude affichée.',
  };
}

export async function refreshVersionBadge(selector = '#app-version') {
  const el = document.querySelector(selector);
  if (!el) return null;
  try {
    const info = await loadModelCard();
    const ver = info.version_application || info.version;
    if (ver) el.textContent = 'Version ' + ver;
    return ver;
  } catch {
    return null;
  }
}

export async function showHelp(modal) {
  const info = await loadModelCard();
  const ver = info.version_application || info.version || 'non renseignée';
  modal(
    'Aide · Parkform',
    '<p><b>Objectif :</b> Parkform lit le plan vectoriel d’un niveau (DXF ou DWG), identifie les obstacles et accès, puis propose jusqu’à quatre variantes d’implantation (A · Capacité, B · Circulation, C · Accès PMR, D · Compromis).</p>' +
      '<h3>Étapes recommandées</h3>' +
      '<ol class="help-steps">' +
      '<li>Choisir un exemple ou importer votre dessin DXF / DWG d’un seul niveau.</li>' +
      '<li>Contrôler l’unité source, l’affectation des calques et les gabarits de stationnement / circulation.</li>' +
      '<li>Cliquer sur <b>Générer les variantes</b> ou piloter le quota PMR via l’<b>Assistant</b>.</li>' +
      '<li>Filtrer et comparer librement les profils A à D et les angles testés dans <b>Comparaison</b>, puis vérifier l’état de détection dans <b>Analyse</b>.</li>' +
      '<li>Sauvegarder l’étude ou exporter la sélection retenue (PDF, DXF, JSON ou dossier ZIP contenant <code>Rapport - Projet 13.pdf</code>).</li>' +
      '</ol>' +
      '<h3>Limites et validation professionnelle</h3>' +
      '<p>Étude géométrique préliminaire en 2D sur un seul niveau : les pentes, hauteurs libres, structures, règles incendie et trajectoires réelles de braquage ne sont pas simulées. La détection automatique et le solveur à temps borné peuvent comporter des erreurs ou omissions.</p>' +
      '<p><b>Dimensions et conformité à faire valider par un professionnel.</b></p>' +
      `<p><small>Version de l’application : <b>${esc(ver)}</b></small></p>`,
  );
}

function buildUsageState(study, classifier) {
  const visionOn = Boolean(study?.parametres?.vision);
  if (!visionOn) {
    return {
      badge: 'Modèle non sollicité',
      cls: 'neutral',
      detail: 'La détection OpenCV est désactivée pour cette étude ; seuls les calques CAO déclarés sont utilisés.',
    };
  }
  if (!classifier?.disponible) {
    return {
      badge: 'Modèle non disponible',
      cls: 'warn',
      detail:
        (classifier?.detail || 'Binaire du classifieur absent.') +
        ' OpenCV fonctionne uniquement avec les règles géométriques.',
    };
  }
  const features = Array.isArray(study?.features) ? study.features : [];
  const withSource = features.filter((f) => typeof f?.source === 'string');
  if (withSource.length) {
    const usedCount = withSource.filter((f) => f.source === 'modele').length;
    if (usedCount > 0) {
      return {
        badge: `Modèle sollicité (${usedCount} objet${usedCount > 1 ? 's' : ''})`,
        cls: 'ok',
        detail: 'Objets classés par le modèle Random Forest selon les données transmises par le moteur.',
      };
    }
    return {
      badge: 'Modèle disponible mais non sollicité',
      cls: 'neutral',
      detail: 'Tous les objets du plan ont été résolus par les calques ou les règles géométriques.',
    };
  }
  return {
    badge: 'Usage par objet non détaillé sur cette branche',
    cls: 'neutral',
    detail:
      'OpenCV est actif et le binaire est présent, mais la provenance par objet dépend de la branche opencv (aucun score de confiance n’est fabriqué).',
  };
}

function buildModelHtml(info, study) {
  const appVer = info.version_application || info.version || 'non renseignée';
  const fiche = info.fiche;
  const classifier = info.classifieur || { disponible: false, detail: 'Non disponible.' };
  const usage = buildUsageState(study, classifier);

  const line = (k, v) =>
    '<div class="row line"><span>' + esc(k) + '</span><b>' + v + '</b></div>';

  const stateHeader =
    line('Version de l’application', esc(appVer)) +
    line('Version de la fiche du modèle', fiche ? esc(fiche.version) : 'Fiche non disponible') +
    line(
      'Disponibilité du classifieur binaire',
      `<span class="status-pill ${classifier.disponible ? 'ok' : 'warn'}">${
        classifier.disponible ? 'Classifieur disponible' : 'Modèle non disponible'
      }</span>`,
    ) +
    line(
      'État pour l’étude affichée',
      `<span class="status-pill ${usage.cls}">${esc(usage.badge)}</span>`,
    ) +
    `<p><small>${esc(usage.detail)}</small></p>`;

  if (!fiche) {
    return (
      stateHeader +
      '<p>' +
      esc(info.erreur || 'Aucune fiche models/shape_classifier.json disponible sur cette branche.') +
      '</p>' +
      `<p><small>${esc(info.avertissement_presence || '')}</small></p>`
    );
  }

  const data = fiche.donnees && typeof fiche.donnees === 'object' ? fiche.donnees : {};
  const params = fiche.parametres && typeof fiche.parametres === 'object' ? fiche.parametres : {};
  const metriques = fiche.metriques && typeof fiche.metriques === 'object' ? fiche.metriques : {};
  const globalM = metriques.global && typeof metriques.global === 'object' ? metriques.global : null;
  const byClass = metriques.par_classe && typeof metriques.par_classe === 'object' ? metriques.par_classe : {};

  const entries = [];
  if (globalM) entries.push(['Global (macro)', globalM]);
  for (const [clsName, m] of Object.entries(byClass)) {
    entries.push([clsName, m]);
  }
  const rows = entries
    .map(
      ([name, m]) =>
        '<tr>' +
        `<th>${esc(name)}</th>` +
        `<td>${fmtMetric(m?.precision)}</td>` +
        `<td>${fmtMetric(m?.rappel)}</td>` +
        `<td>${fmtMetric(m?.f1)}</td>` +
        '</tr>',
    )
    .join('');

  const paramSummary = Object.entries(params)
    .map(([k, v]) => `${k}=${v}`)
    .join(', ');

  const docLimits = Array.isArray(info.limites_documentees) ? info.limites_documentees : null;
  const limitsHtml = docLimits?.length
    ? '<ul class="model-limits">' + docLimits.map((item) => `<li>${esc(item)}</li>`).join('') + '</ul>'
    : '<p><small>Limites détaillées issues de <code>docs/modele.md</code> non disponibles sur cette branche avant assemblage avec <code>opencv</code>.</small></p>';

  return (
    stateHeader +
    line('Date de la fiche', esc(fiche.date)) +
    line('Algorithme', esc(fiche.algorithme) + (paramSummary ? ` (${esc(paramSummary)})` : '')) +
    line(
      'Données d’entraînement / test',
      `${esc(data.nb_entrainement)} entraînement · ${esc(data.nb_test)} test` +
        (data.graine != null ? ` · graine ${esc(data.graine)}` : ''),
    ) +
    line('Empreinte données / modèle', `${esc(shortSha(data.sha256))} / ${esc(shortSha(fiche.sha256_modele))}`) +
    (rows
      ? '<div class="tablewrap model-metrics-wrap"><table><thead><tr>' +
        '<th>Classe</th><th>Précision</th><th>Rappel</th><th>F1</th>' +
        '</tr></thead><tbody>' +
        rows +
        '</tbody></table></div>'
      : '<p>Métriques absentes de la fiche JSON.</p>') +
    '<div class="model-caveat">' +
    `<p><b>Limites :</b> ${esc(info.avertissement_synthetique)}</p>` +
    `<p>${esc(info.avertissement_presence)}</p>` +
    limitsHtml +
    '</div>'
  );
}

export async function showModel(modal, study = null) {
  const info = await loadModelCard();
  modal('Fiche du modèle · Reconnaissance des formes', buildModelHtml(info, study), true);
}

export async function renderModelCardSection(container, study) {
  if (!container) return;
  try {
    const info = await loadModelCard();
    if (!container.isConnected) return;
    container.innerHTML =
      '<h3>Fiche du modèle · Reconnaissance des formes</h3>' + buildModelHtml(info, study);
  } catch (err) {
    if (!container.isConnected) return;
    container.innerHTML =
      '<h3>Fiche du modèle · Reconnaissance des formes</h3>' +
      `<p>${esc(err?.message || 'Informations sur le modèle indisponibles.')}</p>`;
  }
}
