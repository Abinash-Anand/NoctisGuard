/** Local visual-prototype geometry only; not the backend safety engine. */
export type Point = { x: number; y: number };
export type Blocker = { id: string; x: number; y: number; w: number; h: number };
export const PERSON_RADIUS = 14;
export const WALLS: Blocker[] = [
  { id: 'north wall', x: 31, y: 26, w: 728, h: 8 },
  { id: 'west wall', x: 31, y: 26, w: 8, h: 438 },
  { id: 'east wall', x: 751, y: 26, w: 8, h: 438 },
  { id: 'south wall', x: 31, y: 456, w: 728, h: 8 },
  // Gaps are the visible open doors. Door swing arcs are decoration, not closed doors.
  { id: 'bedroom upper partition', x: 282, y: 30, w: 8, h: 153 },
  { id: 'bedroom lower partition', x: 282, y: 234, w: 8, h: 32 },
  { id: 'bedroom south partition', x: 31, y: 258, w: 259, h: 8 },
  { id: 'bathroom upper partition', x: 199, y: 266, w: 8, h: 99 },
  { id: 'bathroom lower partition', x: 199, y: 412, w: 8, h: 48 },
  { id: 'stairs upper partition', x: 591, y: 30, w: 8, h: 178 },
  { id: 'stairs lower partition', x: 591, y: 251, w: 8, h: 57 },
  { id: 'kitchen partition', x: 591, y: 358, w: 8, h: 102 },
  { id: 'kitchen north partition', x: 591, y: 266, w: 163, h: 8 },
];
const FURNITURE: Blocker[] = [
  { id: 'bed', x: 112, y: 53, w: 111, h: 156 },
  { id: 'left nightstand', x: 80, y: 63, w: 27, h: 31 },
  { id: 'right nightstand', x: 229, y: 63, w: 27, h: 31 },
  { id: 'wardrobe', x: 50, y: 130, w: 19, h: 79 },
  { id: 'sofa', x: 335, y: 53, w: 200, h: 60 },
  { id: 'coffee table', x: 396, y: 133, w: 104, h: 61 },
  { id: 'TV console', x: 555, y: 135, w: 22, h: 85 },
  { id: 'bathtub', x: 50, y: 284, w: 55, h: 109 },
  { id: 'bathroom sink', x: 139, y: 283, w: 49, h: 40 },
  { id: 'toilet', x: 109, y: 366, w: 34, h: 55 },
  { id: 'kitchen north counter', x: 612, y: 287, w: 128, h: 34 },
  { id: 'kitchen east counter', x: 707, y: 288, w: 34, h: 115 },
  { id: 'refrigerator', x: 610, y: 402, w: 35, h: 43 },
  { id: 'dining table', x: 414, y: 332, w: 111, h: 73 },
  ...[435, 491].flatMap(x => [319, 401].map(y => ({ id: `dining chair ${x}-${y}`, x, y, w: 26, h: 19 }))),
  ...[{x:65,y:53},{x:566,y:52},{x:247,y:417},{x:740,y:435}].map(p=>({id:`plant ${p.x}`,x:p.x-14,y:p.y-14,w:28,h:28})),
];
const house = [...WALLS, ...FURNITURE,
  {id:'stairs left rail',x:639,y:53,w:4,h:155},
  {id:'stairs right rail',x:719,y:53,w:4,h:155},
  {id:'stairs end rail',x:639,y:204,w:84,h:4},
];
const flat = [...WALLS, ...FURNITURE,
  {id:'balcony table',x:649,y:92,w:54,h:54},
  {id:'balcony plant north',x:710,y:52,w:28,h:28},
  {id:'balcony plant south',x:617,y:171,w:28,h:28},
  {id:'balcony north railing',x:610,y:45,w:132,h:6},
  {id:'balcony east railing',x:736,y:45,w:6,h:167},
];
export const blockersFor = (layout: string) => layout === 'flat' ? flat : house;
function expanded(b: Blocker) { return {left:b.x-PERSON_RADIUS,right:b.x+b.w+PERSON_RADIUS,top:b.y-PERSON_RADIUS,bottom:b.y+b.h+PERSON_RADIUS}; }
export function isWalkable(p: Point, layout: string): boolean {
  if (!Number.isFinite(p.x)||!Number.isFinite(p.y)||p.x<53||p.x>737||p.y<48||p.y>442) return false;
  return !blockersFor(layout).some(b=>{const r=expanded(b);return p.x>r.left&&p.x<r.right&&p.y>r.top&&p.y<r.bottom});
}
// Swept point against an expanded rectangle: checks the entire motion segment, so
// large pointer jumps and high replay speeds cannot tunnel through a thin wall.
function hit(start: Point, delta: Point, b: Blocker) {
  const r=expanded(b); let entry=-Infinity,exit=Infinity,normal:Point={x:0,y:0};
  for (const axis of ['x','y'] as const) {
    const low=axis==='x'?r.left:r.top, high=axis==='x'?r.right:r.bottom;
    if (Math.abs(delta[axis])<1e-10) { if(start[axis]<=low||start[axis]>=high)return null; continue; }
    const a=(low-start[axis])/delta[axis],c=(high-start[axis])/delta[axis];
    const near=Math.min(a,c),far=Math.max(a,c);
    if(near>entry){entry=near;normal=axis==='x'?{x:delta.x>0?-1:1,y:0}:{x:0,y:delta.y>0?-1:1}}
    exit=Math.min(exit,far);
  }
  if(entry>exit||entry<0||entry>1||exit<=0)return null;
  return {time:entry,normal};
}
export function movePerson(from: Point, target: Point, layout: string): Point {
  if(!Number.isFinite(target.x)||!Number.isFinite(target.y))return from;
  // Invalid old hot-reload positions do not get teleported through obstacles.
  if(!isWalkable(from,layout))return from;
  let p={...from},delta={x:target.x-from.x,y:target.y-from.y};
  for(let contact=0;contact<3;contact++){
    let first:ReturnType<typeof hit>=null;
    for(const b of blockersFor(layout)){const h=hit(p,delta,b);if(h&&(!first||h.time<first.time))first=h}
    if(!first){p={x:p.x+delta.x,y:p.y+delta.y};break}
    const t=Math.max(0,first.time-0.00001/Math.max(1,Math.hypot(delta.x,delta.y)));
    p={x:p.x+delta.x*t,y:p.y+delta.y*t};
    delta={x:delta.x*(1-first.time),y:delta.y*(1-first.time)};
    // Keep movement parallel to the surface, for smooth sliding around furniture.
    if(first.normal.x)delta.x=0; if(first.normal.y)delta.y=0;
    if(Math.hypot(delta.x,delta.y)<1e-8)break;
  }
  return isWalkable(p,layout)?p:from;
}
export const DEMO_ROUTE:Point[]=[{x:169,y:240},{x:250,y:240},{x:260,y:210},{x:320,y:210},{x:340,y:280},{x:490,y:280},{x:550,y:280},{x:550,y:236},{x:625,y:236}];
const lengths=DEMO_ROUTE.slice(1).map((p,i)=>Math.hypot(p.x-DEMO_ROUTE[i].x,p.y-DEMO_ROUTE[i].y));
const routeLength=lengths.reduce((a,b)=>a+b,0);
export function demoPosition(t:number,scenario:string,layout='house'):Point{
  const p=Math.max(0,Math.min(1,t));
  const turn=layout==='flat'?.74:.67;
  let remaining=(scenario==='redirect'?(p<=.55?p/.55*turn:(1-p)/.45*turn):p)*routeLength;
  for(let i=0;i<lengths.length;i++){if(remaining<=lengths[i]){const f=remaining/lengths[i];return{x:DEMO_ROUTE[i].x+(DEMO_ROUTE[i+1].x-DEMO_ROUTE[i].x)*f,y:DEMO_ROUTE[i].y+(DEMO_ROUTE[i+1].y-DEMO_ROUTE[i].y)*f}}remaining-=lengths[i]}
  return {...DEMO_ROUTE[DEMO_ROUTE.length-1]};
}

// A cached walkable grid supplies the illustrative return path. It uses the same
// footprint and obstacles as movement, keeping the light out of walls/tables.
const routes=new Map<string,Map<string,Point|null>>();
const key=(p:Point)=>`${p.x},${p.y}`;
export function returnPath(from:Point,layout:string):Point[]{
  let next=routes.get(layout);
  if(!next){
    next=new Map(); const origin={x:170,y:240};next.set(key(origin),null);const queue=[origin];
    for(let i=0;i<queue.length;i++)for(const d of [{x:5,y:0},{x:-5,y:0},{x:0,y:5},{x:0,y:-5}]){
      const p={x:queue[i].x+d.x,y:queue[i].y+d.y};
      if(!next.has(key(p))&&isWalkable(p,layout)){next.set(key(p),queue[i]);queue.push(p)}
    }
    routes.set(layout,next);
  }
  const candidates:Point[]=[];
  for(let x=Math.round(from.x/5)*5-10;x<=Math.round(from.x/5)*5+10;x+=5)
    for(let y=Math.round(from.y/5)*5-10;y<=Math.round(from.y/5)*5+10;y+=5){const p={x,y};if(next.has(key(p)))candidates.push(p)}
  candidates.sort((a,b)=>Math.hypot(a.x-from.x,a.y-from.y)-Math.hypot(b.x-from.x,b.y-from.y));
  const near=candidates.find(p=>{const reached=movePerson(from,p,layout);return Math.hypot(reached.x-p.x,reached.y-p.y)<.001});
  if(!near)return [];
  const result:Point[]=[from];let p:Point|null=near;
  while(p&&result.length<3000){result.push(p);p=next.get(key(p))??null}
  return result.filter((p,i)=>i===0||i===result.length-1||!((result[i-1].x===p.x&&p.x===result[i+1].x)||(result[i-1].y===p.y&&p.y===result[i+1].y)));
}
