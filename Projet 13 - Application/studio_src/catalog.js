import './catalog.css';

const sections = {
  studies: 'Historique local',
  plans: 'Plans',
  versions: 'Données et versions',
};
const tracking = {
  lie: 'Étude reliée',
  genere: 'Calcul suivi, étude à rattacher',
  indisponible: 'Module indisponible',
  desactive: 'Suivi désactivé',
  erreur: 'Échec du suivi',
  en_attente: 'Rattachement en attente',
  historique: 'Étude antérieure au suivi',
  liaison_incomplete: 'Rattachement incomplet',
};
const date = (value) => new Date(value).toLocaleString('fr-FR');

function recovery(v) {
  if (!v.version_dvc)
    return 'Vérifiez la présence et le contenu de donnees/garage.json.dvc dans votre copie du dépôt.';
  if ([v.fichier, v.cache].includes('modifié'))
    return 'Le contenu diffère de la version attendue. Conservez une copie de vos modifications avant toute synchronisation.';
  if (!v.indexe || v.cache !== 'vérifié' || v.fichier !== 'vérifié')
    return 'Dans le dossier de l’application, lancez « Synchroniser DVC.bat » pour récupérer le jeu et l’indexer, puis rouvrez cette fenêtre.';
  return 'Le fichier et le cache correspondent à la version attendue. Les plans sont indexés dans SQLite.';
}

export function catalogView(page, { html, fmt, row, ic, runId }) {
  const { sqlite: db, section, total, offset, limit, items } = page;
  const tabs = Object.entries(sections).map(([key, name]) =>
    `<button data-action="history" data-value="${key}" class="${key === section ? 'active' : ''}"
      aria-pressed="${key === section}">${name}</button>`
  ).join('');
  const counts = [
    ['Plans', db.plans], ['Versions DVC', db.jeux],
    ['Études', db.analyses], ['Variantes', db.variantes],
  ].map(([label, value]) => `<div><small>${label}</small><b>${fmt(value)}</b></div>`).join('');
  const pages = total > limit || offset > 0 ? `
    <nav class="row" aria-label="Pages du catalogue">
      <button data-action="history" data-value="${html(section)}:${Math.max(0, offset - limit)}"
        ${offset ? '' : 'disabled'}>Précédente</button>
      <small>Page ${Math.floor(offset / limit) + 1} sur ${Math.ceil(total / limit)}</small>
      <button data-action="history" data-value="${html(section)}:${offset + limit}"
        ${offset + limit >= total ? 'disabled' : ''}>Suivante</button>
    </nav>` : '';

  function study(a) {
    return `<article>
      <button class="pick" data-action="reopen" data-value="${html(a.analyse_id)}">
        ${ic('file-box')}<div>${html(a.fichier)}
          <small>${html(date(a.cree_le))} · ${fmt(a.nb_variantes)} variantes</small>
        </div><small>${fmt(a.meilleure_capacite)} places</small>${ic('chevron-right')}
      </button>
      <details><summary>Références de l’étude</summary>
        ${row('Étude', a.analyse_id)}
        ${row('Génération', a.generation_id)}
        ${row('SHA-256 du plan', a.plan_sha256)}
        ${row('Version DVC', a.version_dvc || 'Aucune version associée')}
        ${row('Suivi MLflow', tracking[a.suivi_mlflow] || 'État indisponible')}
        ${row('Run MLflow', a.run_id)}
        ${a.version_dvc ? '' : '<p>Aucun jeu indexé ne correspondait à ce plan lors du calcul. Synchroniser DVC préserve les études passées.</p>'}
      </details>
    </article>`;
  }

  function plan(p) {
    return `<details><summary>${html(p.premier_fichier)}
      <small>${fmt(p.analyses)} études · ${fmt(p.versions)} versions DVC</small></summary>
      ${row('Ajouté le', date(p.enregistre_le))}
      ${row('SHA-256 du plan', p.sha256)}
    </details>`;
  }

  function version(v) {
    return `<details><summary>${html(date(v.importe_le))} · ${fmt(v.plans.length)} plans
      <small>${html(v.version_dvc)}</small></summary>
      ${v.plans.map((p) => `<h3>${html(p.fichier)}</h3>
        ${row('Unité source', p.unite_source)}
        ${row('Largeur × hauteur', fmt(p.largeur_m, 3) + ' × ' + fmt(p.hauteur_m, 3) + ' m')}
        ${row('SHA-256 du plan', p.plan_sha256)}`).join('')}
    </details>`;
  }

  const unavailable = db.status === 'indisponible';
  let content = '';
  if (section === 'versions') {
    const { dvc: v, mlflow: ml } = page;
    content = `<h3>Jeu de démonstration · donnees/garage.json</h3>
      ${row('Version attendue', v.version_dvc)}
      ${row('Pointeur DVC', v.pointeur)}
      ${row('Fichier', v.fichier)}
      ${row('Cache DVC', v.cache)}
      ${row('Index SQLite', v.index)}
      <p>${recovery(v)}</p>
      <h3>Versions DVC · dernière synchronisation</h3>
      ${items.map(version).join('') || (unavailable ? '' : '<p>Aucune version indexée. Les études restent consultables.</p>')}
      ${pages}
      <h3>Suivi des calculs · MLflow</h3>
      ${row('Module', ml.status)}
      ${row('Expérience', ml.experiment)}
      ${row('Dernier run de cette étude', runId)}
      <p>Ouvrez les références d’une étude dans l’historique pour retrouver son identifiant MLflow.</p>`;
  } else if (!unavailable && section === 'plans') {
    content = (items.length
      ? '<p>Chaque empreinte SHA-256 identifie un contenu de fichier. Les plans importés peuvent avoir des études sans appartenir à un jeu DVC.</p>' + items.map(plan).join('')
      : '<p>Aucun plan enregistré. Enregistrez une étude ou synchronisez le jeu DVC.</p>') + pages;
  } else if (!unavailable) {
    content = (items.map(study).join('') ||
      '<p>Aucune étude enregistrée. Utilisez « Enregistrer » sur une implantation pour la retrouver ici.</p>') + pages;
  }
  return `<section class="catalog">
    <div class="tabs">${tabs}</div>
    <small>Base locale SQLite · ${html(db.status)} · lecture seule</small>
    <div class="catalog-counts">${counts}</div>
    ${unavailable ? '<p role="alert">Vérifiez la version du fichier SQLite et ses droits d’accès, puis rouvrez cette fenêtre.</p>' : ''}
    ${content}
  </section>`;
}
