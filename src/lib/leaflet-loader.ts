// Use the archived, locally served Leaflet dependencies; no extra npm package is required.
const LEAFLET_ROOT = '/vendor/leaflet/';
let loadPromise: Promise<void> | undefined;
/** Loads Leaflet (and the marker-cluster plugin) once, shared by every map on the site. */
export function loadLeaflet() {
  if (loadPromise) return loadPromise;
  const stylesheet = (href: string) => {
    if (!document.querySelector(`link[href="${href}"]`)) {
      const link = document.createElement('link'); link.rel = 'stylesheet'; link.href = href;
      document.head.appendChild(link);
    }
  };
  const clusterStyleId = 'young-peloton-cluster-style';
  if (!document.getElementById(clusterStyleId)) {
    const style = document.createElement('style');
    style.id = clusterStyleId;
    style.textContent = `.marker-cluster { background:rgba(14,116,144,.26); border-radius:50%; } .marker-cluster div { display:flex; align-items:center; justify-content:center; width:30px; height:30px; margin:5px; border-radius:50%; background:#0e7490; color:white; font-weight:700; font-size:12px; } .marker-cluster-medium div {background:#0369a1} .marker-cluster-large div {background:#164e63}`;
    document.head.appendChild(style);
  }
  const script = (src: string) => new Promise<void>((resolve,reject) => {
    if ((src.endsWith('/leaflet.js') && (window as any).L) || (src.endsWith('/leaflet.markercluster.js') && (window as any).L?.markerClusterGroup)) return resolve();
    const s = document.createElement('script'); s.src=src; s.async=true;
    s.onload=()=>resolve();s.onerror=()=>reject(new Error(`Map script failed: ${src}`));document.head.appendChild(s);
  });
  stylesheet(LEAFLET_ROOT + 'leaflet.css');
  stylesheet(LEAFLET_ROOT + 'MarkerCluster.css');
  loadPromise=script(LEAFLET_ROOT+'leaflet.js').then(()=>script(LEAFLET_ROOT+'leaflet.markercluster.js')).catch(e=>{loadPromise=undefined;throw e;});
  return loadPromise;
}
