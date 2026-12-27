import './style.css';
import { apiFetch } from './access.js';
import { renderBenchmarks } from './benchmarks.js';
import { catalogView } from './catalog.js';
import { renderVisionDetails, renderVisionCompare } from './vision-details.js';
import { Viewer, preview } from './map.js';
import { fillStudyTracking, fillSummary } from './tracking-details.js';
import { refreshVersionBadge, renderModelCardSection, showHelp, showModel } from './about.js';
import { mountSlot } from './extensions.js';
import {
  createIcons,
  Pentagon,
  Columns2,
  ScanLine,
  History,
  Save,
  Download,
  RotateCcw,
  X,
  Play,
  SlidersHorizontal,
  Layers,
  ChevronDown,
  Sparkles,
  Maximize,
  Minimize,
  Plus,
  Minus,
  Scan,
  ChevronRight,
  FolderOpen,
  FileBox,
  ArrowLeftRight,
  CarFront,
  Route,
  Accessibility,
  Check,
  Settings2,
  LandPlot,
  Gauge,
  Waypoints,
  Upload,
  FileUp,
  MapPin,
  Database,
  Clock,
  FileText,
  Files,
  FileArchive,
  FileCode2,
  CheckCircle2,
  ArrowUpRight,
  ArrowRight,
  Send,
  TriangleAlert,
  Info,
  ChartNoAxesColumn,
  SquareParking,
  Ratio,
  Eye,
  Focus,
  Move3d,
  Box,
} from 'lucide';
const $ = (sel) => document.querySelector(sel),
  all = (sel) => [...document.querySelectorAll(sel)];
const icons = () =>
  createIcons({
    icons: {
      Pentagon,
      Columns2,
      ScanLine,
      History,
      Save,
      Download,
      RotateCcw,
      X,
      Play,
      SlidersHorizontal,
      Layers,
      ChevronDown,
      Sparkles,
      Maximize,
      Minimize,
      Plus,
      Minus,
      Scan,
      ChevronRight,
      FolderOpen,
      FileBox,
      ArrowLeftRight,
      CarFront,
      Route,
      Accessibility,
      Check,
      Settings2,
      LandPlot,
      Gauge,
      Waypoints,
      Upload,
      FileUp,
      MapPin,
      Database,
      Clock,
      FileText,
      Files,
      FileArchive,
      FileCode2,
      CheckCircle2,
      ArrowUpRight,
      ArrowRight,
      Send,
      TriangleAlert,
      Info,
      ChartNoAxesColumn,
      SquareParking,
      Ratio,
      Eye,
      Focus,
      Move3d,
      Box,
    },
    attrs: { 'stroke-width': 1.8, 'aria-hidden': true },
  });
const ic = (n) => '<i data-lucide="' + n + '"></i>';
const html = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (s) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[s],
  );
const fmt = (n, d = 1) =>
  n == null ? '—' : Number(n).toLocaleString('fr-FR', { maximumFractionDigits: d });
const option = (v, name, selected) =>
  '<option value="' +
  html(v) +
  '"' +
  (v === selected ? ' selected' : '') +
  '>' +
  html(name) +
  '</option>';
const titles = { A: 'Capacité', B: 'Circulation', C: 'Accès PMR', D: 'Compromis' };
const description = {
  A: 'Plus grand nombre de places trouvé',
  B: 'Manœuvres et dégagements favorisés',
  C: 'Distance piétonne PMR réduite',
  D: 'Équilibre entre capacité, circulation et accès',
};
const kinds = {
  emprise: 'Emprise',
  mur: 'Mur',
  poteau: 'Poteau',
  porte: 'Porte',
  escalier: 'Escalier',
  ascenseur: 'Ascenseur',
  rampe: 'Rampe',
  acces_vehicule: 'Accès véhicules',
  acces_pieton: 'Accès piéton',
  exclusion: 'Zone exclue',
  ignore: 'Ignorer',
};
const label = (k) => kinds[k] || k;
const limits = {
  width: [1.8, 4, 0.1],
  depth: [3.5, 8, 0.1],
  min_pmr: [0, 20, 1],
  aisle_width: [3, 9, 0.1],
  pmr_width: [2.8, 5, 0.1],
  transfer_width: [0.5, 1.8, 0.1],
  pedestrian_width: [0.9, 3, 0.1],
  clearance: [0, 2, 0.05],
  circulation_retention: [90, 100, 1],
  solve_seconds: [1, 30, 0.5],
  variants: [1, 4, 1],
};
const layerNames = {
  edge: 'Limite du terrain',
  stalls: 'Places de stationnement',
  roads: 'Voies de circulation',
  pmr: 'Cheminements PMR',
  features: 'Éléments du plan',
  cars: 'Véhicules illustratifs',
  context: 'Contexte urbain illustratif',
};
const layers = Object.fromEntries(Object.keys(layerNames).map((k) => [k, true]));
const dialog = $('#modal'),
  api = '/studio-api/';
let upload,
  plans = [],
  source,
  study,
  settings,
  selected,
  kind,
  mode = 'design',
  dim = 3,
  rankLimit = 0,
  compareProfiles = [],
  compareAngles = [],
  compareCustomized = false,
  assistantHistory = [],
  tracked,
  viewer,
  waiting,
  toastTimer;
const active = () => study.variantes.find((v) => v.profil === selected);
const withDefaults = (p) => ({ adaptive_access: false, ...p });
const dirty = () => JSON.stringify(withDefaults(study.parametres)) !== JSON.stringify(withDefaults(settings));
const initial = () =>
  structuredClone(plans.find((p) => p.id === source.id)?.settings || plans[0].settings);
function toast(message, error = false) {
  const node = $('#toast');
  node.hidden = false;
  node.textContent = message;
  node.classList.toggle('error', error);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (node.hidden = true), error ? 8000 : 4000);
}
function modal(title, content, large = false) {
  dialog.className = large ? 'large' : '';
  dialog.innerHTML =
    '<div class="modalTop"><h2 id="modal-title">' +
    title +
    '</h2><button class="icon" data-action="close" aria-label="Fermer">' +
    ic('x') +
    '</button></div><div class="modalBody">' +
    content +
    '</div>';
  icons();
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
dialog.onclick = (e) => {
  if (e.target === dialog) dialog.close();
};
function failure(err) {
  const message = err.message || 'Le serveur local ne répond pas.';
  if (!study) {
    $('#wait').hidden = true;
    modal(
      'Ouverture impossible',
      '<p>' +
        html(message) +
        '</p><button class="primary" data-action="' +
        (plans.length ? 'plans' : 'reload') +
        '">' +
        (plans.length ? 'Choisir un autre plan' : 'Réessayer') +
        '</button>',
    );
  } else if (dialog.open) {
    $('.dialog-error')?.remove();
    $('.modalBody').insertAdjacentHTML(
      'afterbegin',
      '<p class="dialog-error">' + html(message) + '</p>',
    );
    $('.modalBody').scrollTop = 0;
  } else toast(message, true);
}
async function request(url, opts = {}, binary = false) {
  const r = await apiFetch(url, { signal: waiting?.signal, ...opts });
  if (!r.ok) {
    const info = await r.json().catch(() => ({}));
    const msg =
      typeof info.detail === 'string'
        ? info.detail
        : 'Erreur de traitement (' + r.status + '). Vérifiez le plan et les paramètres.';
    throw Object.assign(new Error(msg), { code: r.status });
  }
  return binary ? r.blob() : r.json();
}
async function busy(title, fn, cancel = false) {
  if (waiting) return;
  dialog.close();
  $('#toast').hidden = true;
  const controller = new AbortController();
  waiting = controller;
  const block = $('#wait');
  block.hidden = false;
  block.innerHTML =
    '<div class="white"><i class="spinner"></i><strong>' +
    title +
    '</strong><span id="elapsed"></span>' +
    (cancel ? '<button class="outline" data-action="stop">Arrêter l’attente</button>' : '') +
    '</div>';
  const start = Date.now();
  const interval = setInterval(() => {
    $('#elapsed').textContent = Math.floor((Date.now() - start) / 1000) + ' s';
  }, 1000);
  try {
    await fn();
  } catch (err) {
    if (err.name !== 'AbortError') failure(err);
    else toast('Affichage interrompu. Le calcul peut continuer sur le serveur.');
  } finally {
    clearInterval(interval);
    waiting = null;
    block.hidden = true;
  }
}
function post(path, src, params) {
  const body = new FormData();
  if (src.id) body.set('plan_id', src.id);
  else body.set('fichier', src.file);
  body.set('parametres', JSON.stringify(params));
  return request(api + path, { method: 'POST', body });
}
function loadPlan(src) {
  busy(
    'Lecture du plan',
    async () => {
      let d;
      if (src.id && src.precalcule)
        try {
          d = await request(api + 'sample/' + src.id);
        } catch (err) {
          if (err.code !== 404) throw err;
        }
      d ??= await post('preview', src, src.settings || {});
      apply(d, src, d.token ? 'sample' : 'preview');
    },
    !!src.file,
  );
}
function apply(data, src, state, prefer) {
  study = data;
  source = src;
  kind = state;
  tracked = state === 'history' ? data : data.tracking || {};
  settings = withDefaults(structuredClone(data.parametres));
  rankLimit = 0;
  compareProfiles = (data.variantes || []).map((l) => l.profil);
  compareAngles = (data.essais_angles || []).map((a) => a.angle_deg);
  compareCustomized = false;
  selected = data.variantes.find((l) => l.profil === prefer)?.profil || data.variantes[0]?.profil;
  const title = src.name || data.plan.fichier;
  $('#project').innerHTML = ic('folder-open') + '<span>' + html(title) + '</span>' + ic('chevron-down');
  document.title = title + ' · Parkform';
  dim = selected ? 3 : 2;
  Object.keys(layers).forEach((k) => (layers[k] = true));
  panel();
  switchMode('design');
  updateActions();
  if (!selected && kind !== 'preview')
    toast('Aucune implantation trouvée. Consultez les observations dans Analyse.', true);
}
function switchMode(next, limit = 0) {
  $('#layers').hidden = true;
  document.body.classList.remove('show-settings', 'expand');
  mode = next;
  rankLimit = limit;
  $('#design').hidden = mode !== 'design';
  $('#report').hidden = mode === 'design';
  $('#inspector').hidden = mode !== 'design';
  all('nav button').forEach((b) =>
    b.setAttribute('aria-current', b.dataset.value === mode ? 'page' : 'false'),
  );
  all('nav button').forEach((b) => b.classList.toggle('active', b.dataset.value === mode));
  const full = $('[data-action=expand]');
  full.innerHTML = ic('maximize');
  full.title = 'Agrandir le plan';
  full.setAttribute('aria-label', full.title);
  if (mode === 'design') renderPlan();
  else {
    $('#report').scrollTop = 0;
    mode === 'compare' ? comparison() : analysis();
  }
  updateActions();
  icons();
}
function updateActions() {
  const changed = dirty(),
    saved = !!tracked.analyse_id;
  $('#save').disabled = !study.token || saved || changed;
  $('#save').innerHTML =
    ic(saved ? 'check' : 'save') + '<span>' + (saved ? 'Enregistrée' : 'Enregistrer') + '</span>';
  $('#export').disabled = !selected || changed;
  $('#export').innerHTML = ic('download') + (kind === 'history' ? 'JSON' : 'Exporter');
  $('#notice').textContent = changed
    ? 'Modifications en attente de calcul'
    : kind === 'history'
      ? 'Archive en lecture seule'
      : kind === 'preview'
        ? 'Plan prêt pour le calcul'
        : '';
  $('#notice').hidden = !$('#notice').textContent;
  $('#generate').disabled = kind === 'history';
  icons();
}
const angles = [
  ['auto', 'Auto'],
  [90, '90°'],
  [60, '60°'],
  [45, '45°'],
  [0, 'Parallèle'],
];
function angleIcon(a) {
  if (a === 'auto') return ic('sparkles');
  const shift = { 90: 0, 60: 5, 45: 9 }[a],
    w = (28 - shift) / 3;
  return (
    '<svg width="30" height="19" viewBox="-1 0 30 18" fill="none" aria-hidden="true"><path stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" d="M0 16H' +
    (28 - shift) +
    ' ' +
    [0, 1, 2, 3].map((i) => 'M' + w * i + ' 16l' + shift + ' -14').join(' ') +
    '"/></svg>'
  );
}
function number(k, title, suffix = 'm', stepper = false) {
  const [min, max, step] = limits[k];
  const control = (sign, n) =>
    '<button class="icon" aria-label="' +
    (sign === 'plus' ? 'Augmenter' : 'Réduire') +
    ' · ' +
    title +
    '" data-action="step" data-value="' +
    k +
    '" data-by="' +
    n +
    '">' +
    ic(sign) +
    '</button>';
  return (
    '<div class="' +
    (stepper ? 'row field' : 'field') +
    '"><label for="' +
    k +
    '">' +
    title +
    '</label><div class="input' +
    (stepper ? ' stepped' : '') +
    '">' +
    (stepper ? control('minus', -1) : '') +
    '<input type="number" lang="fr" id="' +
    k +
    '" data-setting="' +
    k +
    '" min="' +
    min +
    '" max="' +
    max +
    '" step="' +
    (step === 1 ? 1 : 'any') +
    '" value="' +
    settings[k] +
    '"><span>' +
    suffix +
    '</span>' +
    (stepper ? control('plus', 1) : '') +
    '</div></div>'
  );
}
function toggle(k, t, values = settings) {
  return (
    '<label class="row toggle">' +
    t +
    '<input type="checkbox" ' +
    (values === layers ? 'data-layer' : 'data-setting') +
    '="' +
    k +
    '" ' +
    (values[k] ? 'checked' : '') +
    '></label>'
  );
}
function freeSpaceSection() {
  const l = active();
  if (!l) return '';
  const totalFree = l.indicateurs?.surface_libre_m2;
  const diag = l.diagnostic_surface_libre_m2;
  const entries = diag && typeof diag === 'object' ? Object.entries(diag) : [];
  return (
    '<section><h3>' +
    ic('land-plot') +
    'Surface libre · ' +
    html(l.profil) +
    '</h3>' +
    '<div class="free-causes">' +
    row('Total disponible restant', totalFree != null ? fmt(totalFree, 2) + ' m²' : '—') +
    (entries.length
      ? entries.map(([cause, area]) => row(cause, fmt(area, 2) + ' m²')).join('')
      : '<small>Détail par cause non disponible dans cette archive.</small>') +
    '</div></section>'
  );
}
function panel() {
  const file = study.plan.fichier;
  $('#params').innerHTML =
    '<div class="source"><label>Plan source</label><button data-action="plans" title="Changer le plan">' +
    ic('file-box') +
    '<div><b>' +
    html(file) +
    '</b><small>' +
    fmt(study.plan.surface_m2, 2) +
    ' m² · ' +
    html(file.split('.').pop().toUpperCase()) +
    '</small></div>' +
    ic('arrow-left-right') +
    '</button></div>' +
    '<fieldset ' +
    (kind === 'history' ? 'disabled' : '') +
    '><section><h3>' +
    ic('car-front') +
    'Stationnement</h3><label>Angle des places</label><div class="angles">' +
    angles
      .slice(0, 4)
      .map(
        ([a, t]) =>
          '<button data-action="angle" data-value="' +
          a +
          '" aria-pressed="' +
          (settings.angle === a) +
          '">' +
          angleIcon(a) +
          t +
          '</button>',
      )
      .join('') +
    '</div>' +
    (settings.angle === 0 ? '<small>Mode parallèle actif</small>' : '') +
    '<div class="pair">' +
    number('width', 'Largeur') +
    number('depth', 'Longueur') +
    '</div>' +
    number('min_pmr', 'Places PMR min.', '', true) +
    '</section>' +
    '<section><h3>' +
    ic('route') +
    'Circulation</h3>' +
    number('aisle_width', 'Largeur de voie', 'm', true) +
    toggle('multi_aisle', 'Allées multiples') +
    (settings.adaptive_access ? '<small>Accès adaptatif actif</small>' : '') +
    '</section></fieldset>' +
    '<div id="free-diag-host">' +
    freeSpaceSection() +
    '</div>' +
    '<button class="advanced" data-action="advanced">' +
    ic('sliders-horizontal') +
    'Réglages avancés' +
    ic('chevron-right') +
    '</button>' +
    '<button class="advanced data" data-action="history" data-value="data">' +
    ic('database') +
    'Données et versions' +
    ic('chevron-right') +
    '</button>';
  $('#inspector [data-action=reset]').disabled = kind === 'history';
  icons();
}
function advanced() {
  const opts = Object.entries(study.layers || {})
    .map(
      ([name, n]) =>
        '<label class="row"><span>' +
        html(name) +
        ' · ' +
        n +
        '</span><select data-override="' +
        html(name) +
        '">' +
        option('', 'Automatique', '') +
        Object.entries(kinds)
          .map(([k, t]) => option(k, t, settings.layer_overrides?.[name]))
          .join('') +
        '</select></label>',
    )
    .join('');
  modal(
    'Réglages avancés',
    '<fieldset ' +
      (kind === 'history' ? 'disabled' : '') +
      '><h3>Lecture du dessin</h3>' +
      toggle('vision', 'Détecter les formes avec OpenCV') +
      '<div id="vision-model-setting"' + (settings.vision ? '' : ' hidden') + '>' +
      toggle('vision_model', 'Classer les formes restantes avec le modèle ML') +
      '</div>' +
      '<label class="row">Unité source<select data-setting="units">' +
      ['auto', 'm', 'cm', 'mm', 'po', 'pi']
        .map((u) => option(u, u === 'auto' ? 'Automatique' : u, settings.units))
        .join('') +
      '</select></label>' +
      (opts ? '<details><summary>Affectation des calques</summary>' + opts + '</details>' : '') +
      '<h3>Géométrie et accessibilité</h3><div class="pair">' +
      number('pmr_width', 'Largeur PMR') +
      number('transfer_width', 'Bande de transfert') +
      number('pedestrian_width', 'Voie piétonne') +
      number('clearance', 'Marge aux obstacles') +
      '</div>' +
      '<h3>Optimisation</h3><label class="row">Orientation<select data-setting="angle">' +
      angles.map(([a, t]) => option(a, t, settings.angle)).join('') +
      '</select></label>' +
      toggle('adaptive_access', 'Accès adaptatif') +
      '<small>Raccordement calibré et zone de manœuvre réservée pour les seuils inférieurs à la largeur d’allée (étude 2D, sans validation des pentes).</small>' +
      '<div class="pair">' +
      number('circulation_retention', 'Capacité minimale · B', '%') +
      number('solve_seconds', 'Limite par essai', 's') +
      number('variants', 'Variantes', '') +
      '</div></fieldset>' +
      '<div class="foot"><button class="primary" data-action="close">Terminé</button></div>',
  );
}
function setSetting(k, v) {
  settings[k] = v;
  if (k === 'vision' && $('#vision-model-setting')) $('#vision-model-setting').hidden = !v;
  updateActions();
}
function checkNumber(el) {
  const [a, b, step] = limits[el.dataset.setting],
    v = Number(el.value);
  if (el.value === '' || v < a || v > b || (step === 1 && !Number.isInteger(v))) {
    el.value = settings[el.dataset.setting];
    const msg = 'Valeur attendue entre ' + fmt(a, 2) + ' et ' + fmt(b, 2) + '.';
    el.setCustomValidity(msg);
    el.reportValidity();
    el.setCustomValidity('');
    return;
  }
  setSetting(el.dataset.setting, v);
}
function draw() {
  viewer.show(study, active(), { technical: dim === 2, layers });
  all('[data-action=dim]').forEach((b) => b.classList.toggle('active', Number(b.dataset.value) === dim));
  $('#credits').innerHTML =
    (study.plan.attribution?.includes('OpenStreetMap')
      ? '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap</a> '
      : '') +
    (dim === 3 && (layers.context || layers.cars)
      ? (study.plan.attribution?.includes('OpenStreetMap') ? '· ' : '') + 'Décor indicatif'
      : '');
  $('#drawing').setAttribute(
    'aria-description',
    dim === 3
      ? 'Glisser pour pivoter · Maj + glisser pour déplacer · Molette pour zoomer'
      : 'Glisser pour déplacer · Molette pour zoomer',
  );
}
function renderPlan() {
  draw();
  const l = active(),
    m = l?.indicateurs;
  const stat = (icn, value, t) =>
    '<div>' + ic(icn) + '<div><b>' + value + '</b><small>' + t + '</small></div></div>';
  $('#metrics').innerHTML = m
    ? stat('square-parking', m.total, 'Places') +
      stat('accessibility', m.pmr, 'PMR') +
      (selected === 'B'
        ? stat('route', fmt(m.circulation_sur_100) + '<em>/100</em>', 'Circulation')
        : selected === 'C' && m.marche_pmr_m != null
          ? stat('route', fmt(m.marche_pmr_m, 2) + ' m', 'Trajet PMR')
          : stat('route', m.nb_allees || 1, 'Allée' + (m.nb_allees > 1 ? 's' : ''))) +
      stat('gauge', fmt(m.score_sur_100) + '<em>/100</em>', 'Score global')
    : '';
  $('#metrics').hidden = !m;
  $('#metrics').title = l ? description[l.profil] : '';
  const timedOut = study.essais_angles?.some((t) => t.statut === 'Délai atteint');
  const blockReason = timedOut
    ? study.observations?.find((note) => /délai/i.test(note)) ||
      'La recherche a expiré avant de trouver une implantation.'
    : study.diagnostics_acces?.find(
        (d) => d.message && !['raccorde', 'non_retenu', 'candidat', 'selon_variante'].includes(d.statut),
      )?.message ||
      (study.parametres?.adaptive_access ? study.observations?.at(-1) : study.observations?.[0]) ||
      'Vérifiez les accès, les dimensions et les observations.';
  $('#variants').innerHTML = !l
    ? '<div class="empty"><b>' +
      (kind === 'preview'
        ? 'Plan à analyser'
        : timedOut
          ? 'Délai de calcul atteint'
          : 'Aucune variante réalisable trouvée') +
      '</b><span>' +
      (kind === 'preview'
        ? 'Ajustez les paramètres puis générez vos variantes.'
        : html(blockReason)) +
      '</span><button class="outline" data-action="mode" data-value="analysis">Voir l’analyse ' +
      ic('arrow-right') +
      '</button></div>'
    : study.variantes
        .map(
          ({ profil: p, indicateurs: m }) =>
            '<button data-action="select" data-value="' +
            p +
            '" aria-pressed="' +
            (p === selected) +
            '" title="' +
            description[p] +
            '"><div><strong><span class="letter">' +
            p +
            '</span>' +
            titles[p] +
            '</strong><b>' +
            m.total +
            ' <small>places</small></b></div><canvas class="mini" width="260" height="160"></canvas></button>',
        )
        .join('');
  all('.mini').forEach((canvas, i) => preview(canvas, study, study.variantes[i]));
  if ($('#free-diag-host')) $('#free-diag-host').innerHTML = freeSpaceSection();
  icons();
}
function choose(p) {
  if (!study.variantes.some((l) => l.profil === p))
    return toast('Cette variante n’est pas disponible. Générez les quatre variantes.', true);
  selected = p;
  switchMode('design');
}
function pick() {
  const groups = new Set([
    'Maroc',
    'Sous-sols de Tanger',
    'Plans de cours',
    'Démonstrations',
    ...plans.map((p) => p.group),
  ]);
  const normalize = (text) =>
    text
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');
  function catalogue(term = '') {
    return [...groups]
      .map((g) => {
        const rows = plans
          .filter(
            (p) =>
              p.group === g &&
              normalize([p.group, p.name, p.filename].join(' ')).includes(normalize(term.trim())),
          )
          .map(
            (p) =>
              '<button class="pick" data-action="open" data-value="' +
              p.id +
              '">' +
              ic(g === 'Maroc' ? 'map-pin' : 'file-box') +
              html(p.name) +
              '<small>' +
              html(p.filename.split('.').pop().toUpperCase()) +
              '</small>' +
              ic(p.id === source?.id ? 'check' : 'chevron-right') +
              '</button>',
          )
          .join('');
        return rows ? '<h3>' + html(g) + '</h3>' + rows : '';
      })
      .join('');
  }
  modal(
    'Ouvrir un plan',
    '<button class="drop" data-action="upload">' +
      ic('file-up') +
      '<div>Importer mon plan<small>DXF ou DWG · 100 Mo max.</small></div>' +
      ic('upload') +
      '</button>' +
      '<input type="search" id="plan-search" aria-label="Rechercher un plan" placeholder="Rechercher parmi les ' +
      plans.length +
      ' plans">' +
      '<div id="plan-list">' +
      catalogue() +
      '</div>',
  );
  $('#plan-search').oninput = (e) => {
    $('#plan-list').innerHTML = catalogue(e.target.value) || '<p>Aucun plan trouvé.</p>';
    icons();
  };
}
function uploadDialog() {
  const input = upload.settings;
  const opts = Object.entries(upload.layers)
    .map(
      ([name, n]) =>
        '<label class="row"><span>' +
        html(name) +
        ' · ' +
        n +
        '</span><select data-import-layer="' +
        html(name) +
        '">' +
        option('', 'Automatique', '') +
        Object.entries(kinds)
          .map(([k, t]) => option(k, t, input.layer_overrides[name]))
          .join('') +
        '</select></label>',
    )
    .join('');
  modal(
    'Paramètres du dessin',
    '<h3>' +
      html(upload.file.name) +
      '</h3><label class="row">Unité du dessin<select id="upload-unit">' +
      ['auto', 'm', 'cm', 'mm', 'po', 'pi']
        .map((u) => option(u, u === 'auto' ? 'Automatique' : u, input.units))
        .join('') +
      '</select></label><label class="row toggle">Détecter les formes avec OpenCV<input type="checkbox" id="upload-vision" ' +
      (input.vision ? 'checked' : '') +
      '></label><details><summary>Vérifier les calques (' +
      Object.keys(upload.layers).length +
      ')</summary>' +
      opts +
      '</details><div class="foot"><button class="primary" data-action="preview">Ouvrir le plan ' +
      ic('arrow-right') +
      '</button></div>',
  );
}
function openUpload() {
  const src = upload;
  src.settings.units = $('#upload-unit').value;
  src.settings.vision = $('#upload-vision').checked;
  src.settings.layer_overrides = Object.fromEntries(
    all('[data-import-layer]')
      .filter((el) => el.value)
      .map((el) => [el.dataset.importLayer, el.value]),
  );
  busy(
    'Lecture du plan',
    async () => {
      try {
        apply(await post('preview', src, src.settings), src, 'preview');
        upload = null;
      } catch (err) {
        if (err.name !== 'AbortError') uploadDialog();
        throw err;
      }
    },
    true,
  );
}
function fileInput(file) {
  if (!file) return;
  if (!/\.(dwg|dxf)$/i.test(file.name) || file.size > 104857600)
    return failure(new Error('Sélectionnez un fichier DXF ou DWG de 100 Mo maximum.'));
  busy(
    'Lecture des calques',
    async () => {
      const body = new FormData();
      body.set('fichier', file);
      upload = {
        file,
        name: file.name,
        settings: { units: 'auto', vision: false, layer_overrides: {} },
        layers: await request(api + 'layers', { method: 'POST', body }),
      };
      uploadDialog();
    },
    true,
  );
}
function run() {
  const p = selected, src = source, previous = study, requested = settings.min_pmr;
  document.body.classList.remove('show-settings');
  busy(
    'Calcul des variantes',
    async () => {
      const d = await post('solve', src, settings);
      if (source !== src || study !== previous) return;
      if (!d.variantes.length && previous.token && previous.variantes.length) {
        // Le jeton d’export et les éventuels identifiants de suivi restent ceux du calcul valide.
        const pmrChanged = requested !== previous.parametres.min_pmr;
        settings = withDefaults(structuredClone(previous.parametres));
        panel();
        updateActions();
        const msg = pmrChanged
          ? 'Aucune implantation trouvée avec ces paramètres (minimum demandé de ' +
            requested + ' places PMR). Dernier résultat conservé et paramètres rétablis (' +
            settings.min_pmr + ' places PMR minimum).'
          : (d.observations?.[0] || 'Aucune implantation trouvée avec ces paramètres.') +
            ' Dernier résultat conservé et paramètres rétablis.';
        if (pmrChanged && assistantHistory.at(-1)?.action === 'pmr') {
          assistantHistory[assistantHistory.length - 1] = {
            ...assistantHistory.at(-1),
            reply: msg,
          };
        }
        toast(msg, true);
        return;
      }
      apply(d, src, 'solve', p);
      if (d.variantes.length) toast('Calcul terminé en ' + fmt(d.temps_secondes) + ' s');
    },
    true,
  );
}

function row(k, v) {
  return '<div class="row line"><span>' + html(k) + '</span><b>' + html(v ?? '—') + '</b></div>';
}
function heading(t, subtitle) {
  return (
    '<div class="heading"><div><h1>' +
    t +
    '</h1><p>' +
    html(subtitle) +
    '</p></div><button class="outline" data-action="mode" data-value="design">Retour au plan ' +
    ic('arrow-right') +
    '</button></div>'
  );
}
function orderedVariants() {
  const arr = [...study.variantes];
  return rankLimit
    ? arr.sort(
        (a, b) =>
          b.indicateurs.score_sur_100 - a.indicateurs.score_sur_100 ||
          b.indicateurs.total - a.indicateurs.total ||
          a.profil.localeCompare(b.profil),
      )
    : arr;
}
function ranked() {
  return orderedVariants().slice(0, rankLimit || study.variantes.length);
}
function comparison() {
  const allVariants = study.variantes || [];
  const tested = study.essais_angles || [];
  const baseList = ranked();
  const list = baseList.filter((l) => compareProfiles.includes(l.profil));
  const filteredAngles = tested.filter((a) => compareAngles.includes(a.angle_deg));

  $('#report').innerHTML = heading(
    'Comparaison des variantes',
    study.plan.fichier + (rankLimit ? ' · Classement par score global' : ''),
  );
  if (!allVariants.length && !tested.length) {
    $('#report').innerHTML +=
      '<p>Générez des variantes pour les comparer.</p>' +
      (study.token || study.analyse_id
        ? '<div id="ortools-benchmarks" data-parkform-slot="benchmarks"></div>'
        : '');
    if (study.token || study.analyse_id) {
      renderBenchmarks($('#ortools-benchmarks'), study, { apiBase: api, onIcons: icons });
    }
    return;
  }

  const profileFilterHtml = allVariants.length
    ? '<div class="filter-group"><div class="filter-head"><strong>Profils à comparer</strong>' +
      (compareProfiles.length < allVariants.length
        ? '<button class="under" data-action="all-profiles">Tous les profils</button>'
        : '<small>' + compareProfiles.length + ' / ' + allVariants.length + '</small>') +
      '</div><div class="chips" role="group" aria-label="Profils à comparer">' +
      allVariants
        .map(
          ({ profil: p }) =>
            '<button class="chip" data-action="toggle-profile" data-value="' +
            html(p) +
            '" aria-pressed="' +
            compareProfiles.includes(p) +
            '">' +
            html(p + ' · ' + titles[p]) +
            '</button>',
        )
        .join('') +
      '</div></div>'
    : '';

  const angleFilterHtml = tested.length
    ? '<div class="filter-group"><div class="filter-head"><strong>Angles testés à afficher</strong>' +
      (compareAngles.length < tested.length
        ? '<button class="under" data-action="all-angles">Tous les angles</button>'
        : '<small>Sans relancer le solveur</small>') +
      '</div><div class="chips" role="group" aria-label="Angles testés à afficher">' +
      tested
        .map(
          (a) =>
            '<button class="chip" data-action="toggle-angle" data-value="' +
            html(a.angle_deg) +
            '" aria-pressed="' +
            compareAngles.includes(a.angle_deg) +
            '">' +
            html(a.angle_deg + '°') +
            '</button>',
        )
        .join('') +
      '</div></div>'
    : '';

  const filtersBar =
    profileFilterHtml || angleFilterHtml
      ? '<div class="filter-bar">' + profileFilterHtml + angleFilterHtml + '</div>'
      : '';

  const getMetric = (m, k) => {
    if (!m) return null;
    if (k === 'standard' && m.standard == null && m.total != null && m.pmr != null) {
      return m.total - m.pmr;
    }
    return m[k] ?? null;
  };

  const indicators = [
    ['Places', 'total', 1],
    ['Places standard', 'standard', 1],
    ['Dont PMR', 'pmr'],
    ['Angle', 'angle_deg', 0, '°'],
    ['Allées', 'nb_allees'],
    ['Longueur des voies', 'voie_m', 0, ' m'],
    ['Virages', 'virages', -1],
    ['Recul minimal', 'recul_m', 1, ' m'],
    ['Dégagement minimal', 'degagement_min_m', 0, ' m'],
    ['Trajet PMR moyen', 'marche_pmr_m', -1, ' m'],
    ['Surface libre', 'surface_libre_m2', 0, ' m²'],
    ['Surface par place', 'm2_par_place', -1, ' m²'],
    ['Circulation', 'circulation_sur_100', 1, ' / 100'],
    ['Score global', 'score_sur_100', 1, ' / 100'],
  ];

  let variantsBody = '';
  if (!allVariants.length) {
    variantsBody =
      '<section class="block"><p>Aucune variante réalisable n’a été trouvée pour ce plan avec ces paramètres. Consultez les observations dans Analyse.</p></section>';
  } else if (!list.length) {
    variantsBody =
      '<section class="block"><p>Sélectionnez au moins un profil A à D ci-dessus pour afficher les cartes, les graphiques et le tableau comparatif.</p></section>';
  } else {
    const cards = list
      .map(
        ({ profil: p, indicateurs: m }) =>
          '<button class="variant" data-action="select" data-value="' +
          p +
          '"><strong><span class="letter">' +
          p +
          '</span>' +
          titles[p] +
          ic('arrow-up-right') +
          '</strong><canvas width="520" height="260"></canvas><strong>' +
          fmt(m.total) +
          ' places<small>' +
          fmt(m.score_sur_100) +
          ' / 100</small></strong></button>',
      )
      .join('');

    const chartDefs = [
      ['Capacité (places)', 'total', '', null, 0],
      ['Places PMR', 'pmr', '', null, 0],
      ['Score global (/ 100)', 'score_sur_100', '', 100, 2],
      ['Circulation (/ 100)', 'circulation_sur_100', '', 100, 2],
      ['Trajet PMR moyen (m)', 'marche_pmr_m', ' m', null, 2],
      ['Surface libre (m²)', 'surface_libre_m2', ' m²', null, 2],
    ];
    if (allVariants.some((v) => (v.indicateurs?.nb_allees || 1) > 1)) {
      chartDefs.push(
        ['Nombre d’allées', 'nb_allees', '', null, 0],
        ['Longueur totale des axes (m)', 'voie_m', ' m', null, 2],
      );
    }

    const chartsHtml =
      '<div class="charts-grid">' +
      chartDefs
        .map(([chartTitle, key, unit, fixedMax, digits]) => {
          const nums = list
            .map((l) => getMetric(l.indicateurs, key))
            .filter((v) => typeof v === 'number' && !Number.isNaN(v));
          const maxVal = fixedMax || Math.max(1e-6, ...nums, 0);
          const bars = list
            .map((l) => {
              const val = getMetric(l.indicateurs, key);
              const pct = val == null ? 0 : Math.max(0, Math.min(100, (100 * val) / maxVal));
              return (
                '<div class="bar"><b>' +
                html(l.profil + ' · ' + titles[l.profil]) +
                '</b><div><div style="width:' +
                pct.toFixed(2) +
                '%"></div></div><b>' +
                (val == null ? '—' : fmt(val, digits) + unit) +
                '</b></div>'
              );
            })
            .join('');
          return (
            '<section class="block metric-chart" data-chart="' +
            html(key) +
            '"><h3>' +
            ic('chart-no-axes-column') +
            html(chartTitle) +
            '</h3>' +
            bars +
            '</section>'
          );
        })
        .join('') +
      '</div>';

    const table = indicators
      .map(([t, k, best, u = '']) => {
        const vals = list.map((l) => getMetric(l.indicateurs, k));
        const win =
          best && new Set(vals).size > 1
            ? Math.max(...vals.filter((v) => v != null).map((v) => best * v))
            : NaN;
        return (
          '<tr><th>' +
          t +
          '</th>' +
          vals
            .map(
              (v) =>
                '<td class="' +
                (v != null && best * v === win ? 'win' : '') +
                '">' +
                (v == null ? '—' : fmt(v, 2) + u) +
                '</td>',
            )
            .join('') +
          '</tr>'
        );
      })
      .join('');

    const A = list.find((l) => l.profil === 'A')?.indicateurs,
      B = list.find((l) => l.profil === 'B')?.indicateurs;
    let summary = '';
    if (A && B) {
      const delta = B.total - A.total,
        points = B.circulation_sur_100 - A.circulation_sur_100;
      const sign = (v) => (v > 0 ? '+' : '') + fmt(v, 2);
      summary =
        '<div class="diff">' +
        ic('route') +
        '<span><b>Circulation (B) par rapport à Capacité (A)</b></span><span>' +
        sign(delta) +
        ' place' +
        (Math.abs(delta) === 1 ? '' : 's') +
        '</span><span>' +
        sign(points) +
        ' pt' +
        (Math.abs(points) === 1 ? '' : 's') +
        ' de circulation</span><span>' +
        sign(B.surface_libre_m2 - A.surface_libre_m2) +
        ' m² libres</span></div>';
    }

    variantsBody =
      '<div class="comparison">' +
      cards +
      '</div>' +
      summary +
      chartsHtml +
      '<section class="block"><h3>Indicateurs par variante</h3><div class="tablewrap"><table><thead><tr><th>Indicateur</th>' +
      list.map((l) => '<th>' + l.profil + ' · ' + titles[l.profil] + '</th>').join('') +
      '</tr></thead><tbody>' +
      table +
      '</tbody></table></div></section>';
  }

  const maxAngleCap = Math.max(1, ...tested.map((a) => a.meilleure_capacite || 0));
  const angleBarsHtml = !tested.length
    ? '<p>Aucun essai par angle enregistré dans cette étude.</p>'
    : !filteredAngles.length
      ? '<p>Sélectionnez au moins un angle ci-dessus pour afficher les capacités testées.</p>'
      : filteredAngles
          .map(
            (a) =>
              '<div class="bar"><b>' +
              html(a.angle_deg) +
              '°</b><div><div style="width:' +
              (100 * (a.meilleure_capacite || 0)) / maxAngleCap +
              '%"></div></div><b>' +
              (a.meilleure_capacite || '—') +
              '</b></div><small>' +
              html(a.statut) +
              ' · ' +
              fmt(a.voies_testees) +
              ' voies testées</small>',
          )
          .join('') +
        '<p>Nombre maximal de places trouvé par angle.</p>';

  $('#report').innerHTML +=
    (rankLimit
      ? '<button class="under" data-action="mode" data-value="compare">Toutes les variantes du classement</button>'
      : '') +
    filtersBar +
    variantsBody +
    '<div class="two"><section class="block"><h3>' +
    ic('chart-no-axes-column') +
    'Capacité par angle</h3>' +
    angleBarsHtml +
    '</section>' +
    '<section class="block"><h3>Calcul du score global</h3>' +
    Object.entries(study.notation?.poids_normalises || {})
      .map(([k, v]) =>
        row(
          {
            capacite: 'Capacité',
            occupation: 'Occupation',
            acces_pmr: 'Accès PMR',
            circulation: 'Circulation',
          }[k] || k,
          fmt(v * 100) + ' %',
        ),
      )
      .join('') +
    '<details><summary>Détail des critères</summary>' +
    Object.values(study.notation || {})
      .filter((v) => typeof v === 'string')
      .map((v) => '<p>' + html(v) + '</p>')
      .join('') +
    '</details></section></div>' +
    '<div id="ortools-benchmarks" data-parkform-slot="benchmarks"></div>';
  all('.variant canvas').forEach((c, i) => preview(c, study, list[i], true));
  renderBenchmarks($('#ortools-benchmarks'), study, { apiBase: api, onIcons: icons });
}
function visionCompare() {
  busy(
    'Comparaison des lectures',
    async () => {
      const modes = [];
      for (const [vision, vision_model] of [[false, false], [true, false], [true, true]]) {
        const data = await post('preview?evaluer_calques=true', source, {
          ...study.parametres, vision, vision_model,
        });
        if (data.sha256 !== study.sha256) throw new Error('Le fichier a changé. Rouvrez le plan.');
        modes.push(data);
      }
      modal('Comparaison OpenCV', '<div id="vision-comparison"></div>', true);
      renderVisionCompare($('#vision-comparison'), modes, preview);
    },
    true,
  );
}
function analysis() {
  const p = study.plan,
    hyp = p.hypotheses_opencv || [],
    unknown = Object.keys(p.calques_a_verifier || {});
  const facts = Object.entries(p.detections || {})
    .map(([k, v]) => row(label(k), v))
    .join('');
  const info = {
    history: 'Archive SQLite',
    sample: 'Exemple précalculé',
    preview: 'Aperçu du plan',
    solve: 'Résultat du calcul',
  };
  const variant = active();
  // Les anciennes archives peuvent contenir les mesures d'une simple voie candidate.
  const accessDiags = variant?.diagnostics_acces ??
    (study.diagnostics_acces || []).filter((d) => d.statut !== 'raccorde');
  const activeAccess = variant?.acces_adaptatifs?.[0];
  const hypAcces = study.hypotheses_acces;
  const accessBlock =
    accessDiags.length || activeAccess
      ? '<section class="block"><h3>' +
        ic('route') +
        'Accès véhicules et manœuvres</h3>' +
        row('Mode d’accès', study.parametres.adaptive_access ? 'Adaptatif' : 'Classique') +
        (activeAccess
          ? row('Largeur mesurée du seuil', fmt(activeAccess.largeur_seuil_m, 2) + ' m') +
            row('Largeur utilisable du raccordement', fmt(activeAccess.largeur_raccordement_m, 2) + ' m') +
            row('Largeur de l’allée intérieure', fmt(activeAccess.largeur_allee_m, 2) + ' m') +
            row(
              'Trajet de raccordement',
              activeAccess.mode +
                (activeAccess.rayon_braquage_m ? ' · R = ' + fmt(activeAccess.rayon_braquage_m, 2) + ' m' : ''),
            ) +
            row('Zone de manœuvre réservée', fmt(activeAccess.surface_manoeuvre_m2, 2) + ' m²')
          : '') +
        accessDiags
          .map(
            (d) =>
              row(
                'Seuil ' + d.seuil_id + ' (' + fmt(d.largeur_seuil_m, 2) + ' m)',
                d.etude_specifique_requise
                  ? 'Étude spécifique requise'
                  : ({ raccorde: 'Raccordé', non_retenu: 'Raccordement non retenu' })[d.statut] ||
                    d.statut.replaceAll('_', ' '),
              ) + (d.message ? '<p>' + html(d.message) + '</p>' : ''),
          )
          .join('') +
        (hypAcces
          ? '<small>Hypothèses 2D : gabarit ' +
            fmt(hypAcces.gabarit_vehicule_m?.largeur, 2) +
            ' × ' +
            fmt(hypAcces.gabarit_vehicule_m?.longueur, 2) +
            ' m · marge latérale ' +
            fmt(hypAcces.marge_laterale_raccordement_m, 2) +
            ' m · rayon axe ≥ ' +
            fmt(hypAcces.rayon_braquage_minimal_axe_m, 2) +
            ' m. Sans validation des pentes.</small>'
          : '') +
        '</section>'
      : '';
  $('#report').innerHTML =
    heading('Analyse du plan', p.fichier + ' · ' + info[kind]) +
    '<div class="two"><section class="block"><h3>' +
    ic('scan-line') +
    'Lecture du dessin</h3><canvas class="technical" id="cad" width="880" height="430"></canvas><output id="vision-selection" aria-live="polite"></output>' +
    (hyp.length
      ? '<label class="row toggle">Afficher les ' +
        hyp.length +
        ' détections OpenCV en orange<input type="checkbox" id="inferred" checked></label>'
      : '') +
    row('Surface du terrain', fmt(p.surface_m2, 2) + ' m²') +
    row('Disponible avant implantation', fmt(study.surface_disponible_m2, 2) + ' m²') +
    row('Unité source', p.unite_source) +
    '<small>' +
    html(p.attribution) +
    '</small></section><section class="block"><h3>' +
    ic('layers') +
    'Éléments identifiés</h3>' +
    facts +
    row(
      'Détection OpenCV',
      !study.parametres.vision
        ? 'Calques seuls'
        : study.parametres.vision_model === false
          ? 'Règles seules'
          : 'Règles + modèle',
    ) +
    row('Mode accès adaptatif', study.parametres.adaptive_access ? 'Activé' : 'Désactivé') +
    (unknown.length ? '<p>Calques à vérifier · ' + unknown.map(html).join(', ') + '</p>' : '') +
    (hyp.length
      ? '<details><summary>Hypothèses à confirmer</summary>' +
        hyp.map((h) => row(h.calque + ' · ' + h.id, label(h.categorie))).join('') +
        '</details>'
      : '') +
    (kind === 'history'
      ? '<p>Cette archive contient les résultats et les indicateurs. Rouvrez le fichier original pour retrouver tous ses calques.</p>'
      : '<div class="flow"><button class="primary" data-action="vision-compare">' +
        ic('columns-2') +
        'Comparer avec et sans OpenCV</button><button class="outline" data-action="source-settings">Réglages ' +
        ic('settings-2') +
        '</button></div>') +
    '</section></div>' +
    '<div id="vision-origin-slot" data-parkform-slot="vision-details"></div>' +
    (accessBlock ? accessBlock : '') +
    '<section class="block" id="model-card-section"><h3>Fiche du modèle · Reconnaissance des formes</h3><p>Chargement des informations du modèle…</p></section>' +
    '<div class="two"><section class="block"><h3>' +
    ic('triangle-alert') +
    'Points à vérifier</h3>' +
    [...new Set([...(study.observations || []), study.validation])]
      .filter(Boolean)
      .map((o) => '<p>' + html(o) + '</p>')
      .join('') +
    '<p>Les véhicules, le paysage, les bâtiments voisins et les hauteurs sont illustratifs. Seule la géométrie 2D sert au calcul.</p></section>' +
    '<section class="block"><h3>' +
    ic('database') +
    'Traçabilité</h3>' +
    row('Étude', info[kind]) +
    row('Temps de calcul', fmt(study.temps_secondes, 2) + ' s') +
    row('Empreinte SHA-256', study.sha256 || study.plan_sha256) +
    row('Version DVC', tracked.version_dvc || 'Hors jeu indexé') +
    row('Analyse SQLite', tracked.analyse_id || 'Non enregistrée') +
    row('Génération', tracked.generation_id) +
    row('Suivi MLflow', tracked.run_id || tracked.suivi_mlflow || '—') +
    '<div id="tracking-details" data-parkform-slot="tracking-analysis"></div>' +
    '<div class="flow"><button class="outline" data-action="history" data-value="data">Données et versions ' +
    ic('arrow-right') +
    '</button><button class="outline" data-action="model">Fiche du modèle</button></div></section></div>';
  const visionItems =
    study.features?.length ? study.features :
    (study.plan?.objets || []).map((o) => ({
      id: o.id,
      kind: o.classe,
      layer: o.calque,
      source: o.source || 'non renseignée',
      confidence: o.confiance ?? null,
      geometry: hyp.find((h) => h.id === o.id)?.geometrie,
    })) ||
    [];
  const fallbackItems =
    !visionItems.length && Array.isArray(study.plan?.hypotheses_opencv)
      ? study.plan.hypotheses_opencv.map((h) => ({
          id: h.id,
          kind: h.categorie,
          layer: h.calque,
          source: h.source || 'non renseignée',
          confidence: h.confiance ?? null,
          geometry: h.geometrie,
        }))
      : visionItems;
  renderVisionDetails($('#vision-origin-slot'), fallbackItems, {
    stats: study.plan?.vision_stats || null,
    demo: study.plan_id === 'demo-3-sources' || p.fichier === 'Demo-3-sources.dxf',
    onSelect: (feature) => {
      if ($('#inferred')) $('#inferred').checked = true;
      drawAnalysis(true, feature);
      $('#cad').scrollIntoView({ block: 'center' });
    },
  });
  drawAnalysis(true);
  renderModelCardSection($('#model-card-section'), study);
  fillStudyTracking($('#tracking-details'), api, tracked.analyse_id);
}
function drawAnalysis(show, selected = null) {
  const features =
    study.features ||
    study.plan.hypotheses_opencv?.map((h) => ({
      kind: h.categorie,
      inferred: true,
      geometry: h.geometrie,
    })) ||
    [];
  $('#vision-selection').textContent = selected
    ? 'En bleu · ' + [selected.id, selected.kind, selected.layer].join(' · ')
    : '';
  preview($('#cad'), { ...study, features: features.filter((f) => show || !f.inferred) },
    null, true, { selected: selected?.geometry });
}
async function history(tab) {
  const [key, offset = '0'] = (tab || 'studies').split(':');
  const section = key === 'data' ? 'versions' : key;
  const params = new URLSearchParams({ section, offset });
  modal('Historique et données', '<p role="status">Lecture du catalogue…</p>', true);
  const body = dialog.querySelector('.modalBody');
  const page = await request(api + 'catalog?' + params);
  if (!dialog.open || !body.isConnected) return;
  const trackingSlot =
    section === 'versions'
      ? '<div id="tracking-summary" data-parkform-slot="tracking-data"></div>'
      : '';
  modal(
    'Historique et données',
    catalogView(page, { html, fmt, row, ic, runId: tracked?.run_id }) + trackingSlot,
    true,
  );
  if (section === 'versions') fillSummary($('#tracking-summary'), api);
}
function defaultExportProfiles() {
  if (rankLimit) {
    return ranked()
      .filter((l) => compareProfiles.includes(l.profil))
      .map((l) => l.profil);
  }
  if (mode === 'compare' || compareCustomized) {
    return [...compareProfiles];
  }
  return selected ? [selected] : [];
}
function exportsModal() {
  if (kind === 'history') {
    download(new Blob([JSON.stringify(study, null, 2)], { type: 'application/json' }), 'etude.json');
    return;
  }
  const preselected = new Set(defaultExportProfiles());
  const formats = [
    ['pdf', 'file-text', 'Rapport PDF'],
    ['dxf', 'file-box', 'Plan DXF'],
    ['json', 'file-code-2', 'Données JSON'],
    ['zip', 'file-archive', 'Dossier ZIP'],
  ];
  modal(
    'Exporter l’étude',
    '<h3>Variantes à inclure</h3>' +
      orderedVariants()
        .map(
          ({ profil: p, indicateurs: m }) =>
            '<label class="check"><input class="included" type="checkbox" value="' +
            p +
            '" ' +
            (preselected.has(p) ? 'checked' : '') +
            '>' +
            p +
            ' · ' +
            titles[p] +
            '<small>' +
            m.total +
            ' places</small></label>',
        )
        .join('') +
      '<button class="under" data-action="all">Tout sélectionner</button><h3>Format du fichier</h3><div class="pair">' +
      formats
        .map(
          ([k, i, t]) =>
            '<button class="outline" data-action="download" data-value="' +
            k +
            '">' +
            ic(i) +
            t +
            '</button>',
        )
        .join('') +
      '</div><p>Pour plusieurs plans DXF, choisissez le dossier ZIP. Il inclut aussi le rapport PDF (« Resultat attendu - Projet 13.pdf ») et les indicateurs.</p><small>' +
      html(study.validation) +
      '</small>',
  );
}
function download(blob, name) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
async function exportFile(format) {
  const ps = all('.included:checked').map((c) => c.value);
  if (!ps.length) throw new Error('Sélectionnez au moins une variante.');
  if (format === 'dxf' && ps.length !== 1)
    throw new Error('Sélectionnez une seule variante ou utilisez le dossier ZIP.');
  await busy('Préparation du fichier', async () => {
    const blob = await request(
      api + 'export/' + study.token + '/' + format + '?profiles=' + ps.join(','),
      {},
      true,
    );
    download(blob, 'Parkform-' + ps.join('-') + '.' + format);
  });
}
function assistantHistoryHtml() {
  if (!assistantHistory.length) return '';
  return (
    '<div class="chat-history"><div class="row"><strong>Historique de la session (' +
    assistantHistory.length +
    ')</strong><button class="under" data-action="clear-chat">Effacer</button></div>' +
    [...assistantHistory]
      .reverse()
      .map(
        (item) =>
          '<div class="chat-entry"><b>« ' +
          html(item.text) +
          ' »</b><span>' +
          html(item.reply) +
          '</span></div>',
      )
      .join('') +
    '</div>'
  );
}
function assistant() {
  const prompts = [
    'Maximiser le nombre de places',
    'Améliorer la circulation',
    'Prévoir 3 places PMR',
    'Comparer les trois meilleures implantations',
  ];
  modal(
    'Assistant de conception',
    '<p>Choisissez une commande ou saisissez votre demande en français. Les modifications de paramètres restent en attente de calcul.</p>' +
      prompts
        .map(
          (p) =>
            '<button class="pick" data-action="prompt" data-value="' +
            p +
            '">' +
            ic('arrow-up-right') +
            p +
            '</button>',
        )
        .join('') +
      '<form id="command"><input maxlength="300" placeholder="Ex. Ajouter 2 places PMR" aria-label="Votre demande" required><button class="primary" aria-label="Envoyer">' +
      ic('send') +
      '</button></form><p id="reply" role="status"></p>' +
      '<div id="chat-history-host">' +
      assistantHistoryHtml() +
      '</div>',
  );
  $('#command').onsubmit = (e) => {
    e.preventDefault();
    command($('#command input').value).catch(failure);
  };
}
function recordAssistantHistory(text, reply, actionType) {
  assistantHistory = [...assistantHistory, { text, reply, action: actionType }].slice(-12);
  if ($('#chat-history-host')) $('#chat-history-host').innerHTML = assistantHistoryHtml();
}
async function command(text) {
  const trimmed = String(text || '').trim();
  if (!trimmed) return;
  const r = await request(api + 'assistant', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: trimmed, pmr: settings.min_pmr }),
  });
  if (!$('#reply')) return;
  if (r.action === 'invalid' || r.action === 'help') {
    recordAssistantHistory(trimmed, r.message, r.action);
    $('#reply').textContent = r.message;
    return;
  }
  let replySummary = r.message;
  if (r.action === 'pmr' && kind === 'history') {
    replySummary = 'Ouvrez un plan modifiable pour changer le minimum PMR.';
  } else if (r.action === 'pmr') {
    replySummary = r.message + ' Lancez la génération pour l’appliquer.';
  }
  recordAssistantHistory(trimmed, replySummary, r.action);
  dialog.close();
  if (r.action === 'compare') switchMode('compare', r.limit || 4);
  if (r.action === 'select') return choose(r.profile);
  if (r.action === 'pmr') {
    if (kind === 'history') return toast(replySummary);
    setSetting('min_pmr', r.minimum);
    panel();
    switchMode('design');
    if (matchMedia('(max-width: 760px)').matches) document.body.classList.add('show-settings');
    return toast(replySummary);
  }
  toast(r.message);
}
async function action(a, v, button) {
  switch (a) {
    case 'reload':
      location.reload();
      break;
    case 'close':
      dialog.close();
      break;
    case 'plans':
      pick();
      break;
    case 'open':
      loadPlan(plans.find((p) => p.id === v));
      break;
    case 'upload':
      $('#file').click();
      break;
    case 'preview':
      openUpload();
      break;
    case 'mode':
      switchMode(v);
      break;
    case 'select':
      choose(v);
      break;
    case 'reset':
      settings = initial();
      panel();
      updateActions();
      break;
    case 'angle':
      setSetting('angle', v === 'auto' ? v : Number(v));
      panel();
      break;
    case 'step': {
      const [min, max, step] = limits[v];
      setSetting(
        v,
        Math.max(min, Math.min(max, +(settings[v] + step * Number(button.dataset.by)).toFixed(2))),
      );
      $('#' + v).value = settings[v];
      break;
    }
    case 'vision-compare':
      visionCompare();
      break;
    case 'source-settings':
      switchMode('design');
      advanced();
      break;
    case 'advanced':
      advanced();
      break;
    case 'settings':
      document.body.classList.toggle('show-settings');
      break;
    case 'solve':
      run();
      break;
    case 'dim':
      dim = Number(v);
      draw();
      break;
    case 'zoom':
      viewer.zoom(Number(v));
      break;
    case 'fit':
      viewer.fit();
      break;
    case 'north':
      viewer.north();
      break;
    case 'expand': {
      const full = document.body.classList.toggle('expand');
      button.innerHTML = ic(full ? 'minimize' : 'maximize');
      button.title = full ? 'Quitter le plein écran' : 'Agrandir le plan';
      button.setAttribute('aria-label', button.title);
      icons();
      break;
    }
    case 'layers': {
      const menu = $('#layers');
      menu.innerHTML = Object.entries(layerNames)
        .filter(([k]) => dim === 3 || !['cars', 'context'].includes(k))
        .map(([k, t]) => toggle(k, t, layers))
        .join('');
      menu.hidden = !menu.hidden;
      break;
    }
    case 'history':
      await history(v);
      break;
    case 'reopen':
      busy('Lecture de l’archive', async () => {
        const d = await request('/analyses/' + encodeURIComponent(v));
        apply(d, { name: d.plan.fichier }, 'history');
        toast('Lecture seule · Export des résultats au format JSON.');
      });
      break;
    case 'save':
      busy('Enregistrement de l’étude', async () => {
        tracked = await request(api + 'save/' + study.token, { method: 'POST' });
        updateActions();
        if (mode === 'analysis') {
          analysis();
          icons();
        }
        toast('Étude enregistrée dans l’historique local.');
      });
      break;
    case 'export':
      exportsModal();
      break;
    case 'all':
      all('.included').forEach((c) => (c.checked = true));
      break;
    case 'download':
      await exportFile(v);
      break;
    case 'assistant':
      assistant();
      break;
    case 'prompt':
      await command(v);
      break;
    case 'stop':
      waiting?.abort();
      break;
    case 'help':
      await showHelp(modal);
      break;
    case 'model':
      await showModel(modal, study);
      break;
    case 'toggle-profile': {
      const order = (study.variantes || []).map((l) => l.profil);
      const has = compareProfiles.includes(v);
      const next = has ? compareProfiles.filter((p) => p !== v) : [...compareProfiles, v];
      compareProfiles = order.filter((p) => next.includes(p));
      compareCustomized = compareProfiles.length !== order.length;
      comparison();
      icons();
      break;
    }
    case 'all-profiles':
      compareProfiles = (study.variantes || []).map((l) => l.profil);
      compareCustomized = false;
      comparison();
      icons();
      break;
    case 'toggle-angle': {
      const deg = Number(v);
      const order = (study.essais_angles || []).map((a) => a.angle_deg);
      const has = compareAngles.includes(deg);
      const next = has ? compareAngles.filter((a) => a !== deg) : [...compareAngles, deg];
      compareAngles = order.filter((a) => next.includes(a));
      comparison();
      icons();
      break;
    }
    case 'all-angles':
      compareAngles = (study.essais_angles || []).map((a) => a.angle_deg);
      comparison();
      icons();
      break;
    case 'clear-chat':
      assistantHistory = [];
      if ($('#chat-history-host')) $('#chat-history-host').innerHTML = '';
      break;
  }
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-action]');
  if (!e.target.closest('#layers') && b?.dataset.action !== 'layers') $('#layers').hidden = true;
  if (b) action(b.dataset.action, b.dataset.value, b).catch(failure);
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !dialog.open) {
    if (!$('#layers').hidden) $('#layers').hidden = true;
    else if (document.body.classList.contains('expand')) $('[data-action=expand]').click();
    else document.body.classList.remove('show-settings');
  }
});
document.addEventListener('change', (e) => {
  const el = e.target,
    { setting, layer, override } = el.dataset;
  if (el.id === 'file') {
    fileInput(el.files[0]);
    el.value = '';
  }
  if (el.id === 'inferred') drawAnalysis(el.checked);
  if (layer) {
    layers[layer] = el.checked;
    draw();
  }
  if (setting) {
    if (el.type === 'number') checkNumber(el);
    else
      setSetting(
        setting,
        el.type === 'checkbox'
          ? el.checked
          : setting === 'angle' && el.value !== 'auto'
            ? Number(el.value)
            : el.value,
      );
  }
  if (override != null) {
    const values = { ...settings.layer_overrides, [override]: el.value };
    if (!el.value) delete values[override];
    setSetting('layer_overrides', values);
  }
});
dialog.addEventListener('close', () => {
  if (study) panel();
});
dialog.ondragover = (e) => {
  if ($('.drop')) e.preventDefault();
};
dialog.ondrop = (e) => {
  e.preventDefault();
  if ($('.drop')) fileInput(e.dataTransfer.files[0]);
};
async function init() {
  icons();
  viewer = new Viewer($('#drawing'), (yaw, scale) => {
    $('#compass').style.transform = 'rotate(' + yaw + 'rad)';
    const dist =
      [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].filter((d) => d * scale < 100).pop() ||
      0.1;
    $('#scale').textContent = fmt(dist) + ' m';
    $('#scale').style.width = dist * scale + 'px';
  });
  plans = await request(api + 'plans');
  refreshVersionBadge('#app-version');
  loadPlan(plans.find((p) => p.id === 't01') || plans[0]);
}
init().catch(failure);
