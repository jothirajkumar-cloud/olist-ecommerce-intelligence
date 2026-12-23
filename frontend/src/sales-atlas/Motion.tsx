import { useEffect, useRef, type RefObject, memo } from 'react';

/** Move the parcel from its natural layout position into the selected map point.
 * Uses document or dialog scrolling as-is, without wheel interception or timers.
 */
export function useFlight(host: RefObject<HTMLElement|null>, destination:string) {
  useEffect(()=>{
    const el = host.current;
    const deck = el?.querySelector<HTMLElement>('.sa-deck');
    const anchor = el?.querySelector<HTMLElement>('.sa-anchor');
    const pin = el?.querySelector<SVGCircleElement>('.sa-landing');
    if(!el || !deck || !anchor || !pin) return;
    const motion = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    let raf = 0;
    let previous = -1;
    const measure = () => {
      raf = 0;
      const header = el.querySelector('header')?.getBoundingClientRect();
      const box = deck.getBoundingClientRect();
      const distance = Math.max(box.height,1);
      const p = motion?.matches ? 0 : Math.min(1,Math.max(0,((header?.bottom ?? 0)-box.top)/distance));
      if (previous === p && (p === 0 || p === 1)) return;
      previous = p;
      const begin = anchor.getBoundingClientRect();
      const target = pin.getBoundingClientRect();
      const midX = target.left+target.width*.5 - begin.left-begin.width*.5;
      const midY = target.top+target.height*.5 - begin.top-begin.height*.5;
      const t = p*p*(3-2*p);
      const arc = Math.sin(t*Math.PI);
      const values = {
        dx: (midX*t+box.width*.09*arc)+'px',
        dy: (midY*t-arc*box.height*.06)+'px',
        scale: String(1-t*.97),
        roll: (-9+arc*25)+'deg',
        yaw: (-30-358*t)+'deg',
        tilt: (-21-arc*17)+'deg',
        fade: String(1-Math.min(1,Math.max(0,(p-.82)/.16))),
        shadow: String(1-Math.min(1,p*3))
      };
      for(const [k,v] of Object.entries(values)) anchor.style.setProperty('--sa-'+k,v);
      anchor.style.pointerEvents=p>.20?'none':'';
    };
    const schedule = () => { if(!raf) raf = requestAnimationFrame(measure) };
    measure();
    window.addEventListener('scroll',schedule,{capture:true,passive:true});
    window.addEventListener('resize',schedule);
    motion?.addEventListener?.('change',schedule);
    const observer = typeof ResizeObserver==='function' ? new ResizeObserver(schedule) : null;
    observer?.observe(el);
    return ()=>{
      if(raf) cancelAnimationFrame(raf);
      observer?.disconnect();
      window.removeEventListener('scroll',schedule,true);
      window.removeEventListener('resize',schedule);
      motion?.removeEventListener?.('change',schedule);
    };
  },[host,destination]);
}

// Seeded, static sky texture. Only drawn on mount, never in the scroll handler.
export const Sky = memo(function Sky(){
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(()=>{
    const c = ref.current;
    if(!c || typeof CanvasRenderingContext2D==='undefined') return;
    const ctx = c.getContext('2d');
    if(!ctx) return;
    const w = c.width, h = c.height, frame = ctx.createImageData(w,h);
    let seed = 1203;
    const random = () => ((seed=(Math.imul(1664525,seed)+1013904223)>>>0)/4294967296);
    const grid = Float32Array.from({length:256*256},random);
    const at = (u:number,v:number) => grid[(u&255)+((v&255)<<8)];
    function noise(x:number,y:number){
      const i = Math.floor(x),j=Math.floor(y),a=x-i,b=y-j,u=a*a*(3-2*a),v=b*b*(3-2*b);
      return (1-v)*((1-u)*at(i,j)+u*at(i+1,j)) + v*((1-u)*at(i,j+1)+u*at(i+1,j+1));
    }
    function cloud(x:number,y:number){
      let sum=0;
      for(let i=0,amp=.56;i<6;i++,amp*=.53){
        sum+=noise(x,y)*amp;
        const temp=x; x=1.62*x-1.23*y; y=1.23*temp+1.62*y;
      }
      return sum;
    }
    for(let y=0;y<h;y++) for(let x=0;x<w;x++) {
      const u = x/w, v = y/h;
      const pile = cloud(5.5*u+12.4,v*2.9+13.6);
      const bank = Math.max(0,Math.min(1,(pile+.8*v+.18*Math.abs(u-.5)-.985)*7));
      const wisps = Math.max(0,cloud(4*u,v*14)-.62);
      const a=(y*w+x)*4;
      const depth = (1-bank)*32 + 18*v*(pile+.08);
      frame.data[a]=255-depth;
      frame.data[a+1]=255-depth*.63;
      frame.data[a+2]=255-depth*.18;
      frame.data[a+3]=Math.min(255,bank*208+wisps*155+random()*10);
    }
    ctx.putImageData(frame,0,0);
  },[]);
  return <canvas ref={ref} width="880" height="500" className="sa-clouds" aria-hidden="true"/>;
});
