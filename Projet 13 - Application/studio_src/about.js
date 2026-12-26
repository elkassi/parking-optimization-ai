// Aide d’accueil et fiche du modèle.
const esc = (v) =>
  String(v ?? 'non renseigné').replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
const num = (v) => (typeof v === 'number' ? v.toFixed(2) : '—');

async function load() {
  const r = await fetch('/studio-api/about');
  if (!r.ok) throw new Error('Informations indisponibles.');
  return r.json();
}

export async function showHelp(modal) {
  const { version } = await load();
  modal(
    'Aide',
    '<p>Parkform lit le plan d’un niveau (DXF ou DWG) et propose des implantations de parking.</p>' +
      '<ol><li>Choisir ou importer un plan.</li><li>Vérifier l’unité, les calques et les réglages.</li>' +
      '<li>Lancer le calcul.</li><li>Comparer les variantes.</li><li>Exporter celles retenues.</li></ol>' +
      '<p><b>Limites :</b> étude préliminaire en 2D sur un niveau. La détection et le calcul peuvent ' +
      'se tromper. Dimensions et conformité à faire valider par un professionnel.</p>' +
      `<p><small>Version de l’application : ${esc(version)}</small></p>`,
  );
}

export async function showModel(modal) {
  const { fiche, erreur } = await load();
  if (!fiche) {
    modal('Fiche du modèle', `<p>${esc(erreur || 'Aucune fiche de modèle disponible.')}</p>`);
    return;
  }
  const data = fiche.donnees || {};
  const rows = Object.entries({
    Global: fiche.metriques?.global,
    ...fiche.metriques?.par_classe,
  })
    .map(
      ([name, m]) =>
        `<tr><td>${esc(name)}</td><td>${num(m?.precision)}</td><td>${num(m?.rappel)}</td><td>${num(m?.f1)}</td></tr>`,
    )
    .join('');
  modal(
    'Fiche du modèle',
    `<p>Version ${esc(fiche.version)} · ${esc(fiche.date)} · ${esc(fiche.algorithme)}</p>` +
      `<p>Entraînement : ${esc(data.nb_entrainement)} formes · Test : ${esc(data.nb_test)} formes</p>` +
      '<table style="width:100%"><tr><th>Classe</th><th>Précision</th><th>Rappel</th><th>F1</th></tr>' +
      rows +
      '</table><p><b>Limites :</b> mesures sur des formes synthétiques ; elles ne valident pas la ' +
      'précision sur des parkings réels. Cette fiche ne prouve pas que le modèle est utilisé par ' +
      'l’étude affichée.</p>',
    true,
  );
}
