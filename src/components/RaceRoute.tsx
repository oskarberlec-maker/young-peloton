import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import { Link } from '@tanstack/react-router';
import { ArrowUpRight, Mountain, Route as RouteIcon } from 'lucide-react';
import { loadLeaflet } from '@/lib/leaflet-loader';
import { downsample, loadRoute, loadRouteIndex, loadRouteLinks, pointAtKm, routeStats, type RouteIndexEntry, type RouteLink, type RouteLinkKind, type RoutePoint } from '@/lib/race-route';
import { useLang, type Translations } from '@/lib/i18n';
import { sourceLabel } from '@/lib/source-label';

type Copy = {
  title: string; loading: string; failed: string; none: string; noneHint: string; send: string;
  distance: string; ascent: string; highest: string; lowest: string; loop: string; pointToPoint: string;
  profile: string; noElevation: string; source: string; checked: (d: string) => string;
  otherEdition: (y: number) => string; disclaimer: string; start: string; finish: string; mapLabel: string;
  kinds: Record<RouteLinkKind, string>; edition: (y: number) => string; linksOnly: string;
};

const COPY: Translations<Copy> = {
  en: {
    title: 'Route & elevation profile', loading: 'Loading route…', failed: 'The route could not be loaded.',
    none: 'The organiser has not published a route (GPX) that we could verify yet.', noneHint: 'Junior routes are usually published a few weeks before the race.', send: 'Send us the official route link',
    distance: 'Distance', ascent: 'Elevation gain', highest: 'Highest point', lowest: 'Lowest point', loop: 'Circuit (start = finish)', pointToPoint: 'Point to point',
    profile: 'Elevation profile', noElevation: 'The published GPX has no elevation data, so no profile can be drawn.', source: 'Route source', checked: d => `checked ${d}`,
    otherEdition: y => `This is the ${y} course. The route for this edition may differ.`, disclaimer: 'Distance and climbing are calculated from the GPX and are approximate. The organiser’s technical guide prevails.',
    start: 'Start', finish: 'Finish', mapLabel: 'Route map',
    kinds: { roadbook: 'Road book', guide: 'Technical guide', map: 'Route map', page: 'Race page with route' }, edition: y => `${y} edition`,
    linksOnly: 'No GPX file is published. The official documents below show the route and profile.',
  },
  sl: {
    title: 'Trasa in višinski profil', loading: 'Nalaganje trase…', failed: 'Trase ni bilo mogoče naložiti.',
    none: 'Organizator še ni objavil trase (GPX), ki bi jo lahko preverili.', noneHint: 'Trase mladinskih dirk so navadno objavljene nekaj tednov pred dirko.', send: 'Pošlji nam povezavo na uradno traso',
    distance: 'Dolžina', ascent: 'Višinci', highest: 'Najvišja točka', lowest: 'Najnižja točka', loop: 'Krog (start = cilj)', pointToPoint: 'Od točke do točke',
    profile: 'Višinski profil', noElevation: 'Objavljeni GPX nima podatkov o višini, zato profila ni mogoče narisati.', source: 'Vir trase', checked: d => `preverjeno ${d}`,
    otherEdition: y => `To je trasa iz leta ${y}. Letošnja trasa je lahko drugačna.`, disclaimer: 'Dolžina in višinci so izračunani iz GPX in so približni. Velja tehnični vodnik organizatorja.',
    start: 'Start', finish: 'Cilj', mapLabel: 'Zemljevid trase',
    kinds: { roadbook: 'Knjiga poti', guide: 'Tehnični vodnik', map: 'Zemljevid trase', page: 'Stran dirke s traso' }, edition: y => `izvedba ${y}`,
    linksOnly: 'GPX datoteka ni objavljena. Traso in profil si oglej v uradnih dokumentih spodaj.',
  },
  it: {
    title: 'Percorso e altimetria', loading: 'Caricamento percorso…', failed: 'Impossibile caricare il percorso.',
    none: 'L’organizzatore non ha ancora pubblicato un percorso (GPX) verificabile.', noneHint: 'I percorsi juniores sono di solito pubblicati alcune settimane prima della gara.', send: 'Inviaci il link al percorso ufficiale',
    distance: 'Distanza', ascent: 'Dislivello', highest: 'Punto più alto', lowest: 'Punto più basso', loop: 'Circuito (partenza = arrivo)', pointToPoint: 'In linea',
    profile: 'Altimetria', noElevation: 'Il GPX pubblicato non contiene quote, quindi l’altimetria non è disponibile.', source: 'Fonte del percorso', checked: d => `verificato il ${d}`,
    otherEdition: y => `Questo è il percorso ${y}. Quello di questa edizione può essere diverso.`, disclaimer: 'Distanza e dislivello sono calcolati dal GPX e sono approssimativi. Fa fede la guida tecnica dell’organizzatore.',
    start: 'Partenza', finish: 'Arrivo', mapLabel: 'Mappa del percorso',
    kinds: { roadbook: 'Libro di gara', guide: 'Guida tecnica', map: 'Mappa del percorso', page: 'Pagina della gara con il percorso' }, edition: y => `edizione ${y}`,
    linksOnly: 'Nessun file GPX pubblicato. Percorso e altimetria sono nei documenti ufficiali qui sotto.',
  },
  de: {
    title: 'Strecke & Höhenprofil', loading: 'Strecke wird geladen…', failed: 'Die Strecke konnte nicht geladen werden.',
    none: 'Der Veranstalter hat noch keine überprüfbare Strecke (GPX) veröffentlicht.', noneHint: 'Juniorenstrecken werden meist einige Wochen vor dem Rennen veröffentlicht.', send: 'Link zur offiziellen Strecke senden',
    distance: 'Distanz', ascent: 'Höhenmeter', highest: 'Höchster Punkt', lowest: 'Tiefster Punkt', loop: 'Rundkurs (Start = Ziel)', pointToPoint: 'Von A nach B',
    profile: 'Höhenprofil', noElevation: 'Die veröffentlichte GPX enthält keine Höhendaten, daher gibt es kein Profil.', source: 'Quelle der Strecke', checked: d => `geprüft am ${d}`,
    otherEdition: y => `Dies ist die Strecke von ${y}. Die aktuelle Strecke kann abweichen.`, disclaimer: 'Distanz und Höhenmeter sind aus der GPX berechnet und ungefähr. Maßgeblich ist der technische Leitfaden des Veranstalters.',
    start: 'Start', finish: 'Ziel', mapLabel: 'Streckenkarte',
    kinds: { roadbook: 'Roadbook', guide: 'Technischer Leitfaden', map: 'Streckenkarte', page: 'Rennseite mit Strecke' }, edition: y => `Ausgabe ${y}`,
    linksOnly: 'Keine GPX-Datei veröffentlicht. Strecke und Profil stehen in den offiziellen Dokumenten unten.',
  },
  fr: {
    title: 'Parcours et profil', loading: 'Chargement du parcours…', failed: 'Impossible de charger le parcours.',
    none: 'L’organisateur n’a pas encore publié de parcours (GPX) vérifiable.', noneHint: 'Les parcours juniors sont en général publiés quelques semaines avant la course.', send: 'Envoyez-nous le lien du parcours officiel',
    distance: 'Distance', ascent: 'Dénivelé positif', highest: 'Point culminant', lowest: 'Point le plus bas', loop: 'Circuit (départ = arrivée)', pointToPoint: 'En ligne',
    profile: 'Profil', noElevation: 'Le GPX publié ne contient pas d’altitudes, le profil n’est donc pas disponible.', source: 'Source du parcours', checked: d => `vérifié le ${d}`,
    otherEdition: y => `Il s’agit du parcours ${y}. Celui de cette édition peut être différent.`, disclaimer: 'Distance et dénivelé sont calculés à partir du GPX et sont approximatifs. Le guide technique de l’organisateur fait foi.',
    start: 'Départ', finish: 'Arrivée', mapLabel: 'Carte du parcours',
    kinds: { roadbook: 'Livre de route', guide: 'Guide technique', map: 'Carte du parcours', page: 'Page de la course avec le parcours' }, edition: y => `édition ${y}`,
    linksOnly: 'Aucun fichier GPX publié. Le parcours et le profil figurent dans les documents officiels ci-dessous.',
  },
};

const PROFILE_W = 800, PROFILE_H = 200, PAD_L = 44, PAD_R = 8, PAD_T = 10, PAD_B = 24;

/** Map of the published course plus an interactive elevation profile. */
export function RaceRoute({ raceId, raceName, raceYear }: { raceId: string; raceName: string; raceYear: number }) {
  const { lang, locale } = useLang();
  const t = COPY[lang];
  const [entry, setEntry] = useState<RouteIndexEntry | null | undefined>(undefined);
  const [links, setLinks] = useState<RouteLink[]>([]);
  const [points, setPoints] = useState<RoutePoint[] | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setEntry(undefined); setPoints(null); setError(''); setLinks([]);
    void Promise.all([loadRouteIndex(), loadRouteLinks()]).then(([index, allLinks]) => {
      if (!active) return;
      setLinks(allLinks[raceId] ?? []);
      setEntry(index[raceId] ?? null);
    });
    return () => { active = false; };
  }, [raceId]);

  useEffect(() => {
    if (!entry) return;
    const controller = new AbortController();
    loadRoute(entry, controller.signal)
      .then(p => { if (!controller.signal.aborted) setPoints(p); })
      .catch(e => { if (!controller.signal.aborted) setError(String(e?.message || e)); });
    return () => controller.abort();
  }, [entry]);

  const stats = useMemo(() => (points ? routeStats(points) : null), [points]);
  const [hoverKm, setHoverKm] = useState<number | null>(null);
  const num = (n: number, digits = 0) => n.toLocaleString(locale, { maximumFractionDigits: digits, minimumFractionDigits: digits });

  return <section className="rounded-xl border p-4" aria-labelledby="route-heading">
    <h2 id="route-heading" className="flex items-center gap-2 text-base font-semibold"><RouteIcon size={17} aria-hidden="true" /> {t.title}</h2>
    {entry === undefined && <p className="mt-2 text-sm text-muted-foreground" role="status">{t.loading}</p>}
    {entry === null && !links.length && <div className="mt-2 text-sm text-muted-foreground">
      <p>{t.none} {t.noneHint}</p>
      <Link to="/report" search={{ raceId, raceName, kind: 'Route / GPX' }} className="mt-2 inline-block text-sky-700 underline">{t.send}</Link>
    </div>}
    {entry === null && links.length > 0 && <p className="mt-2 text-sm text-muted-foreground">{t.linksOnly}</p>}
    {links.length > 0 && <RouteLinkList links={links} raceYear={raceYear} t={t} />}
    {entry && <>
      {error && <p role="alert" className="mt-2 text-sm text-red-700">{t.failed} {error}</p>}
      {entry.edition !== raceYear && <p className="mt-2 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">{t.otherEdition(entry.edition)}</p>}
      {entry.note && <p className="mt-2 text-sm font-medium">{entry.note}</p>}
      {!points && !error && <p className="mt-2 text-sm text-muted-foreground" role="status">{t.loading}</p>}
      {points && stats && <>
        <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          <div><dt className="text-muted-foreground">{t.distance}</dt><dd className="text-lg font-bold">{num(stats.distanceKm, 1)} km</dd></div>
          {stats.ascentM !== null && <div><dt className="text-muted-foreground">{t.ascent}</dt><dd className="text-lg font-bold">≈ {num(stats.ascentM)} m</dd></div>}
          {stats.maxEle !== null && <div><dt className="text-muted-foreground">{t.highest}</dt><dd className="text-lg font-bold">{num(stats.maxEle)} m</dd></div>}
          <div><dt className="text-muted-foreground">{stats.loop ? t.loop : t.pointToPoint}</dt><dd className="text-xs text-muted-foreground">{stats.minEle !== null ? `${t.lowest}: ${num(stats.minEle)} m` : ''}</dd></div>
        </dl>
        <RouteMap points={points} hoverKm={hoverKm} label={`${t.mapLabel}: ${raceName}`} startLabel={t.start} finishLabel={t.finish} />
        {stats.ascentM !== null
          ? <ElevationProfile points={points} title={t.profile} hoverKm={hoverKm} onHover={setHoverKm} num={num} />
          : <p className="mt-3 text-sm text-muted-foreground">{t.noElevation}</p>}
      </>}
      <p className="mt-3 text-xs text-muted-foreground">
        {t.source}: <a href={entry.sourceUrl} target="_blank" rel="noopener noreferrer" className="text-sky-700 underline">{sourceLabel(entry.sourceUrl, t.source)}</a>
        {' · '}{t.checked(new Date(entry.checkedAt + 'T12:00:00Z').toLocaleDateString(locale, { timeZone: 'UTC' }))}
        {' · '}<a href={'/data/routes/' + encodeURIComponent(entry.file)} download className="text-sky-700 underline">GPX</a>
      </p>
      <p className="mt-1 text-xs text-muted-foreground">{t.disclaimer}</p>
    </>}
  </section>;
}

function RouteLinkList({ links, raceYear, t }: { links: RouteLink[]; raceYear: number; t: Copy }) {
  const older = [...new Set(links.map(l => l.edition).filter(y => y !== raceYear))].sort();
  return <div className="mt-3">
    <ul className="flex flex-col gap-2 text-sm">
      {links.map(link => <li key={link.url}>
        <a href={link.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-semibold text-sky-700 underline">
          {t.kinds[link.kind]} · {t.edition(link.edition)}<ArrowUpRight size={14} aria-hidden="true" />
        </a>
        <span className="ml-2 text-xs text-muted-foreground">{hostOf(link.url)}</span>
      </li>)}
    </ul>
    {older.map(y => <p key={y} className="mt-2 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">{t.otherEdition(y)}</p>)}
  </div>;
}

const hostOf = (url: string) => { try { return new URL(url).hostname.replace(/^www\./, ''); } catch { return ''; } };

function RouteMap({ points, hoverKm, label, startLabel, finishLabel }: { points: RoutePoint[]; hoverKm: number | null; label: string; startLabel: string; finishLabel: string }) {
  const holder = useRef<HTMLDivElement>(null);
  const mapRef = useRef<any>(null);
  const cursorRef = useRef<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    loadLeaflet().then(() => {
      const L = (window as any).L;
      if (!active || !holder.current || !L) return;
      const map = L.map(holder.current, { zoomControl: true, scrollWheelZoom: false });
      mapRef.current = map;
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap contributors</a>',
        maxZoom: 18,
      }).addTo(map);
      const latlngs = downsample(points, 4000).map(p => [p.lat, p.lon]);
      const line = L.polyline(latlngs, { color: '#0369a1', weight: 4, opacity: 0.9 }).addTo(map);
      const first = points[0]!, last = points[points.length - 1]!;
      L.circleMarker([last.lat, last.lon], { radius: 7, color: '#fff', weight: 2, fillColor: '#b91c1c', fillOpacity: 1 }).addTo(map).bindTooltip(finishLabel);
      L.circleMarker([first.lat, first.lon], { radius: 7, color: '#fff', weight: 2, fillColor: '#15803d', fillOpacity: 1 }).addTo(map).bindTooltip(startLabel);
      cursorRef.current = L.circleMarker([first.lat, first.lon], { radius: 6, color: '#0f172a', weight: 2, fillColor: '#facc15', fillOpacity: 1 });
      map.fitBounds(line.getBounds(), { padding: [20, 20] });
      setError('');
    }).catch(e => { if (active) setError(String(e?.message || e)); });
    return () => { active = false; if (mapRef.current) { mapRef.current.remove(); mapRef.current = null; cursorRef.current = null; } };
  }, [points, startLabel, finishLabel]);

  useEffect(() => {
    const map = mapRef.current, cursor = cursorRef.current;
    if (!map || !cursor) return;
    if (hoverKm === null) { if (map.hasLayer(cursor)) map.removeLayer(cursor); return; }
    const p = points[pointAtKm(points, hoverKm)]!;
    cursor.setLatLng([p.lat, p.lon]);
    if (!map.hasLayer(cursor)) cursor.addTo(map);
  }, [hoverKm, points]);

  return <>
    {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
    <div ref={holder} className="mt-3 h-[300px] w-full rounded-lg border border-border bg-muted md:h-[400px]" aria-label={label} />
  </>;
}

function ElevationProfile({ points, title, hoverKm, onHover, num }: {
  points: RoutePoint[]; title: string; hoverKm: number | null; onHover: (km: number | null) => void; num: (n: number, d?: number) => string;
}) {
  const data = useMemo(() => downsample(points.filter((p): p is RoutePoint & { ele: number } => p.ele !== null), 700), [points]);
  const totalKm = points[points.length - 1]!.km || 1;
  const eles = data.map(p => p.ele);
  const rawMin = Math.min(...eles), rawMax = Math.max(...eles);
  // Keep at least 100 m of vertical range so flat races do not look mountainous.
  const span = Math.max(100, rawMax - rawMin);
  const yMin = Math.max(0, Math.floor((rawMin - span * 0.08) / 50) * 50);
  const yMax = Math.ceil((rawMin + span * 1.1) / 50) * 50;
  const innerW = PROFILE_W - PAD_L - PAD_R, innerH = PROFILE_H - PAD_T - PAD_B;
  const x = (km: number) => PAD_L + (km / totalKm) * innerW;
  const y = (ele: number) => PAD_T + innerH - ((ele - yMin) / (yMax - yMin || 1)) * innerH;
  const line = data.map((p, i) => `${i ? 'L' : 'M'}${x(p.km).toFixed(1)},${y(p.ele).toFixed(1)}`).join('');
  const area = `${line}L${x(totalKm).toFixed(1)},${PAD_T + innerH}L${PAD_L},${PAD_T + innerH}Z`;
  const kmStep = [5, 10, 20, 25, 50].find(s => totalKm / s <= 8) ?? 100;
  const kmTicks = Array.from({ length: Math.floor(totalKm / kmStep) + 1 }, (_, i) => i * kmStep);
  const eleStep = [50, 100, 200, 250, 500].find(s => (yMax - yMin) / s <= 4) ?? 1000;
  const eleTicks = Array.from({ length: Math.floor((yMax - yMin) / eleStep) + 1 }, (_, i) => Math.ceil(yMin / eleStep) * eleStep + i * eleStep).filter(v => v <= yMax);

  const hovered = hoverKm === null ? null : data[pointAtKm(data, hoverKm)] ?? null;
  const move = (e: PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const sx = ((e.clientX - rect.left) / rect.width) * PROFILE_W;
    onHover(Math.min(totalKm, Math.max(0, ((sx - PAD_L) / innerW) * totalKm)));
  };

  return <figure className="mt-4">
    <figcaption className="mb-1 flex items-center justify-between gap-2 text-sm font-semibold">
      <span className="flex items-center gap-1.5"><Mountain size={15} aria-hidden="true" /> {title}</span>
      {hovered && <span className="font-normal text-muted-foreground">km {num(hovered.km, 1)} · {num(hovered.ele)} m</span>}
    </figcaption>
    <svg viewBox={`0 0 ${PROFILE_W} ${PROFILE_H}`} className="h-auto w-full touch-none select-none" role="img"
      aria-label={`${title}: ${num(rawMin)}–${num(rawMax)} m, ${num(totalKm, 1)} km`}
      onPointerMove={move} onPointerDown={move} onPointerLeave={() => onHover(null)}>
      {eleTicks.map(v => <g key={'e' + v}>
        <line x1={PAD_L} x2={PROFILE_W - PAD_R} y1={y(v)} y2={y(v)} stroke="#e2e8f0" />
        <text x={PAD_L - 6} y={y(v) + 4} textAnchor="end" fontSize="11" fill="#64748b">{v}</text>
      </g>)}
      <path d={area} fill="#bae6fd" opacity="0.7" />
      <path d={line} fill="none" stroke="#0369a1" strokeWidth="2" strokeLinejoin="round" />
      {kmTicks.map(v => <text key={'k' + v} x={x(v)} y={PROFILE_H - 6} textAnchor={v === 0 ? 'start' : 'middle'} fontSize="11" fill="#64748b">{v}</text>)}
      <text x={PROFILE_W - PAD_R} y={PROFILE_H - 6} textAnchor="end" fontSize="11" fill="#64748b">km</text>
      {hovered && <g pointerEvents="none">
        <line x1={x(hovered.km)} x2={x(hovered.km)} y1={PAD_T} y2={PAD_T + innerH} stroke="#0f172a" strokeDasharray="3 3" />
        <circle cx={x(hovered.km)} cy={y(hovered.ele)} r="5" fill="#facc15" stroke="#0f172a" strokeWidth="2" />
      </g>}
    </svg>
  </figure>;
}
