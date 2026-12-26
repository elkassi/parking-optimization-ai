/**
 * Points d'insertion non bloquants pour l'assemblage des branches dans Parkform :
 * - 'benchmarks'        : Comparaison -> Performances et benchmarks (studio_src/benchmarks.js, Haitham)
 * - 'vision-details'    : Analyse -> Origine des objets (studio_src/vision-details.js, Sara)
 * - 'tracking-analysis' : Analyse -> Traçabilité (studio_src/tracking-details.js, Maissae)
 * - 'tracking-data'     : Données et versions (studio_src/tracking-details.js, Maissae)
 *
 * Aucun import statique vers un module absent de la branche frontend : si un module n'est pas
 * encore raccordé, les sections existantes restent intégralement fonctionnelles.
 */
const registry = new Map();

export function registerSlot(slotName, renderer) {
  if (typeof slotName === 'string' && typeof renderer === 'function') {
    registry.set(slotName, renderer);
  }
}

export function mountSlot(slotName, container, context = {}) {
  if (!container) return null;
  const renderer = registry.get(slotName) || globalThis.PARKFORM_SLOTS?.[slotName];
  if (typeof renderer !== 'function') return null;
  return Promise.resolve(renderer(container, context)).catch((err) => {
    container.innerHTML =
      '<section class="block"><p>Module complémentaire indisponible (' +
      String(err?.message || slotName) +
      ').</p></section>';
    return null;
  });
}

if (typeof globalThis !== 'undefined') {
  globalThis.PARKFORM_SLOTS = globalThis.PARKFORM_SLOTS || {};
  globalThis.registerParkformSlot = registerSlot;
}
