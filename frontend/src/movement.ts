import layouts from "../../contracts/layouts.json";
export type Point = { x: number; y: number };
export type Blocker = {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
};
export const PERSON_RADIUS = layouts[0].avatarRadiusM * 60;
const pixel = (b: Blocker): Blocker => ({
  ...b,
  x: 35 + b.x * 60,
  y: 30 + b.y * 60,
  w: b.w * 60,
  h: b.h * 60,
});
export const WALLS = layouts[0].solids
  .filter((b) => b.kind === "wall")
  .map(pixel);
export const blockersFor = (layout: string) =>
  (layouts.find((l) => l.id === layout) || layouts[0]).solids.map(pixel);
function expanded(b: Blocker) {
  return {
    left: b.x - PERSON_RADIUS,
    right: b.x + b.w + PERSON_RADIUS,
    top: b.y - PERSON_RADIUS,
    bottom: b.y + b.h + PERSON_RADIUS,
  };
}
export function isWalkable(p: Point, layout: string): boolean {
  if (
    !Number.isFinite(p.x) ||
    !Number.isFinite(p.y) ||
    p.x < 53 ||
    p.x > 737 ||
    p.y < 48 ||
    p.y > 442
  )
    return false;
  return !blockersFor(layout).some((b) => {
    const r = expanded(b);
    return p.x > r.left && p.x < r.right && p.y > r.top && p.y < r.bottom;
  });
}
// Swept point against an expanded rectangle: checks the entire motion segment, so
// large pointer jumps and high replay speeds cannot tunnel through a thin wall.
function hit(start: Point, delta: Point, b: Blocker) {
  const r = expanded(b);
  let entry = -Infinity,
    exit = Infinity,
    normal: Point = { x: 0, y: 0 };
  for (const axis of ["x", "y"] as const) {
    const low = axis === "x" ? r.left : r.top,
      high = axis === "x" ? r.right : r.bottom;
    if (Math.abs(delta[axis]) < 1e-10) {
      if (start[axis] <= low || start[axis] >= high) return null;
      continue;
    }
    const a = (low - start[axis]) / delta[axis],
      c = (high - start[axis]) / delta[axis];
    const near = Math.min(a, c),
      far = Math.max(a, c);
    if (near > entry) {
      entry = near;
      normal =
        axis === "x"
          ? { x: delta.x > 0 ? -1 : 1, y: 0 }
          : { x: 0, y: delta.y > 0 ? -1 : 1 };
    }
    exit = Math.min(exit, far);
  }
  if (entry > exit || entry < 0 || entry > 1 || exit <= 0) return null;
  return { time: entry, normal };
}
export function movePerson(from: Point, target: Point, layout: string): Point {
  if (!Number.isFinite(target.x) || !Number.isFinite(target.y)) return from;
  // Invalid old hot-reload positions do not get teleported through obstacles.
  if (!isWalkable(from, layout)) return from;
  let p = { ...from },
    delta = { x: target.x - from.x, y: target.y - from.y };
  for (let contact = 0; contact < 3; contact++) {
    let first: ReturnType<typeof hit> = null;
    for (const b of blockersFor(layout)) {
      const h = hit(p, delta, b);
      if (h && (!first || h.time < first.time)) first = h;
    }
    if (!first) {
      p = { x: p.x + delta.x, y: p.y + delta.y };
      break;
    }
    const t = Math.max(
      0,
      first.time - 0.00001 / Math.max(1, Math.hypot(delta.x, delta.y)),
    );
    p = { x: p.x + delta.x * t, y: p.y + delta.y * t };
    delta = { x: delta.x * (1 - first.time), y: delta.y * (1 - first.time) };
    // Keep movement parallel to the surface, for smooth sliding around furniture.
    if (first.normal.x) delta.x = 0;
    if (first.normal.y) delta.y = 0;
    if (Math.hypot(delta.x, delta.y) < 1e-8) break;
  }
  return isWalkable(p, layout) ? p : from;
}
// A cached walkable grid supplies the illustrative return path. It uses the same
// footprint and obstacles as movement, keeping the light out of walls/tables.
const routes = new Map<string, Map<string, Point | null>>();
const key = (p: Point) => `${p.x},${p.y}`;
export function returnPath(from: Point, layout: string): Point[] {
  let next = routes.get(layout);
  if (!next) {
    next = new Map();
    const origin = { x: 170, y: 240 };
    next.set(key(origin), null);
    const queue = [origin];
    for (let i = 0; i < queue.length; i++)
      for (const d of [
        { x: 5, y: 0 },
        { x: -5, y: 0 },
        { x: 0, y: 5 },
        { x: 0, y: -5 },
      ]) {
        const p = { x: queue[i].x + d.x, y: queue[i].y + d.y };
        if (!next.has(key(p)) && isWalkable(p, layout)) {
          next.set(key(p), queue[i]);
          queue.push(p);
        }
      }
    routes.set(layout, next);
  }
  const candidates: Point[] = [];
  for (
    let x = Math.round(from.x / 5) * 5 - 10;
    x <= Math.round(from.x / 5) * 5 + 10;
    x += 5
  )
    for (
      let y = Math.round(from.y / 5) * 5 - 10;
      y <= Math.round(from.y / 5) * 5 + 10;
      y += 5
    ) {
      const p = { x, y };
      if (next.has(key(p))) candidates.push(p);
    }
  candidates.sort(
    (a, b) =>
      Math.hypot(a.x - from.x, a.y - from.y) -
      Math.hypot(b.x - from.x, b.y - from.y),
  );
  const near = candidates.find((p) => {
    const reached = movePerson(from, p, layout);
    return Math.hypot(reached.x - p.x, reached.y - p.y) < 0.001;
  });
  if (!near) return [];
  const result: Point[] = [from];
  let p: Point | null = near;
  while (p && result.length < 3000) {
    result.push(p);
    p = next.get(key(p)) ?? null;
  }
  return result.filter(
    (p, i) =>
      i === 0 ||
      i === result.length - 1 ||
      !(
        (result[i - 1].x === p.x && p.x === result[i + 1].x) ||
        (result[i - 1].y === p.y && p.y === result[i + 1].y)
      ),
  );
}
