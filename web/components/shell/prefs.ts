/*
 * Sidebar preference, shared by the (server) studio layout and the (client) StudioProviders.
 * The sidebar width and its label fades are pure CSS keyed on <html data-sidebar="collapsed|expanded">, so the stored
 * state can be applied before the first paint: no expand-then-collapse animation on load.
 */
export const SIDEBAR_KEY = "labeltwin.sidebar";

/** Inline script for app/(studio)/layout.tsx: applies the stored sidebar state before the shell paints. */
export const SIDEBAR_SCRIPT = `try{document.documentElement.dataset.sidebar=localStorage.getItem('${SIDEBAR_KEY}')==='collapsed'?'collapsed':'expanded'}catch(e){}`;
