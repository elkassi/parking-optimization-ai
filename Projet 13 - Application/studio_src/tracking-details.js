// Suivi MLflow visible dans Parkform : détail d'une étude (Analyse → Traçabilité)
// et résumé des expériences (Données et versions). Lecture seule, aucun run créé.

import { apiFetch } from './access.js';

const esc = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (s) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[s],
  );
const num = (n, d = 2) =>
  n == null ? '—' : Number(n).toLocaleString('fr-FR', { maximumFractionDigits: d });
const row = (k, v) =>
  '<div class="row line"><span>' + esc(k) + '</span><b>' + esc(v ?? '—') + '</b></div>';
const scores = (x) =>
  'Précision ' + num(x?.precision) + ' · Rappel ' + num(x?.rappel) + ' · F1 ' + num(x?.f1);
const short = (v) => (v ? String(v).slice(0, 12) + '…' : '—');
const note = (t, warn = false) =>
  '<p class="tracking-note' + (warn ? ' warn' : '') + '">' + esc(t) + '</p>';
const openLink = (url) =>
  url
    ? '<a class="outline tracking-link" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">Ouvrir MLflow</a>'
    : '';

const LECTURE = {
  ok: 'Run lu et cohérent avec l’étude',
  aucun_run: 'Aucun run lié à cette étude',
  désactivé: 'Suivi désactivé (P13_MLFLOW_DISABLED)',
  indisponible: 'MLflow indisponible sur ce poste',
  incoherent: 'Identifiants incohérents',
  verification_impossible: 'Vérification impossible',
  non_lu: 'Non lu',
};

async function getJson(url) {
  const r = await apiFetch(url, { headers: { Accept: 'application/json' } });
  if (!r.ok) throw Object.assign(new Error('HTTP ' + r.status), { code: r.status });
  return r.json();
}

export function studyTrackingHtml(d) {
  const lignes = (d.profils || [])
    .map((p) => {
      const ecart = p.concordant === false ? ' class="tracking-diff"' : '';
      return (
        '<tr' + ecart + '><th>' + esc(p.profil) + '</th><td>' + num(p.places_sqlite, 0) +
        '</td><td>' + num(p.pmr_sqlite, 0) + '</td><td>' + num(p.places_mlflow, 0) +
        '</td><td>' + num(p.pmr_mlflow, 0) + '</td></tr>'
      );
    })
    .join('');
  return (
    row('Lecture MLflow', LECTURE[d.lecture] || d.lecture) +
    row('Expérience', d.experience) +
    row('Run', short(d.run_id)) +
    row('État du run', d.statut_run) +
    (d.temps_calcul_s != null ? row('Temps suivi', num(d.temps_calcul_s) + ' s') : '') +
    (d.avertissement ? note(d.avertissement, true) : '') +
    (lignes
      ? '<div class="tablewrap"><table><thead><tr><th>Profil</th><th>Places SQLite</th><th>PMR SQLite</th>' +
        '<th>Places MLflow</th><th>PMR MLflow</th></tr></thead><tbody>' + lignes + '</tbody></table></div>'
      : '') +
    (d.lecture === 'ok' ? '' : note('Les colonnes MLflow restent vides tant qu’aucun run cohérent n’est lu.')) +
    openLink(d.mlflow_ui)
  );
}

export function summaryHtml(s) {
  const m = s.modele || {};
  const fiche = m.fiche_locale;
  const versions = (m.versions || [])
    .map((v) => {
      const classes = Object.entries(v.par_classe || {})
        .map(([c, x]) => row(c, scores(x)))
        .join('');
      const params = Object.entries(v.parametres || {})
        .map(([k, x]) => k + ' = ' + x)
        .join(', ');
      return (
        '<details><summary>Version ' + esc(v.version || '?') + ' · ' + esc(v.algorithme || '—') +
        '</summary>' +
        row('Date', v.date) +
        row('Paramètres', params || '—') +
        row('Empreinte des données', short(v.donnees_sha256)) +
        row('Empreinte du modèle', short(v.sha256_modele)) +
        row('Global', scores(v.global)) +
        classes +
        row('Artefact .joblib', v.artefacts?.joblib ? 'Disponible' : 'Absent') +
        row('Artefact .json', v.artefacts?.json ? 'Disponible' : 'Absent') +
        '</details>'
      );
    })
    .join('');
  return (
    '<h3>Suivi des études · ' + esc(s.etudes?.experience) + '</h3>' +
    row('Module', s.module) +
    row('Runs enregistrés', s.etudes?.runs) +
    note('Un run est créé ou complété lors de « Enregistrer ». Générer, prévisualiser ou afficher ne crée aucun run.') +
    '<h3>Suivi du modèle · ' + esc(m.experience) + '</h3>' +
    (fiche
      ? row('Fiche locale', 'Version ' + (fiche.version || '?') + ' · ' +
          (m.fiche_enregistree === true ? 'enregistrée dans MLflow' :
           m.fiche_enregistree === false ? 'pas encore enregistrée' : 'non vérifiée'))
      : row('Fiche locale', 'Absente')) +
    (versions || note('Aucune version du modèle enregistrée. Lancez « python suivi_mlflow.py --modele ».')) +
    note('Ces scores sont mesurés sur des formes synthétiques. Ils ne sont ni la confiance d’un objet détecté, ni une performance sur des plans réels.') +
    openLink(s.mlflow_ui)
  );
}

export async function fillStudyTracking(target, api, analyseId) {
  if (!target) return;
  if (!analyseId) {
    target.innerHTML = note('Enregistrez l’étude pour la suivre dans MLflow.');
    return;
  }
  target.innerHTML = note('Lecture du suivi…');
  try {
    target.innerHTML = studyTrackingHtml(await getJson(api + 'tracking/' + encodeURIComponent(analyseId)));
  } catch (err) {
    target.innerHTML = note(err.code === 404 ? 'Étude introuvable dans la base locale.' : 'Suivi illisible pour le moment.', true);
  }
}

export async function fillSummary(target, api) {
  if (!target) return;
  target.innerHTML = note('Lecture des expériences…');
  try {
    target.innerHTML = summaryHtml(await getJson(api + 'tracking'));
  } catch {
    target.innerHTML = note('Résumé MLflow illisible pour le moment.', true);
  }
}
