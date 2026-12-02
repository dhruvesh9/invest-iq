/* Mount page controllers once; release their listeners and requests on departure. */
(() => {
  const entries = [];
  function mount() {
    for (const item of entries) {
      const key = item.key();
      if (key === item.current) continue;
      item.dispose?.(); item.dispose = null; item.current = key;
      if (key) item.dispose = item.mount(key) || null;
    }
  }
  function beforeRender(next) {
    for (const item of entries) {
      if (!item.current) continue;
      const permanent = item.current.closest?.('[data-turbo-permanent]');
      const preserved = permanent?.id && next.querySelector(`[id="${permanent.id}"]`);
      if (preserved) continue;
      item.dispose?.(); item.dispose = null; item.current = null;
    }
  }
  window.InvestIQPages = {
    register(key, init) { entries.push({key, mount:init, current:null, dispose:null}); mount(); },
    mount, beforeRender
  };
  document.addEventListener('turbo:load', mount);
})();
