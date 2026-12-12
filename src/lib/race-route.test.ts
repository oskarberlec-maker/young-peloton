import { describe, expect, it } from 'vitest';
import { downsample, haversineKm, parseGpx, pointAtKm, routeStats, validRouteEntry, validRouteLink } from './race-route';

const gpx = (pts: [number, number, number | null][], tag = 'trkpt') => `<?xml version="1.0"?>
<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>
${pts.map(([lat, lon, ele]) => `<${tag} lat="${lat}" lon="${lon}">${ele === null ? '' : `<ele>${ele}</ele>`}</${tag}>`).join('\n')}
</trkseg></trk></gpx>`;

describe('race routes', () => {
  it('measures distance along the track', () => {
    // 0.01° of latitude ≈ 1.112 km
    const points = parseGpx(gpx([[46, 14, 300], [46.01, 14, 310], [46.02, 14, 300]]));
    expect(points).toHaveLength(3);
    expect(points[2]!.km).toBeCloseTo(2.224, 2);
    expect(haversineKm({ lat: 46, lon: 14 }, { lat: 46, lon: 14 })).toBe(0);
  });

  it('counts climbing but ignores small noise', () => {
    const points = parseGpx(gpx([[46, 14, 300], [46.001, 14, 302], [46.002, 14, 299], [46.003, 14, 350], [46.004, 14, 320]]));
    const stats = routeStats(points);
    expect(stats.ascentM).toBe(50);
    expect(stats.descentM).toBe(30);
    expect(stats.minEle).toBe(299);
    expect(stats.maxEle).toBe(350);
    expect(stats.loop).toBe(false);
  });

  it('reports no elevation when the GPX has none, and detects circuits', () => {
    const points = parseGpx(gpx([[46, 14, null], [46.01, 14, null], [46.0005, 14, null]], 'rtept'));
    const stats = routeStats(points);
    expect(stats.ascentM).toBeNull();
    expect(stats.loop).toBe(true);
  });

  it('rejects files without a route', () => {
    expect(() => parseGpx('<gpx></gpx>')).toThrow();
    expect(() => parseGpx('not xml <')).toThrow();
  });

  it('downsamples and finds the closest point', () => {
    const points = Array.from({ length: 1000 }, (_, i) => ({ lat: 0, lon: 0, ele: null, km: i / 10 }));
    const small = downsample(points, 100);
    expect(small).toHaveLength(100);
    expect(small[0]).toBe(points[0]);
    expect(small[99]).toBe(points[999]);
    expect(pointAtKm(points, 12.34)).toBe(123);
  });

  it('accepts only complete, safe index entries', () => {
    const ok = { file: 'uci-2027-80539.gpx', edition: 2027, sourceUrl: 'https://example.org/route', checkedAt: '2027-02-10' };
    expect(validRouteEntry(ok)).toBe(true);
    expect(validRouteEntry({ ...ok, file: '../secret.gpx' })).toBe(false);
    expect(validRouteEntry({ ...ok, sourceUrl: 'javascript:alert(1)' })).toBe(false);
    expect(validRouteEntry({ ...ok, checkedAt: 'yesterday' })).toBe(false);
  });

  it('accepts only https route links with a known kind and edition', () => {
    const ok = { url: 'https://organiser.example/roadbook-2026.pdf', kind: 'roadbook', edition: 2026 };
    expect(validRouteLink(ok)).toBe(true);
    expect(validRouteLink({ ...ok, url: 'http://organiser.example/x' })).toBe(false);
    expect(validRouteLink({ ...ok, kind: 'video' })).toBe(false);
    expect(validRouteLink({ ...ok, edition: '2026' })).toBe(false);
  });
});
