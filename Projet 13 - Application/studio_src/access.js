// La clé reste en mémoire dans cet onglet. Plusieurs requêtes partagent la même saisie.
let key = '';
let prompt;
let epoch = 0;

function askForKey(rejected) {
  if (prompt) return prompt;
  const dialog = document.createElement('dialog');
  dialog.setAttribute('aria-labelledby', 'access-title');
  dialog.innerHTML = `
    <form method="dialog" autocomplete="off" class="modalBody">
      <h3 id="access-title">Accès à Parkform</h3>
      <p>${rejected ? 'La clé a été refusée. Vérifiez la valeur saisie.' :
        'Ce serveur demande une clé API. Elle sera oubliée au rechargement de la page.'}</p>
      <label for="access-key">Clé API</label>
      <div class="input"><input type="password" id="access-key" required autofocus autocomplete="off" /></div>
      <div class="pair foot">
        <button class="primary" value="open">Continuer</button>
        <button class="outline" value="cancel" formnovalidate>Annuler</button>
      </div>
    </form>`;
  document.body.append(dialog);
  prompt = new Promise((resolve, reject) => {
    dialog.onclose = () => {
      epoch += 1;
      key = dialog.returnValue === 'open' ? dialog.querySelector('input').value : '';
      dialog.remove();
      prompt = undefined;
      if (key) resolve();
      else reject(new Error('Accès annulé. Réessayez avec la clé du serveur.'));
    };
    dialog.showModal();
  });
  return prompt;
}

export async function apiFetch(url, options = {}) {
  const opts = options || {};
  const headers = new Headers(opts.headers || {});
  for (;;) {
    if (prompt) await prompt;
    const sent = key;
    const seenEpoch = epoch;
    if (sent) headers.set('X-API-Key', sent);
    else headers.delete('X-API-Key');
    const response = await fetch(url, {
      ...opts, headers, mode: 'same-origin', redirect: 'error',
    });
    if (response.status !== 401) return response;
    const error = await response.json().catch(() => ({}));
    if (error.code === 'api_unconfigured') throw new Error(error.detail);
    if (seenEpoch !== epoch && !key) {
      throw new Error('Accès annulé. Réessayez avec la clé du serveur.');
    }
    if (seenEpoch === epoch && sent === key) await askForKey(Boolean(sent));
  }
}
