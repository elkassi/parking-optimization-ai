from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import streamlit as st

from parking.assistant import parse_request
from parking.cad import CLASSES, classify, inspect_layers, load_plan
from parking.dashboard import render as render_dashboard
from parking.detection_view import render as render_detection
from parking.exports import VALIDATION, pdf_export, results_zip, road_summary
from parking.frontend import VERSION, render_home, render_selection
from parking.history import HistoryError, save_analysis, start_generation
from parking.history_ui import show_admin, show_history
from parking.models import PlanError, Settings
from parking.optimize import analyse
from parking.team_modules import render as render_modules
from parking.samples import MOROCCO, WAYS
from parking.view import plot


ROOT = Path(__file__).resolve().parent
DEMO = "Garage annoté · 34 × 22 m"
VISION = "Démo OpenCV · 38 × 26 m"
DWG = "Terrain enseignant · DWG"
SAMPLES = {DEMO: "01_plan_test_m.dxf", VISION: "plan_vision.dxf",
           "Contour enseignant · DXF": "terrain-exemple.dxf", DWG: "terrain-01.dwg",
           **{label: f"maroc/{name}" for label, name, _, _ in MOROCCO}}
# Schémas pédagogiques estimés, partagés avec Parkform.
SITE_TESTS = {
    label: ROOT / "exemples" / "maroc" / "mghogha" / f"Tanger_Mghogha_{suffix}_estimation.dxf"
    for label, suffix in [
        ("Tanger · Mghogha · Rampe (estimé)", "05_rampe"),
        ("Tanger · Mghogha · Monte-voitures (estimé)", "02_monte_voitures"),
    ]
}
SITE_TESTS = {k: p for k, p in SITE_TESTS.items() if p.is_file()}
GOALS = {
    "A": "Retenir le plus grand nombre de places trouvé.",
    "B": "Dégager les extrémités des rangées et privilégier les voies directes.",
    "C": "Raccourcir le trajet moyen entre les places PMR et l’accès piéton.",
    "D": "Équilibrer capacité, circulation, accès PMR et occupation de la surface.",
}
st.set_page_config(page_title="Projet 13 | Étude de parking", layout="wide", initial_sidebar_state="auto")
st.html("""
<style>
    [data-testid="stAppDeployButton"] { display: none; }
    .stMainBlockContainer { max-width: 1480px; padding-top: 4rem; padding-bottom: 3rem; }
    .stMain h1 { font-size: clamp(1.8rem, 3vw, 2.65rem); letter-spacing: -.045em; line-height: 1.1; }
    .stMain h2, .stMain h3 { font-size: 1.23rem; letter-spacing: -.025em; }
    .stMain [data-testid="stMetric"] { background: white; border: 1px solid #dbe6e1;
        border-radius: .8rem; padding: .62rem .85rem; }
    .stMain [data-testid="stMetricValue"] { font-size: 1.6rem; letter-spacing: -.035em; font-weight: 650; }
    .stSidebar [data-testid="stSidebarContent"] { padding-top: .85rem; }
    .stSidebar h2 { font-size: 1.35rem; letter-spacing: -.032em; }
    .stMain [data-testid="stPlotlyChart"] { border: 1px solid #dbe6e1; border-radius: .85rem;
        overflow: hidden; padding: .15rem; background: #fff; }
    .stMain [data-testid="stExpander"] { background: #FFFFFF; }
    .stMain [data-testid="stSegmentedControl"] button { font-weight: 600; }
    .st-key-kpis [data-testid="stHorizontalBlock"] {
        display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap: .55rem;
    }
    .st-key-kpis [data-testid="stColumn"] { width: 100% !important; min-width: 0 !important; }
    .st-key-entete { background: linear-gradient(120deg, #17493F, #2B7A69); border-radius: 1rem;
        padding: 1rem 1.3rem; }
    .st-key-entete h1, .st-key-entete p { color: #FFFFFF; }
    .st-key-entete [data-testid="stPopover"] button { background: #FFFFFF; border-color: #FFFFFF; }
    .st-key-entete [data-testid="stPopover"] button * { color: #17493F; }
    .stMain h3 { border-left: 4px solid #2B7A69; padding-left: .6rem; }
    .stMain [data-testid="stMetric"] { border-top: 3px solid #2B7A69; box-shadow: 0 2px 8px rgba(25,57,50,.07); }
    .stMain [data-baseweb="tab-list"] { gap: 1.6rem; }
    .stMain [data-baseweb="tab"] p { font-size: 1.02rem; font-weight: 600; }
    .st-key-plan_info [data-testid="stHorizontalBlock"] {
        display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap: .55rem;
    }
    .st-key-plan_info [data-testid="stColumn"] { width: 100% !important; min-width: 0 !important; }
    @media (max-width: 760px) {
        .st-key-entete { padding: .7rem .8rem; }
        .stMainBlockContainer { padding-top: 3.35rem; }
        .stMain h1 { font-size: 1.65rem; }
        .stMain [data-testid="stMetric"] { padding:.45rem .55rem; }
        .stMain [data-testid="stMetricLabel"] p { font-size: .76rem; }
        .stMain [data-testid="stMetricValue"] { font-size: 1.15rem; }
        .stMain [data-testid="stSegmentedControl"] button { padding: 0.25rem .45rem; }
        .stMain [data-testid="stSegmentedControl"] button p { font-size: .8rem; }
        .stMain .st-key-kpis [data-testid="stHorizontalBlock"] { gap: .35rem; }
    }
    @media (max-width: 425px) {
        .st-key-kpis [data-testid="stHorizontalBlock"] { grid-template-columns: repeat(2, minmax(0,1fr)); }
    }
</style>
""")
state = st.session_state


@st.cache_data(show_spinner=False, max_entries=8)
def read_layers(filename, contents):
    return inspect_layers(filename, contents)


@st.cache_data(show_spinner=False, max_entries=8)
def calculate(filename, contents, configuration):
    settings = Settings.model_validate(configuration)
    return analyse(load_plan(filename, contents, settings), settings)


def number(value, digits=1):
    return "—" if value is None else f"{value:.{digits}f}".replace(".", ",")


def summary(item):
    return (f"{item.title} · {item.count} places, dont {item.pmr} PMR. "
            f"Circulation {number(item.circulation)}/100. "
            + (f"Trajet PMR moyen de {number(item.walk, 2)} m. " if item.pmr else "")
            + f"Score global de {number(item.score)}/100.")


def queue_command(text=None):
    state["pending_command"] = text or state["chat_input"]


def ranking(result):
    return sorted(result.layouts, key=lambda item: (-item.score, -item.count, item.profile))


def accept_result(result, parameters):
    """Accepter un nouveau calcul, même si le solveur a réutilisé le cache."""
    state.update(result=result, last_inputs=(filename, digest, parameters.model_dump_json()),
                 generation=start_generation(result, contents))
    forget_exports()
    for key in ("saved_id", "saved_tracking"):
        state.pop(key, None)


TIPS = (
    ("unité", "Ouvrez « Unités et calques » et choisissez la bonne unité du dessin."),
    ("Emprise", "Ouvrez « Unités et calques », cochez « Configurer les calques » et désignez le contour."),
    ("DWG", "Exportez le dessin en DXF depuis votre logiciel CAD, puis importez ce fichier."),
    ("OpenCV", "Désactivez « Détection des formes · OpenCV » dans le menu de gauche."),
    ("transfert", "Ouvrez « Dimensions et circulation » et réduisez la bande de transfert."),
    ("100 000", "Exportez un seul niveau et simplifiez le dessin."),
)


def show_error(error):
    message = str(error)
    st.error(f"**Le plan n’a pas pu être analysé.** {message}")
    tip = next((text for word, text in TIPS if word.lower() in message.lower()),
               "Vérifiez que le fichier est un DXF ou DWG valide contenant un seul niveau.")
    st.info(f"**Comment corriger :** {tip}", icon=":material/build:")


def forget_exports():
    for key in ("export_token", "bundle", "selection_token", "selection_bundle", "selection_pdf",
                "choice_token", "choice_zip", "choice_pdf",
                "dashboard_token", "dashboard_bundle"):
        state.pop(key, None)


def answer(text, current):
    shown = next((x for x in current.layouts if x.profile == state.get("profile")), current.layouts[0])
    req = parse_request(text, shown.pmr)
    if req.kind == "pmr":
        changed = options.model_copy(update={"min_pmr": req.minimum})
        with st.spinner(f"Nouvelle recherche avec un minimum de {req.minimum} places PMR…"):
            try:
                revised = calculate(filename, contents, changed.model_dump())
            except PlanError as error:
                return f"{error} L’étude précédente est conservée."
        if not revised.layouts:
            return (f"Aucun plan trouvé avec un minimum de {req.minimum} places PMR. "
                    f"Le plan affiché et ses {shown.pmr} places PMR sont conservés.")
        choice = next((x for x in revised.layouts if x.profile == "C"), revised.layouts[0])
        accept_result(revised, changed)
        state.update(sync_pmr=req.minimum, profile=choice.profile, compare_count=None, section="Implantations")
        return req.message + " " + summary(choice)
    if req.kind == "select":
        match = next((x for x in current.layouts if x.profile == req.profile), None)
        if match is None:
            return f"La variante {req.profile} n’est pas disponible avec ces paramètres."
        state.update(profile=match.profile, compare_count=None, section="Implantations")
        return summary(match) + " " + GOALS[match.profile]
    if req.kind == "compare":
        best = ranking(current)[:req.limit]
        state.update(compare_count=len(best), profile=best[0].profile, section="Comparaison")
        return "Classement par score global. " + " · ".join(
            f"{x.profile} ({number(x.score)}/100, {x.count} places)" for x in best
        ) + ". Le tableau comparatif détaille ces résultats."
    return req.message


if "sync_pmr" in state:
    state["pmr"] = state.pop("sync_pmr")
state.setdefault("pmr", 2)

st.sidebar.header("Projet 13")
if st.sidebar.button("Historique local", key="open_history", width="stretch"):
    show_history()
if st.sidebar.button("Données et versions", key="open_admin", width="stretch"):
    show_admin()

with st.sidebar:
    source = st.selectbox("Plan à analyser", [*SAMPLES, *SITE_TESTS, "Importer mon plan"])
    if source == "Importer mon plan":
        uploaded = st.file_uploader("Choisir un DXF ou DWG", type=["dxf", "dwg"])
        if uploaded is None:
            st.info("Importez le dessin d’un seul niveau avec le bouton ci-dessus.")
            st.title("Importer un plan", anchor=False)
            st.markdown("1. Choisissez un fichier **DXF ou DWG** dans le menu de gauche.\n"
                        "2. Vérifiez les **unités, calques et dimensions**.\n"
                        "3. Cliquez sur **Générer les variantes**.")
            st.stop()
        filename, contents = uploaded.name, uploaded.getvalue()
    else:
        sample = SITE_TESTS.get(source) or ROOT / "exemples" / SAMPLES[source]
        filename, contents = sample.name, sample.read_bytes()
    digest = sha256(contents).hexdigest()
    if filename.startswith("Tanger_Mghogha_"):
        st.caption("Schéma estimatif du sous-sol à partir d’un projet architectural. "
                   "Échelle, poteaux et accès à vérifier. Les rampes et monte-voitures "
                   "ne sont pas simulés en trois dimensions.")
    if digest in WAYS:
        st.caption(f"[Emprise cartographique](https://www.openstreetmap.org/way/{WAYS[digest]}) "
                   "· [© les contributeurs d’OpenStreetMap](https://www.openstreetmap.org/copyright) "
                   "· ODbL 1.0. Accès et obstacles à vérifier. La capacité réelle est inconnue.")
    vision = st.toggle("Détection des formes · OpenCV", value=source == VISION, key=f"vision-{digest}",
                       help="Propose des murs, poteaux, portes et escaliers sur les calques non identifiés.")
    angle = st.selectbox("Angle des places standard", ["auto", 90, 60, 45, 0],
                         format_func=lambda v: "Auto · 90°, 60°, 45°" if v == "auto" else f"{v}°")
    pmr = st.number_input("Minimum de places PMR", 0, 20, step=1, key="pmr")
    with st.expander("Unités et calques"):
        unit_choices = {"Automatique": "auto", "Mètres (m)": "m", "Centimètres (cm)": "cm",
                        "Millimètres (mm)": "mm", "Pouces (po)": "po", "Pieds (pi)": "pi"}
        units = unit_choices[st.selectbox("Unité du dessin", list(unit_choices),
                                         index=1 if source == DWG else 0, key=f"units-{digest}")]
        overrides = {}
        if st.checkbox("Configurer les calques du dessin", key=f"layers-{digest}"):
            try:
                counts = read_layers(filename, contents)
            except PlanError as error:
                st.error(str(error))
                counts = {}
            for layer, count in counts.items():
                choices = [None, *CLASSES]
                classification = classify(layer)
                selected = st.selectbox(
                    f"{layer} · {count}", choices,
                    format_func=lambda name: "Détection automatique" if name is None else CLASSES[name],
                    index=choices.index(classification), key=f"layer-{digest}-{layer}"
                )
                if selected is not None and selected != classification:
                    overrides[layer] = selected
    if source == DWG:
        st.caption("Ce DWG déclare des pouces. L’exemple utilise des mètres à titre d’hypothèse d’essai.")
    with st.expander("Dimensions et circulation"):
        multi_aisle = st.checkbox(
            "Tester plusieurs allées reliées", value=True, key="multi_aisle",
            help="Le moteur conserve aussi les solutions à une seule allée. "
                 "Pour comparer, décochez cette option et régénérez les variantes avec les mêmes réglages.",
        )
        adaptive_access = st.checkbox(
            "Accès adaptatif (seuils étroits et rampes)", value=False, key="adaptive_access",
            help="Autorise un chemin de raccordement calibré et une zone de manœuvre réservée "
                 "entre un seuil inférieur à la largeur de voie et l’allée intérieure (étude 2D, sans validation des pentes).",
        )
        retention = st.slider(
            "Capacité visée pour B (%)", 90, 100, 95, disabled=not multi_aisle,
            help="Sur un réseau de plusieurs allées, B recherche le meilleur dégagement "
                 "en gardant cette part des places de A. Sans solution distincte au seuil, "
                 "la variante initiale est signalée.",
        )
        aisle_width = st.number_input("Largeur de voie (m)", 3.0, 9.0, 6.0, 0.1)
        width = st.number_input("Largeur standard (m)", 1.8, 4.0, 2.5, 0.1)
        depth = st.number_input("Longueur (m)", 3.5, 8.0, 5.0, 0.1)
        clearance = st.number_input("Dégagement des places (m)", 0.0, 2.0, 0.2, 0.05)
        pmr_width = st.number_input("Largeur PMR (m)", 2.8, 5.0, 3.3, 0.1)
        transfer = st.number_input("Bande de transfert (m)", 0.5, 1.8, 0.8, 0.05)
        pedestrian = st.number_input("Largeur du cheminement PMR (m)", 0.9, 3.0, 1.5, 0.1)
    options = Settings(units=units, layer_overrides=overrides, vision=vision, angle=angle, width=width,
                       depth=depth, aisle_width=aisle_width, clearance=clearance, min_pmr=pmr,
                       pmr_width=pmr_width, transfer_width=transfer, pedestrian_width=pedestrian,
                       multi_aisle=multi_aisle, adaptive_access=adaptive_access,
                       circulation_retention=retention if multi_aisle else 95)
    token = (filename, digest, options.model_dump_json())
    run = st.button("Générer les variantes", type="primary", width="stretch")
    save_slot = st.container()
    st.caption("Étude préliminaire sur un niveau 2D. " + VALIDATION)
    st.caption(f"Version {VERSION}")

with st.container(key="entete", horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    st.title("Étude de parking", width="content", anchor=False)
    assistant_slot = st.empty()
ready = state.get("last_inputs") == token and "result" in state
if run or (source in (DEMO, VISION) and state.get("last_demo") != (source, digest)):
    state.pop("result", None)
    forget_exports()
    state.pop("pending_command", None)
    state.update(chat_history=[], compare_count=None, profile="A", section="Implantations")
    try:
        with st.spinner("Lecture du plan et recherche de configurations…", show_time=True):
            accept_result(calculate(filename, contents, options.model_dump()), options)
    except PlanError as error:
        show_error(error)
        st.stop()
    state.last_demo = (source, digest)
    ready = True

if not ready:
    st.info("Le plan ou les paramètres ont changé. Cliquez sur « Générer les variantes » pour actualiser l’étude.",
            icon=":material/refresh:")
    st.stop()

analysis = state.result
plan = analysis.plan
with save_slot:
    was_saved = "saved_id" in state
    if st.button("Enregistrer l’étude", disabled=was_saved, key="save_study", width="stretch"):
        try:
            saved = save_analysis(analysis, contents, generation=state.generation)
        except HistoryError as error:
            st.error(str(error))
        else:
            state.update(saved_id=saved["analyse_id"], saved_tracking=saved["suivi_mlflow"],
                         generation=replace(state.generation, run_id=saved["run_id"],
                                            suivi_mlflow=saved["suivi_mlflow"], version_dvc=saved["version_dvc"]))
            st.rerun()
    if was_saved:
        st.caption(f"Étude {state.saved_id[:8]} enregistrée dans l’historique local.")
        if state.saved_tracking in ("erreur", "liaison_incomplete", "en_attente"):
            st.warning("Liaison MLflow non confirmée. L’étude est sauvegardée dans SQLite.")
    elif state.generation.suivi_mlflow == "erreur":
        st.caption("Suivi MLflow indisponible. L’enregistrement local reste possible.")

st.caption(f"Plan étudié : **{plan.name}**")
with st.container(key="plan_info"):
    info = st.columns(3, gap="small")
    info[0].metric("Surface au sol", f"{number(plan.boundary.area)} m²")
    info[1].metric("Surface utile", f"{number(analysis.usable.area)} m²",
                   help="Surface disponible avant implantation")
    info[2].metric("Variantes", len(analysis.layouts))
if analysis.notes:
    with st.expander("Points à vérifier", expanded=True):
        for note in analysis.notes:
            st.write(f"• {note}")

if not analysis.layouts:
    st.warning("Aucune variante trouvée avec ces paramètres. Vérifiez les cotes, les accès et "
               "les hypothèses de circulation. Ce résultat ne signifie pas que le site ne contient aucune place.")
    st.plotly_chart(plot(analysis), width="stretch")
    st.stop()

if command := state.pop("pending_command", None):
    reply = answer(command, analysis)
    state.chat_history = [*state.get("chat_history", []), (command, reply)][-8:]
    state["notice"] = reply
    if "sync_pmr" in state:
        st.rerun()

if notice := state.pop("notice", None):
    st.toast(notice, icon=":material/chat:")

by_profile = {item.profile: item for item in analysis.layouts}
if state.get("profile") not in by_profile:
    state.profile = next(iter(by_profile))

home, main, compare, dashboard, detection, downloads_tab = st.tabs(
    ["Accueil", "Implantations", "Comparaison", "Tableau de bord", "Lecture du plan", "Exports"],
    key="section", default="Implantations", on_change="rerun")
with home:
    render_home()
with main:
    active = st.segmented_control("Objectif de la variante", list(by_profile), key="profile",
                                  format_func=lambda code: by_profile[code].title,
                                  label_visibility="collapsed", width="stretch", required=True)
    layout = by_profile.get(active, analysis.layouts[0])
    stats = analysis.indicators(layout)
    with st.container(key="kpis"):
        metrics = st.columns(4, gap="small")
        metrics[0].metric("Places", layout.count)
        metrics[1].metric("Dont PMR", layout.pmr)
        metrics[2].metric("Trajet PMR", f"{number(layout.walk, 2)} m" if layout.pmr else "—")
        metrics[3].metric("Score /100", number(layout.score))
    st.caption(GOALS[layout.profile] + f"  ·  Circulation {number(layout.circulation)}/100"
               + f"  ·  {road_summary(layout.road)}"
               + f"  ·  Surface libre {number(layout.residual.area)} m²"
               + (f"  ·  Places standard à {stats['angle_deg']}°" if stats["angle_deg"] is not None else ""))
    if layout.profile == "B" and by_profile["A"].road.aisles:
        reference = by_profile["A"]
        target = (reference.count * analysis.settings.circulation_retention + 99) // 100
        diff = layout.circulation - reference.circulation
        sign = "+" if diff > 0 else ""
        label = "Objectif atteint" if layout.count >= target else "Seuil non atteint"
        st.info(f"{label} · {layout.count} places sur {reference.count} "
                f"({number(100 * layout.count / reference.count)} %, cible {target} places minimum). "
                f"Écart avec A de {sign}{number(diff)} points de circulation. "
                f"Recul minimal de {number(stats['recul_m'], 2)} m.")
    if layout.road.connectors:
        access = "L’accès véhicules est proposé par le moteur. " if layout.road.inferred else ""
        st.caption("Les pointillés violets relient les allées. " + access
                   + "Faites vérifier les accès et les manœuvres aux jonctions par un professionnel.")
    elif layout.road.inferred:
        st.caption("L’accès véhicules est proposé par le moteur et reste à confirmer.")
    st.plotly_chart(plot(analysis, layout), width="stretch", key=f"implantation-{digest}-{layout.id}",
                    config={"displaylogo": False, "scrollZoom": False})
    if state.get("export_token") != token:
        state.update(bundle=results_zip(analysis), export_token=token)
    with ZipFile(BytesIO(state.bundle)) as archive:
        dxf_bytes = archive.read(f"{layout.id}.dxf")
        pdf_bytes = archive.read("Resultat attendu - Projet 13.pdf")
    downloads = st.columns(3)
    downloads[0].download_button("Plan DXF", dxf_bytes, f"{layout.id}.dxf",
                                 mime="application/dxf", width="stretch", on_click="ignore")
    downloads[1].download_button("Rapport PDF", pdf_bytes, "Resultat attendu - Projet 13.pdf",
                                 mime="application/pdf", width="stretch", on_click="ignore")
    downloads[2].download_button("Dossier complet ZIP", state.bundle, "Resultats - Projet 13.zip",
                                 mime="application/zip", width="stretch", on_click="ignore")
    with st.expander("Où reste-t-il de la place ?"):
        st.write(f"La surface en beige représente {number(layout.residual.area)} m² libres après retrait "
                 "des places, de la voie et des cheminements. Un espace libre peut être trop étroit ou sans accès.")
        for reason, value in analysis.residual_areas(layout).items():
            st.write(f"**{reason}**  ·  {number(value)} m²")
        st.caption("Une zone à étudier peut encore être bloquée par sa forme ou les dégagements requis.")

with compare:
    limit = state.get("compare_count")
    ranked = ranking(analysis)
    if limit and limit < len(ranked):
        st.caption(f"Les {limit} meilleurs scores sont affichés à la demande de l’assistant.")
        if st.button("Afficher toutes les variantes"):
            state.compare_count = None
            st.rerun()
    comparison = []
    for candidate in ranked[:limit]:
        row = analysis.indicators(candidate)
        comparison.append({
            "Variante": candidate.title, "Score /100": row["score_sur_100"], "Total": row["total"],
            "PMR": row["pmr"], "Trajet PMR (m)": row["marche_pmr_m"], "Circulation /100": row["circulation_sur_100"],
            "Allées": row["nb_allees"],
            "Recul (m)": row["recul_m"], "Libre (m²)": row["surface_libre_m2"], "Angle (°)": row["angle_deg"],
            "Standard": row["standard"], "m²/place": row["m2_par_place"], "Longueur des axes (m)": row["voie_m"],
            "Dégagement min. (m)": row["degagement_min_m"], "Virages": row["virages"],
        })
    details = st.toggle("Afficher tous les indicateurs", key="details")
    essential = ["Variante", "Score /100", "Total", "PMR", "Trajet PMR (m)", "Circulation /100"]
    if any(row["Allées"] > 1 for row in comparison):
        essential.insert(3, "Allées")
    st.dataframe(comparison, hide_index=True, width="stretch", column_order=None if details else essential)
    if limit:
        selected = ranked[:limit]
        count = len(selected)
        plural = "s" if count > 1 else ""
        if len(ranked) < 3:
            st.info(f"Seulement {count} variante{plural} disponible{plural} avec ces paramètres.")
        selection_token = (token, tuple(item.id for item in selected))
        if state.get("selection_token") != selection_token:
            state.update(selection_bundle=results_zip(analysis, selected),
                         selection_pdf=pdf_export(analysis, selected),
                         selection_token=selection_token)
        exports = st.columns(2)
        exports[0].download_button(f"Exporter la sélection ({count})", state.selection_bundle,
                                   "Selection - Projet 13.zip", mime="application/zip", type="primary",
                                   width="stretch", on_click="ignore")
        exports[1].download_button(f"PDF de la sélection ({count})", state.selection_pdf,
                                   "Selection - Projet 13.pdf", mime="application/pdf",
                                   width="stretch", on_click="ignore")
    st.download_button("Dossier complet ZIP", state.bundle, "Resultats - Projet 13.zip",
                       mime="application/zip", key="full_from_compare", on_click="ignore")
    st.subheader("Angles évalués")
    st.dataframe([{"Angle standard": f"{t['angle_deg']}°", "Tracés testés": t["voies_testees"],
                   "Meilleure capacité trouvée": t["meilleure_capacite"], "État": t["statut"]}
                  for t in analysis.trials], hide_index=True, width="stretch")
    st.caption("Les places PMR restent à 90°. Pour dessiner une autre orientation, choisissez son angle puis relancez le calcul.")
    with st.expander("Comment lire les scores ?", expanded=True):
        st.write("Le score global combine la capacité (40 %), la circulation (25 %), le trajet PMR (25 %) "
                 "et la part de la surface disponible occupée par les places (10 %). "
                 "Sans PMR, les trois autres poids sont renormalisés.")
        st.write("La circulation tient compte du recul des places aux extrémités et aux virages (50 points), "
                 "de la marge entre voie et obstacles (25 points) et du nombre de virages (25 points). "
                 "Il s’agit d’un indicateur géométrique. Les manœuvres restent à vérifier.")
        st.write("Les variantes conservent au moins 90 % de la meilleure capacité trouvée. "
                 "Le solveur explore un ensemble limité de voies et de positions. "
                 "Un statut OPTIMAL porte sur un essai avec ses seuls candidats.")
    st.caption(VALIDATION)

with detection:
    st.caption(f"Unité du dessin · {plan.source_units}   /   Géométrie de travail en mètres")
    st.plotly_chart(plot(analysis), width="stretch", key=f"entites-{digest}", config={"displaylogo": False})
    render_detection(analysis, filename, contents)
    features = []
    for kind in CLASSES:
        items = plan.of_kind(kind)
        if items:
            proposed = sum(f.inferred for f in items)
            features.append({"Élément": CLASSES[kind], "Total": len(items), "Calques ou blocs": len(items)-proposed,
                             "Hypothèses OpenCV": proposed, "Calques": ", ".join(sorted({f.layer for f in items}))})
    if features:
        st.dataframe(features, hide_index=True, width="stretch")
    if plan.unclassified_layers:
        st.caption("Calques à vérifier dans « Unités et calques »")
        st.dataframe([{"Calque": k, "Entités non classées": v}
                      for k,v in plan.unclassified_layers.items()], hide_index=True, width="stretch")
    st.caption("OpenCV peut proposer des murs, poteaux, escaliers et portes à partir des formes. "
               "Les rampes et accès nécessitent des noms de calques ou une affectation manuelle.")

with assistant_slot.popover("Assistant", type="primary", icon=":material/chat:"):
    st.subheader("Assistant du plan")
    history = state.get("chat_history", [])
    if history:
        st.caption("Dernière demande")
        st.text(history[-1][0])
        st.write(history[-1][1])
    st.chat_input("Ajouter 3 places PMR…", key="chat_input", on_submit=queue_command, max_chars=300)
    with st.expander("Commandes en français"):
        st.caption("Assistant local à commandes. Chaque clic applique la demande au plan affiché.")
        for prompt in ("Maximiser le nombre de places", "Ajouter 3 places réservées aux PMR",
                       "Améliorer la circulation des véhicules", "Optimiser les accès PMR",
                       "Meilleur compromis", "Comparer les trois meilleures implantations"):
            st.button(prompt, on_click=queue_command, args=(prompt,), width="stretch")
    if len(history) > 1:
        with st.expander("Historique"):
            for question, response in reversed(history[:-1]):
                st.text(question)
                st.write(response)

with downloads_tab:
    st.subheader("Télécharger l’étude")
    st.write(f"Plan **{plan.name}** · {len(analysis.layouts)} variante(s) calculée(s).")
    st.download_button("Dossier complet ZIP", state.bundle, "Resultats - Projet 13.zip",
                       mime="application/zip", type="primary", key="full_from_exports", on_click="ignore")
    st.caption("Le PDF, les indicateurs JSON et un DXF par variante.")
    st.download_button(f"DXF de la variante affichée ({layout.profile})", dxf_bytes, f"{layout.id}.dxf",
                       mime="application/dxf", key="dxf_from_exports", on_click="ignore")
    st.subheader("Exporter une sélection")
    render_selection(analysis, token)
    st.caption(VALIDATION)

with dashboard:
    render_dashboard(analysis, token, plan_sha256=state.generation.plan_sha256)
    render_modules(state.generation, state.get("saved_id"))
