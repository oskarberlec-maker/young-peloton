import { heightAt, surfaceY } from './season-profile';

/**
 * A small bunch riding over the season profile. Riders keep a gap in time, not in distance,
 * so the bunch closes up on climbs and strings out on descents, as it does on the road.
 */

const INK = '#061638';
const JERSEYS = ['#ffffff', '#e8112d', '#ffd500', '#061638', '#ffffff', '#ff7a1a', '#0b7a4b'];
const SKIN = ['#8a5a3c', '#c98f6b', '#e6b795', '#5f3b28', '#d8a37f'];

type Rider = { gap: number; lane: number; jersey: string; skin: string; phase: number; helmet: string };

function bunch(size: number): Rider[] {
  // Fixed pseudo-random numbers: the same riders on every visit.
  let seed = 19;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const rider = (gap: number, lane: number): Rider => ({
    gap, lane, phase: random() * Math.PI * 2, jersey: JERSEYS[Math.floor(random() * JERSEYS.length)]!,
    skin: SKIN[Math.floor(random() * SKIN.length)]!, helmet: random() > 0.5 ? '#ffffff' : INK,
  });
  const breakaway = [rider(0, 0), rider(0.75, 1), rider(1.4, 0)];
  const field = Array.from({ length: size }, (_, i) => rider(6.5 + i * 0.36 + random() * 0.24, i % 3));
  return [...breakaway, ...field].sort((a, b) => b.lane - a.lane || b.gap - a.gap);
}

type Point = [number, number];
/** Knee position for a hip and a foot, always bending forwards. */
function knee([hx, hy]: Point, [fx, fy]: Point, length: number): Point {
  const dx = fx - hx, dy = fy - hy, d = Math.min(Math.hypot(dx, dy), length * 1.999);
  const out = Math.sqrt(length * length - (d * d) / 4);
  return [(hx + fx) / 2 + (dy / d) * out, (hy + fy) / 2 - (dx / d) * out];
}

function drawRider(c: CanvasRenderingContext2D, rider: Rider, x: number, y: number, angle: number, size: number, crank: number, tuck: number) {
  const line = (width: number, color: string, ...points: Point[]) => {
    c.beginPath(); c.lineWidth = width; c.strokeStyle = color;
    points.forEach(([px, py], i) => (i ? c.lineTo(px, py) : c.moveTo(px, py)));
    c.stroke();
  };
  c.save();
  c.translate(x, y); c.rotate(angle); c.scale(size, size);
  c.lineCap = 'round'; c.lineJoin = 'round';
  const bb: Point = [0.41, -0.27], hip: Point = [0.2, -1.0], shoulder: Point = [0.68, -1.3 + tuck * 0.14], hand: Point = [0.98, -0.88];
  const foot = (turn: number): Point => [bb[0] + Math.cos(turn) * 0.17, bb[1] + Math.sin(turn) * 0.17];
  const leg = (turn: number) => {
    const f = foot(turn), k = knee(hip, f, 0.48);
    line(0.17, INK, hip, k); line(0.11, rider.skin, k, f);
  };
  leg(crank + Math.PI);
  for (const wheel of [0, 1]) { c.beginPath(); c.lineWidth = 0.075; c.strokeStyle = INK; c.arc(wheel, -0.34, 0.32, 0, Math.PI * 2); c.stroke(); }
  line(0.065, INK, [0, -0.34], bb, [0.25, -0.88], [0, -0.34]);
  line(0.065, INK, bb, [0.88, -0.78], [0.27, -0.8]);
  line(0.065, INK, [1, -0.34], [0.86, -0.88], hand);
  leg(crank);
  line(0.3, rider.jersey, hip, shoulder);
  line(0.1, rider.skin, shoulder, [0.82, -1.04], hand);
  c.beginPath(); c.fillStyle = rider.skin; c.arc(shoulder[0] + 0.19, shoulder[1] - 0.14, 0.12, 0, Math.PI * 2); c.fill();
  c.beginPath(); c.fillStyle = rider.helmet; c.ellipse(shoulder[0] + 0.16, shoulder[1] - 0.2, 0.19, 0.115, 0.25, Math.PI, Math.PI * 2.05); c.fill();
  c.restore();
}

/** Rides the bunch over `surface()` until the returned function is called. */
export function ridePeloton(canvas: HTMLCanvasElement, surface: () => number[], still: boolean): () => void {
  const c = canvas.getContext('2d');
  if (!c) return () => {};
  let width = 0, height = 0, size = 0, riders: Rider[] = [], times: number[] = [], drawn: number[] | undefined;
  let frame = 0, last = 0, clock = 0, visible = true;
  const STEP = 3;
  const yAt = (x: number) => surfaceY(heightAt(surface(), x / width)) * height;

  const measure = () => {
    const box = canvas.getBoundingClientRect(), ratio = Math.min(2, window.devicePixelRatio || 1);
    if (!box.width) return;
    const first = !width;
    width = box.width; height = box.height;
    canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio);
    c.setTransform(ratio, 0, 0, ratio, 0, 0);
    size = Math.min(18, Math.max(11.5, width * 0.0125));
    riders = bunch(width < 700 ? 10 : 24);
    drawn = undefined;
    // Start with the race already on the road.
    if (first) { pace(); clock = (times.at(-1) ?? 0) * (still ? 0.62 : 0.2); }
  };
  /** Time to reach every point of the road: slow uphill, fast downhill. */
  const pace = () => {
    if (drawn === surface()) return;
    drawn = surface(); times = [0];
    const cruise = 26 + width * 0.012;
    for (let x = -60; x < width + 60; x += STEP) {
      const slope = (yAt(Math.min(width, x + STEP)) - yAt(Math.max(0, x))) / STEP;
      const speed = cruise * Math.min(2, Math.max(0.62, 1 + slope * 1.1));
      times.push(times.at(-1)! + STEP / speed);
    }
  };
  const placeAt = (time: number) => {
    let low = 0, high = times.length - 1;
    while (low < high) { const mid = (low + high) >> 1; if (times[mid]! < time) low = mid + 1; else high = mid; }
    const before = times[low - 1] ?? 0, span = (times[low] ?? 0) - before;
    return -60 + (low - 1 + (span ? (time - before) / span : 0)) * STEP;
  };
  const draw = () => {
    c.clearRect(0, 0, width, height);
    const total = times.at(-1)!, lap = total + 18;
    for (const rider of riders) {
      const time = (clock % lap) - rider.gap;
      if (time <= 0 || time >= total) continue;
      const x = placeAt(time), back = yAt(x), front = yAt(x + size);
      const slope = (front - back) / size, coasting = slope > 0.3;
      const turn = coasting ? 0.15 : clock * (slope < -0.25 ? 6.5 : 9) + rider.phase;
      drawRider(c, rider, x, back - rider.lane * 2.4 + 1.5, Math.atan2(front - back, size), size, turn, coasting ? 1 : 0);
    }
  };
  const tick = (now: number) => {
    frame = 0;
    clock += Math.min(0.05, (now - last) / 1000); last = now;
    if (width) { pace(); draw(); }
    if (visible && !still) frame = requestAnimationFrame(tick);
  };
  const start = () => { if (!frame) { last = performance.now(); frame = requestAnimationFrame(tick); } };

  measure();
  const resize = new ResizeObserver(() => { measure(); start(); });
  resize.observe(canvas);
  const seen = new IntersectionObserver(([entry]) => { visible = !!entry?.isIntersecting; if (visible) start(); });
  seen.observe(canvas);
  start();
  return () => { cancelAnimationFrame(frame); resize.disconnect(); seen.disconnect(); };
}
