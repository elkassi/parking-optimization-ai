import { apiFetch } from './access.js';

/**
 * Module Parkform « Performances et benchmarks » (branche ortools).
 *
 * Point d'entrée public pour Comparaison :
 *   renderBenchmarks(container, study, options)
 *
 * Affiche à partir de GET /studio-api/benchmarks/{token} (ou /benchmarks/archive/{analyse_id}) :
 * 1. Les quatre graphiques V2 (pas 0,50 m) vs moteur amélioré (pas 0,25 m) à 45°, 60° et 90°
 *    (capacité maximale, meilleur score, surface libre à capacité maximale, temps par angle).
 * 2. Le tableau « Orientations mixtes par rangée » (6 paires gauche/droite, limites et cas sans solution).
 * 3. Le bloc distinct « Campagne de performance » (resume_global, sélection d'un plan dans plans[],
 *    latence moyenne, P95, taux d'échec et détail vérifié de plans[].executions).
 */
import './benchmarks.css';

const esc = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (s) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[s],
  );

const num = (n, digits = 2) =>
  n == null || Number.isNaN(Number(n))
    ? ''
    : Number(n).toLocaleString('fr-FR', {
        minimumFractionDigits: 0,
        maximumFractionDigits: digits,
      });

const numFixed = (n, digits = 2) =>
  n == null || Number.isNaN(Number(n))
    ? ''
    : Number(n).toLocaleString('fr-FR', {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      });

const signed = (n, digits = 2, unit = '') => {
  if (n == null || Number.isNaN(Number(n))) return 'Non comparable';
  const v = Number(n);
  const prefix = v > 0 ? '+' : '';
  return prefix + num(v, digits) + (unit ? ' ' + unit : '');
};

const shortHash = (h) => (h ? String(h).slice(0, 12) : '—');

const formatUtcDate = (iso) => {
  if (!iso) return '—';
  const text = String(iso);
  if (text.length >= 16 && text.includes('T')) {
    return text.slice(0, 16).replace('T', ' ') + ' UTC';
  }
  return text;
};

const formatBool = (b, yes = 'Activé', no = 'Désactivé') => (b ? yes : no);

function deltaClass(delta, higherIsBetter) {
  if (delta == null || Number(delta) === 0) return '';
  if (higherIsBetter == null) return '';
  const positive = Number(delta) > 0;
  return positive === higherIsBetter ? 'pos' : 'neg';
}

function renderCommandsBlock(commands) {
  if (!commands?.length) return '';
  return (
    '<details><summary>Commandes de préparation et de mise à jour locale</summary>' +
    '<p>Exécutez ces commandes depuis le dossier <b>Projet 13 - Application</b> avec l’environnement Python du projet (aucune campagne n’est lancée automatiquement à l’ouverture) :</p>' +
    '<div class="ort-cmds">' +
    esc(commands.join('\n')) +
    '</div></details>'
  );
}

function renderFourCharts(report) {
  const rows = report.par_angle || [];
  const p = report.parametres || {};
  const anglesText = (report.angles || []).map((a) => a + '°').join(', ');

  const charts = [
    {
      key: 'capacite',
      deltaKey: 'delta_capacite',
      title: 'Capacité maximale',
      unit: 'places',
      digits: 0,
      higherIsBetter: true,
      profilesKey: 'capacite_profils',
      fixedMax: null,
    },
    {
      key: 'score_sur_100',
      deltaKey: 'delta_score_max',
      title: 'Meilleur score global',
      unit: '/ 100',
      deltaUnit: 'pt',
      digits: 2,
      higherIsBetter: true,
      profilesKey: 'score_profils',
      fixedMax: 100,
    },
    {
      key: 'surface_libre_m2',
      deltaKey: 'delta_surface_libre_m2',
      title: 'Surface libre à capacité max.',
      unit: 'm²',
      digits: 2,
      higherIsBetter: null,
      profilesKey: null,
      fixedMax: null,
    },
    {
      key: 'temps_calcul_s',
      deltaKey: 'delta_temps_s',
      title: 'Temps par angle',
      unit: 's',
      digits: 2,
      higherIsBetter: false,
      profilesKey: null,
      fixedMax: null,
      alwaysDefined: true,
    },
  ];

  const missingNotes = [];
  if (report.sans_solution?.v2?.length) {
    missingNotes.push('V2 (0,50 m) sans solution pour ' + report.sans_solution.v2.map((a) => a + '°').join(', ') + '.');
  }
  if (report.sans_solution?.ameliore?.length) {
    missingNotes.push(
      'Moteur amélioré (0,25 m) sans solution pour ' + report.sans_solution.ameliore.map((a) => a + '°').join(', ') + '.',
    );
  }

  const metaHtml =
    '<div class="ort-meta">' +
    '<span>Plan mesuré : <b>' +
    esc(report.fichier) +
    '</b> (<code>' +
    esc(shortHash(report.plan_sha256)) +
    '</code>)</span>' +
    '<span>Angles : <b>' +
    esc(anglesText) +
    '</b></span>' +
    '<span>PMR min. : <b>' +
    esc(p.min_pmr) +
    '</b></span>' +
    '<span>Limite CP-SAT : <b>' +
    esc(num(p.solve_seconds, 1)) +
    ' s</b></span>' +
    '<span>OpenCV : <b>' +
    esc(formatBool(p.vision, 'Activé', 'Désactivé')) +
    '</b></span>' +
    '<span>Réseau : <b>' +
    esc(p.multi_aisle ? 'Plusieurs allées' : 'Voie unique') +
    '</b></span>' +
    '<span>Voie : <b>' +
    esc(num(p.aisle_width, 2)) +
    ' m</b> · Place : <b>' +
    esc(num(p.width, 2)) +
    ' × ' +
    esc(num(p.depth, 2)) +
    ' m</b></span>' +
    '<span>Date : <b>' +
    esc(formatUtcDate(report.genere_le)) +
    '</b></span>' +
    '<span>Version moteur : <b>' +
    esc(report.code_version === 'inconnu' ? 'inconnu (hors Git)' : shortHash(report.code_version)) +
    '</b></span>' +
    '<span>Source : <b>' +
    esc(report.source_libelle) +
    '</b></span>' +
    '</div>';

  const infeasibleHtml = missingNotes.length
    ? '<div class="ort-banner err"><b>Cas sans solution identifiés :</b> ' + esc(missingNotes.join(' ')) + '</div>'
    : '';

  const legendHtml =
    '<div class="ort-legend">' +
    '<span><i class="ort-swatch v2"></i><b>V2 de référence</b> · pas de grille ' +
    esc(numFixed(report.v2_grid_step_m, 2)) +
    ' m</span>' +
    '<span><i class="ort-swatch imp"></i><b>Moteur amélioré</b> · pas de grille ' +
    esc(numFixed(report.ameliore_grid_step_m, 2)) +
    ' m</span>' +
    '<span><small>' +
    esc(report.note_version || '') +
    '</small></span>' +
    '</div>';

  const cardsHtml = charts
    .map((cfg) => {
      const allValues = [];
      rows.forEach((r) => {
        for (const side of [r.v2, r.ameliore]) {
          if ((cfg.alwaysDefined || side.faisable) && side[cfg.key] != null) {
            allValues.push(Number(side[cfg.key]));
          }
        }
      });
      const scaleMax = cfg.fixedMax || Math.max(1e-6, ...allValues, 0);

      const angleBlocks = rows
        .map((r) => {
          const dVal = r.ecarts?.[cfg.deltaKey];
          const dUnit = cfg.deltaUnit || cfg.unit;
          let deltaText;
          let dCls = '';
          if (!cfg.alwaysDefined && (!r.v2.faisable || !r.ameliore.faisable)) {
            deltaText = 'Sans solution';
            dCls = 'neg';
          } else if (dVal == null) {
            deltaText = '—';
          } else if (Number(dVal) === 0) {
            deltaText = 'Écart 0 ' + (dUnit === '/ 100' ? 'pt' : dUnit);
          } else {
            const plural =
              dUnit === 'pt' && Math.abs(Number(dVal)) >= 2
                ? 'pts'
                : dUnit === 'places' && Math.abs(Number(dVal)) < 2
                  ? 'place'
                  : dUnit;
            deltaText = 'Écart ' + signed(dVal, cfg.digits, plural);
            dCls = deltaClass(dVal, cfg.higherIsBetter);
          }

          const renderBarLine = (tag, cls, series) => {
            const ok = cfg.alwaysDefined || series.faisable;
            const value = series[cfg.key];
            if (!ok || value == null) {
              return (
                '<div class="ort-series-line">' +
                '<span class="ort-series-tag">' +
                esc(tag) +
                '</span>' +
                '<div class="ort-track"></div>' +
                '<span class="ort-val"><span class="ort-nosol">' +
                esc(series.statut || 'Sans solution') +
                '</span></span>' +
                '</div>'
              );
            }
            const pct = Math.max(0, Math.min(100, (100 * Number(value)) / scaleMax));
            const formatted = cfg.digits === 0 ? num(value, 0) : numFixed(value, cfg.digits);
            const profs = cfg.profilesKey && series[cfg.profilesKey]?.length ? ' (' + series[cfg.profilesKey].join(',') + ')' : '';
            return (
              '<div class="ort-series-line">' +
              '<span class="ort-series-tag">' +
              esc(tag) +
              '</span>' +
              '<div class="ort-track"><div class="ort-fill ' +
              cls +
              '" style="width:' +
              pct.toFixed(2) +
              '%"></div></div>' +
              '<span class="ort-val">' +
              esc(formatted) +
              ' ' +
              esc(cfg.unit) +
              (profs ? '<small>' + esc(profs) + '</small>' : '') +
              '</span>' +
              '</div>'
            );
          };

          return (
            '<div class="ort-angle-row">' +
            '<div class="ort-angle-top">' +
            '<span class="ort-angle-label">Angle ' +
            esc(r.angle_deg) +
            '°</span>' +
            '<span class="ort-delta ' +
            dCls +
            '">' +
            esc(deltaText) +
            '</span>' +
            '</div>' +
            renderBarLine('V2 · 0,50 m', 'v2', r.v2) +
            renderBarLine('Amél. · 0,25 m', 'imp', r.ameliore) +
            '</div>'
          );
        })
        .join('');

      return (
        '<div class="ort-chart" data-ort-chart="' +
        esc(cfg.key) +
        '">' +
        '<div class="ort-chart-head"><h4>' +
        esc(cfg.title) +
        '</h4><span>Unité : ' +
        esc(cfg.unit) +
        '</span></div>' +
        angleBlocks +
        '</div>'
      );
    })
    .join('');

  return (
    metaHtml +
    infeasibleHtml +
    legendHtml +
    '<div class="ort-grid4">' +
    cardsHtml +
    '</div>' +
    '<small>Un gain de capacité peut s’accompagner d’une baisse de score global ou de surface libre (les égalités et pertes sont conservées sans altération).</small>'
  );
}

function renderMixedTable(report) {
  const mixed = report.orientations_mixtes;
  if (!mixed || !mixed.paires?.length) {
    return (
      '<section class="block" data-ort-mixed>' +
      '<h3>Orientations mixtes par rangée</h3>' +
      '<p>Ce rapport ne comporte aucun essai d’orientations mixtes.</p>' +
      '</section>'
    );
  }
  const refCap = mixed.capacite_reference_angle_unique;
  const rowsHtml = mixed.paires
    .map((row) => {
      const ok = row.faisable;
      const statusCell = ok
        ? '<span class="ort-badge ok">Réalisable</span>'
        : '<span class="ort-nosol">' +
          esc(row.statut || 'Sans solution') +
          '</span>' +
          (row.motif ? '<div class="ort-motif">' + esc(row.motif) + '</div>' : '');
      const placesCell = ok && row.places != null ? esc(num(row.places, 0)) : '';
      let diffCell = '';
      if (ok && row.ecart_places != null) {
        const d = Number(row.ecart_places);
        const unit = Math.abs(d) <= 1 ? 'place' : 'places';
        diffCell = esc((d > 0 ? '+' : '') + num(d, 0) + ' ' + unit);
      }
      const pmrCell = ok && row.pmr != null ? esc(num(row.pmr, 0)) : '';
      const scoreCell = ok && row.score_sur_100 != null ? esc(numFixed(row.score_sur_100, 2) + ' / 100') : '';
      const timeCell = row.temps_calcul_s != null ? esc(numFixed(row.temps_calcul_s, 2) + ' s') : '';

      return (
        '<tr data-ort-mixed-pair="' +
        esc(row.paire_libelle) +
        '">' +
        '<th class="ort-left">' +
        esc(row.paire_libelle) +
        '</th>' +
        '<td class="ort-left">' +
        statusCell +
        '</td>' +
        '<td>' +
        placesCell +
        '</td>' +
        '<td>' +
        diffCell +
        '</td>' +
        '<td>' +
        pmrCell +
        '</td>' +
        '<td>' +
        scoreCell +
        '</td>' +
        '<td>' +
        timeCell +
        '</td>' +
        '</tr>'
      );
    })
    .join('');

  const limitsHtml = (mixed.limites || []).map((item) => '<li>' + esc(item) + '</li>').join('');

  return (
    '<section class="block" data-ort-mixed>' +
    '<h3>Orientations mixtes par rangée (' +
    esc(mixed.paires.length) +
    ' paires gauche / droite)</h3>' +
    '<p>Comparaison face à la meilleure capacité réalisable à angle unique du moteur amélioré sur ' +
    '<b>' +
    esc(report.fichier) +
    '</b>' +
    (refCap != null ? ' (référence : <b>' + esc(num(refCap, 0)) + ' places</b>).' : '.') +
    ' Les mesures indéfinies des cas sans solution sont laissées vides.</p>' +
    '<div class="tablewrap"><table><thead><tr>' +
    '<th class="ort-left">Gauche / droite</th>' +
    '<th class="ort-left">Statut et motif</th>' +
    '<th>Places</th>' +
    '<th>Écart vs angle unique</th>' +
    '<th>PMR</th>' +
    '<th>Score</th>' +
    '<th>Temps</th>' +
    '</tr></thead><tbody>' +
    rowsHtml +
    '</tbody></table></div>' +
    (limitsHtml ? '<ul class="ort-limits">' + limitsHtml + '</ul>' : '') +
    '</section>'
  );
}

function renderReportBundle(report, referenceBanner = '') {
  return (
    (referenceBanner ? '<div class="ort-banner info">' + referenceBanner + '</div>' : '') +
    '<section class="block" data-ort-v2-charts>' +
    '<h3>Comparaison V2 (pas 0,50 m) et moteur amélioré (pas 0,25 m) — ' +
    esc(report.fichier) +
    '</h3>' +
    renderFourCharts(report) +
    '</section>' +
    renderMixedTable(report)
  );
}

function renderComparisonSection(comp, etude, commands, state, rerender) {
  const statusBadges = {
    correspondance_exacte: ['ok', 'Correspondance vérifiée (mesures locales)'],
    reference_plan_courant: ['ref', 'Référence mesurée versionnée (plan et réglages identiques)'],
    reglages_modifies: ['warn', 'Écart de réglages avec l’étude active'],
    autre_plan: ['info', 'Aucun benchmark pour ce plan'],
    malforme: ['err', 'Rapport malformé ignoré'],
    absent: ['warn', 'Rapport absent'],
  };
  const [badgeCls, badgeText] = statusBadges[comp.statut] || ['', comp.statut];

  let body = '';
  if (comp.correspond_etude_active && comp.rapport_actif) {
    body =
      '<div class="ort-banner">' +
      esc(comp.message) +
      '</div>' +
      renderReportBundle(comp.rapport_actif);
  } else if (comp.statut === 'reglages_modifies' && comp.reference_meme_plan) {
    const diffsList = (comp.ecarts_reglages || [])
      .map(
        (d) =>
          '<li><b>' +
          esc(d.libelle) +
          '</b> : étude active = <code>' +
          esc(JSON.stringify(d.etude)) +
          '</code> · référence enregistrée = <code>' +
          esc(JSON.stringify(d.rapport)) +
          '</code></li>',
      )
      .join('');
    body =
      '<div class="ort-banner warn">' +
      '<b>Écart entre l’étude active et le rapport enregistré :</b> ' +
      esc(comp.message) +
      (diffsList ? '<ul>' + diffsList + '</ul>' : '') +
      '</div>' +
      '<details class="ort-ref-frame" open>' +
      '<summary>Référence enregistrée pour ' +
      esc(comp.reference_meme_plan.fichier) +
      ' (réglages d’origine — ne représente pas le calcul modifié)</summary>' +
      renderReportBundle(
        comp.reference_meme_plan,
        '<b>Attention :</b> ces valeurs proviennent uniquement de la référence mesurée avec ses réglages d’origine sur <b>' +
          esc(comp.reference_meme_plan.fichier) +
          '</b>, et non de l’étude modifiée en cours.',
      ) +
      '</details>' +
      renderCommandsBlock(commands);
  } else if (comp.statut === 'autre_plan') {
    const refs = comp.references_autres_plans || [];
    const idx = Math.min(state.otherRefIndex || 0, Math.max(0, refs.length - 1));
    const chosenRef = refs[idx];
    const selector =
      refs.length > 1
        ? '<div class="ort-select-row">' +
          '<label for="ort-other-ref-select">Référence publique à consulter (autre plan) :</label>' +
          '<select id="ort-other-ref-select" data-ort-other-ref>' +
          refs
            .map(
              (r, i) =>
                '<option value="' +
                i +
                '"' +
                (i === idx ? ' selected' : '') +
                '>' +
                esc(r.fichier + ' · SHA-256 ' + shortHash(r.plan_sha256)) +
                '</option>',
            )
            .join('') +
          '</select></div>'
        : '';
    body =
      '<div class="ort-banner info">' +
      '<b>Plan courant sans rapport V2 / amélioré :</b> ' +
      esc(comp.message) +
      '</div>' +
      (chosenRef
        ? '<details class="ort-ref-frame">' +
          '<summary>Consulter à titre indicatif une référence publique d’un autre plan (' +
          esc(refs.map((r) => r.fichier).join(', ')) +
          ')</summary>' +
          selector +
          renderReportBundle(
            chosenRef,
            '<b>Référence d’un autre plan public :</b> résultats mesurés sur <b>' +
              esc(chosenRef.fichier) +
              '</b> (<code>' +
              esc(shortHash(chosenRef.plan_sha256)) +
              '</code>). Ils ne s’appliquent pas au plan actif <b>' +
              esc(etude.fichier) +
              '</b>.',
          ) +
          '</details>'
        : '') +
      renderCommandsBlock(commands);
  } else {
    body =
      '<div class="ort-banner ' +
      (comp.statut === 'malforme' ? 'err' : 'warn') +
      '">' +
      esc(comp.message) +
      '</div>' +
      renderCommandsBlock(commands);
  }

  return (
    '<div class="ort-section-head">' +
    '<div><h2>Performances et benchmarks OR-Tools</h2>' +
    '<p>Plan actif : <b>' +
    esc(etude.fichier) +
    '</b> (<code>' +
    esc(shortHash(etude.plan_sha256)) +
    '</code>)' +
    (etude.sans_solution ? ' · <b>Essai actif sans solution</b>' : '') +
    '</p></div>' +
    '<div class="ort-badges"><span class="ort-badge ' +
    esc(badgeCls) +
    '">' +
    esc(badgeText) +
    '</span></div>' +
    '</div>' +
    body
  );
}

function renderPerformanceCampaign(perf, commands, state) {
  const active = perf.etude_active || {};
  const activeStudyBanner =
    '<div class="ort-banner">' +
    '<b>Distinction des échelles de temps :</b> ' +
    'l’étude active (<b>' +
    esc(active.fichier) +
    '</b>) a pris <b>' +
    esc(numFixed(active.duree_etude_s ?? 0, 2)) +
    ' s</b> sur un calcul unique. ' +
    esc(active.note || 'Un centile P95 ne se déduit jamais d’une seule étude.') +
    '</div>';

  if (!perf.resume_global || !perf.plans?.length) {
    return (
      '<section class="block" data-ort-performance>' +
      '<h3>Campagne de performance (latence moyenne, P95 et taux d’échec)</h3>' +
      activeStudyBanner +
      '<div class="ort-banner ' +
      (perf.statut === 'malforme' ? 'err' : 'warn') +
      '">' +
      esc(perf.message) +
      '</div>' +
      renderCommandsBlock(perf.commandes_preparation || commands) +
      '</section>'
    );
  }

  const g = perf.resume_global;
  const ctx = perf.contexte || {};
  const plans = perf.plans;
  const selectedId =
    plans.some((p) => p.plan_id === state.perfPlanId)
      ? state.perfPlanId
      : perf.plan_par_defaut || plans[0].plan_id;
  const chosen = plans.find((p) => p.plan_id === selectedId) || plans[0];

  let matchBadge;
  if (chosen.correspond_reglages_courants) {
    matchBadge = '<span class="ort-badge ok">Même plan et mêmes réglages que l’étude active</span>';
  } else if (chosen.correspond_plan_courant) {
    matchBadge = '<span class="ort-badge warn">Même plan que l’étude active · réglages modifiés</span>';
  } else {
    matchBadge =
      '<span class="ort-badge ref">Autre plan de la campagne (plan actif : ' +
      esc(active.fichier) +
      ')</span>';
  }

  const execRows = (chosen.executions || [])
    .map(
      (run) =>
        '<tr>' +
        '<td class="ort-left">#' +
        esc(run.iteration) +
        '</td>' +
        '<td class="ort-left">' +
        (run.echec
          ? '<span class="ort-nosol">' + esc(run.statut) + '</span>'
          : '<span class="ort-badge ok">succès</span>') +
        '</td>' +
        '<td>' +
        esc(numFixed(run.latence_totale_ms, 1)) +
        ' ms</td>' +
        '<td>' +
        esc(numFixed(run.temps_lecture_ms, 1)) +
        ' ms</td>' +
        '<td>' +
        esc(numFixed(run.temps_optimisation_ms, 1)) +
        ' ms</td>' +
        '<td>' +
        esc(num(run.nb_variantes, 0)) +
        '</td>' +
        '<td>' +
        esc(num(run.meilleure_capacite, 0)) +
        '</td>' +
        '<td>' +
        esc(numFixed(run.meilleur_score_sur_100, 2)) +
        '</td>' +
        '</tr>',
    )
    .join('');

  return (
    '<section class="block" data-ort-performance>' +
    '<h3>Campagne de performance (latence moyenne, P95 et taux d’échec)</h3>' +
    activeStudyBanner +
    '<div class="ort-meta">' +
    '<span>Source : <b>' +
    esc(ctx.source_libelle) +
    '</b></span>' +
    '<span>Campagne : <b>' +
    esc(ctx.nb_plans) +
    ' plan(s) × ' +
    esc(ctx.repetitions_par_plan) +
    ' répétitions</b></span>' +
    '<span>Durée totale : <b>' +
    esc(ctx.duree_campagne_s != null ? numFixed(ctx.duree_campagne_s, 2) + ' s' : '—') +
    '</b></span>' +
    '<span>Version code : <b>' +
    esc(ctx.code_version === 'inconnu' ? 'inconnu (hors Git)' : shortHash(ctx.code_version)) +
    '</b></span>' +
    '<span>Centile : <b>' +
    esc(ctx.methode_centile) +
    '</b></span>' +
    '</div>' +
    '<h4>Statistiques globales de la campagne (resume_global)</h4>' +
    '<div class="ort-kpis" data-ort-perf-global>' +
    '<div class="ort-kpi"><small>Exécutions totales</small><b>' +
    esc(num(g.nb_executions, 0)) +
    '</b><span>' +
    esc(num(g.nb_succes, 0)) +
    ' succès · ' +
    esc(num(g.nb_echecs, 0)) +
    ' échec(s)</span></div>' +
    '<div class="ort-kpi"><small>Latence moyenne globale</small><b>' +
    esc(numFixed(g.latence_moyenne_ms, 2)) +
    ' ms</b><span>' +
    esc(numFixed(g.latence_moyenne_s, 3)) +
    ' s en moyenne</span></div>' +
    '<div class="ort-kpi"><small>Latence P95 globale</small><b>' +
    esc(numFixed(g.latence_p95_ms, 2)) +
    ' ms</b><span>' +
    esc(numFixed(g.latence_p95_s, 3)) +
    ' s au 95e centile</span></div>' +
    '<div class="ort-kpi"><small>Taux d’échec global</small><b>' +
    esc(numFixed(g.taux_echec_pct, 2)) +
    ' %</b><span>' +
    esc(num(g.nb_sans_solution, 0)) +
    ' sans solution · ' +
    esc(num(g.nb_erreurs, 0)) +
    ' erreur(s)</span></div>' +
    '</div>' +
    '<div class="ort-select-row">' +
    '<div><label for="ort-perf-plan-select">Mesures répétées d’un plan de la campagne (plans[]) :</label></div>' +
    '<div class="ort-badges">' +
    matchBadge +
    '<select id="ort-perf-plan-select" data-ort-plan-select>' +
    plans
      .map(
        (p) =>
          '<option value="' +
          esc(p.plan_id) +
          '"' +
          (p.plan_id === chosen.plan_id ? ' selected' : '') +
          '>' +
          esc(p.libelle + ' (' + p.plan + ')') +
          '</option>',
      )
      .join('') +
    '</select></div></div>' +
    '<div class="ort-kpis" data-ort-perf-plan="' +
    esc(chosen.plan_id) +
    '">' +
    '<div class="ort-kpi"><small>Exécutions du plan</small><b>' +
    esc(num(chosen.nb_executions, 0)) +
    '</b><span>SHA-256 <code>' +
    esc(shortHash(chosen.plan_sha256)) +
    '</code></span></div>' +
    '<div class="ort-kpi"><small>Latence moyenne du plan</small><b>' +
    esc(numFixed(chosen.latence_moyenne_ms, 2)) +
    ' ms</b><span>Lecture CAO ' +
    esc(chosen.temps_lecture_moyen_s != null ? numFixed(chosen.temps_lecture_moyen_s * 1000, 1) + ' ms' : '—') +
    ' · Solveur ' +
    esc(
      chosen.temps_optimisation_moyen_s != null
        ? numFixed(chosen.temps_optimisation_moyen_s * 1000, 1) + ' ms'
        : '—',
    ) +
    '</span></div>' +
    '<div class="ort-kpi"><small>Latence P95 du plan</small><b>' +
    esc(numFixed(chosen.latence_p95_ms, 2)) +
    ' ms</b><span>Plage ' +
    esc(
      chosen.latence_min_s != null && chosen.latence_max_s != null
        ? numFixed(chosen.latence_min_s, 3) + ' .. ' + numFixed(chosen.latence_max_s, 3) + ' s'
        : '—',
    ) +
    '</span></div>' +
    '<div class="ort-kpi"><small>Taux d’échec du plan</small><b>' +
    esc(numFixed(chosen.taux_echec_pct, 2)) +
    ' %</b><span>Capacité max. ' +
    esc(chosen.meilleure_capacite != null ? num(chosen.meilleure_capacite, 0) + ' places' : '—') +
    '</span></div>' +
    '</div>' +
    '<details><summary>Détail vérifié des ' +
    esc(chosen.executions.length) +
    ' exécutions de « ' +
    esc(chosen.plan) +
    ' » (plans[].executions)</summary>' +
    '<div class="tablewrap"><table><thead><tr>' +
    '<th class="ort-left">Itération</th>' +
    '<th class="ort-left">Statut</th>' +
    '<th>Latence totale</th>' +
    '<th>Lecture CAO</th>' +
    '<th>Optimisation</th>' +
    '<th>Variantes</th>' +
    '<th>Places</th>' +
    '<th>Score / 100</th>' +
    '</tr></thead><tbody>' +
    execRows +
    '</tbody></table></div></details>' +
    '<small>' +
    esc(ctx.note_machine || '') +
    '</small>' +
    renderCommandsBlock(perf.commandes_preparation || commands) +
    '</section>'
  );
}

export async function renderBenchmarks(container, study, options = {}) {
  if (!container) return null;
  const apiBase = options.apiBase || '/studio-api/';
  const seq = (container.__ortSeq || 0) + 1;
  container.__ortSeq = seq;
  container.className = 'ort-bench';

  if (!study || (!study.token && !study.analyse_id)) {
    container.innerHTML =
      '<section class="block">' +
      '<h3>Performances et benchmarks OR-Tools</h3>' +
      '<p>Lancez « Générer les variantes » pour associer l’étude active aux comparaisons V2 / moteur amélioré, aux orientations mixtes et à la campagne de latence / P95.</p>' +
      '</section>';
    return null;
  }

  container.innerHTML =
    '<section class="block"><h3>Performances et benchmarks OR-Tools</h3>' +
    '<p>Chargement des mesures vérifiées côté serveur…</p></section>';

  const endpoint = study.token
    ? apiBase + 'benchmarks/' + encodeURIComponent(study.token)
    : apiBase + 'benchmarks/archive/' + encodeURIComponent(study.analyse_id);

  try {
    const resp = await apiFetch(endpoint, { headers: { Accept: 'application/json' } });
    if (!resp.ok) {
      const errInfo = await resp.json().catch(() => ({}));
      throw new Error(errInfo.detail || 'Lecture des benchmarks indisponible (' + resp.status + ').');
    }
    const data = await resp.json();
    if (!container.isConnected || container.__ortSeq !== seq) return null;

    const state = {
      perfPlanId: data.campagne_performance?.plan_par_defaut || null,
      otherRefIndex: 0,
    };

    const paint = () => {
      if (!container.isConnected || container.__ortSeq !== seq) return;
      container.innerHTML =
        renderComparisonSection(data.comparaison, data.etude, data.commandes_preparation, state, paint) +
        renderPerformanceCampaign(data.campagne_performance, data.commandes_preparation, state);

      const planSelect = container.querySelector('[data-ort-plan-select]');
      if (planSelect) {
        planSelect.onchange = (ev) => {
          state.perfPlanId = ev.target.value;
          paint();
        };
      }
      const otherRefSelect = container.querySelector('[data-ort-other-ref]');
      if (otherRefSelect) {
        otherRefSelect.onchange = (ev) => {
          state.otherRefIndex = Number(ev.target.value) || 0;
          paint();
          const details = container.querySelector('.ort-ref-frame');
          if (details) details.open = true;
        };
      }
      if (typeof options.onIcons === 'function') options.onIcons();
    };

    paint();
    return data;
  } catch (err) {
    if (!container.isConnected || container.__ortSeq !== seq) return null;
    container.innerHTML =
      '<section class="block">' +
      '<h3>Performances et benchmarks OR-Tools</h3>' +
      '<div class="ort-banner err">' +
      esc(err.message || 'Impossible de charger les benchmarks de cette étude.') +
      '</div></section>';
    return null;
  }
}
