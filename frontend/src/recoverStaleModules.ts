const RELOAD_KEY = "resumatch:module-reload";

/** Reload an open tab once per build when a deployment replaces a lazy module. */
export function recoverStaleModules(buildUrl: string): void {
  window.addEventListener("vite:preloadError", (event) => {
    try {
      if (sessionStorage.getItem(RELOAD_KEY) === buildUrl) return;
      sessionStorage.setItem(RELOAD_KEY, buildUrl);
    } catch {
      // Let the error surface if storage is unavailable to guard against reload loops.
      return;
    }
    event.preventDefault();
    window.location.reload();
  });
}
