import { memo, useRef, useState, type CSSProperties, type PointerEvent, type KeyboardEvent } from 'react';
import type { StateCode } from './brazil';
import { states } from './brazil';

const inks: Record<string,[string,string,string]> = {
  ocean: ['#174ddd','#062b9e','#aacefb'],
  vermilion: ['#e55026','#b62e0b','#ffbe93'],
  pine: ['#00856c','#00554d','#8edbd0'],
  iris: ['#7952c7','#442693','#d6c5ff'],
  honey: ['#bd6610','#934206','#fbd88c'],
  reef: ['#137782','#054658','#aadce1'],
  berry: ['#c43b62','#8e1536','#ffbed2']
};
const shades:Record<StateCode,string> = {
  SP:'ocean',RJ:'vermilion',MG:'pine',RS:'iris',PR:'honey',SC:'reef',BA:'berry',
  DF:'ocean',ES:'pine',GO:'honey',PE:'iris',CE:'vermilion',PA:'ocean',MT:'berry',
  MA:'reef',MS:'honey',PB:'iris',PI:'vermilion',RN:'pine',AL:'berry',SE:'ocean',
  TO:'honey',RO:'iris',AM:'pine',AC:'berry',AP:'reef',RR:'vermilion'
};

export function shade(code:StateCode) {
  const [base,dark,sky] = inks[shades[code]];
  return { '--sa-ink':base,'--sa-deep':dark,'--sa-sky':sky } as CSSProperties;
}

export function Logo({className}: {className?:string}) {
  return <svg className={className} fill="currentColor" viewBox="0 0 40 42" aria-hidden="true">
    <path d="M1 11.4 19.8.8 38.6 11.4 20 22zM1 15.3 18.2 25v16.5L1 31.7zm37.6 0L21.8 25v6.5l16.8-9.6zm0 10.3-16.8 9.6v6.3l16.8-9.8z"/>
  </svg>;
}

function Barcode({x,y,w,h}:{x:number;y:number;w:number;h:number}) {
  return <svg x={x} y={y} width={w} height={h} viewBox="0 0 181 20" preserveAspectRatio="none">
    <path fill="currentColor" d="M0 0h2v20H0zM3 0h1.2v20H3zM6 0h3v20H6zM10 0h.6v20H10zM12 0h1.5v20H12zM16 0h1v20H16zM18 0h3.2v20H18zM22 0h1v20H22zM25 0h2v20H25zM28 0h1v20H28zM31 0h3v20H31zM36 0h2v20H36zM39 0h.7v20H39zM42 0h4v20H42zM48 0h.8v20H48zM51 0h1v20H51zM53 0h2v20H53zM58 0h4v20H58zM63 0h1v20H63zM65 0h3v20H65zM70 0h1v20H70zM72 0h3v20H72zM77 0h1v20H77zM80 0h4v20H80zM85 0h.9v20H85zM88 0h2v20H88zM92 0h4v20H92zM98 0h3v20H98zM103 0h1v20h-1zM106 0h2v20h-2zM109 0h1v20h-1zM111 0h3v20h-3zM116 0h.6v20H116zM118 0h3v20h-3zM122 0h4v20h-4zM128 0h1v20h-1zM131 0h2v20h-2zM134 0h1v20h-1zM136 0h3v20h-3zM141 0h1v20h-1zM144 0h4v20h-4zM149 0h1v20h-1zM151 0h3v20h-3zM156 0h1v20h-1zM158 0h4v20h-4zM164 0h1v20h-1zM166 0h2v20h-2zM170 0h1v20h-1zM172 0h3v20h-3zM176 0h1v20h-1zM179 0h2v20h-2z"/>
  </svg>;
}

function Label({code}:{code:StateCode}) {
  return <svg x="19" y="34" width="158" height="94" viewBox="0 0 158 94">
    <rect x=".6" y="1.4" width="157" height="92" rx="1.8" fill="#0b183b" opacity=".33"/>
    <rect x=".4" y=".4" width="157" height="92" rx="1.8" fill="#fffefa" />
    <g fill="currentColor" color="#15191f" fontFamily="Arial, sans-serif">
      <path d="M5 15H152M5 61H152M78 16V60M5 84H152M102 5V15" stroke="currentColor" strokeWidth=".7"/>
      <text x="6" y="11.2" fontSize="6.7" fontWeight="900" letterSpacing="-.25">E-Commerce</text>
      <text x="152" y="11.2" fontSize="5.6" fontWeight="800" textAnchor="end">EXPRESS</text>
      <text x="5" y="55.8" fontSize="49" fontWeight="900" letterSpacing="-3">{code}</text>
      <text x="83" y="23" fontSize="4.4" fontWeight="bold">DESTINATION</text>
      <text x="83" y="34" fontSize="7.1" fontWeight="bold">{states[code].name.slice(0,19)}</text>
      <text x="83" y="41" fontSize="5" fontWeight="bold">BRASIL</text>
      <rect x="83" y="46" width="69" height="11" rx=".5"/>
      <text x="117.5" y="53.7" fill="white" textAnchor="middle" fontSize="6" fontWeight="bold" letterSpacing="1.5">BR  /  {code}</text>
      <Barcode x={5} y={65} w={147} h={16}/>
      <text x="79" y="89.6" textAnchor="middle" fontSize="4" letterSpacing="1.6">E C • B R • {code} • 0 8 2 0 4 6</text>
    </g>
  </svg>;
}

function Side() {
  return <svg className="sa-print" viewBox="0 0 152 150" fill="white" aria-hidden="true">
    <g transform="translate(48 43) scale(1.35)"><path d="M1 11.4 19.8.8 38.6 11.4 20 22zM1 15.3 18.2 25v16.5L1 31.7zm37.6 0L21.8 25v6.5l16.8-9.6zm0 10.3-16.8 9.6v6.3l16.8-9.8z"/></g>
    <g transform="translate(9 127)">
      <path d="M1 5 4 0l3 5H5v7H3V5zm7 0 3-5 3 5h-2v7h-2V5zM0 13h15v1H0zM21 0h9l-3 3 2 1-4 3 2-3-2-1 2-2h-4q0 6 3 6.5V13h3v1h-7v-1h3V8q-4-1-4-8zm10 0q0 7-5 8l4-4-2-1zM37 7a7 7 0 0 1 14 0q-1.75-2-3.5 0-1.75-2-3.5 0-1.75-2-3.5 0Q39 5 37 7zm6.5 0h1v5a2.5 2.5 0 0 1-5 0h1a1.5 1.5 0 0 0 3 0z"/>
    </g>
    <text x="143" y="139" textAnchor="end" fontSize="6" fontWeight="700">E-Commerce</text>
  </svg>;
}

function Top({code}:{code:StateCode}) {
  return <svg className="sa-print" viewBox="0 0 200 152" color="#111d35">
    <path d="M0 76h200" stroke="rgba(0,0,0,.45)" strokeWidth="1.25"/>
    <path d="M0 77h200" stroke="rgba(255,255,255,.22)" strokeWidth=".55"/>
    <g transform="rotate(-2 70 53)"><rect x="12" y="11" width="90" height="54" rx=".8" fill="#e9eef4"/>
      <text x="15" y="21" fontWeight="900" fontSize="8">BR / {code}</text>
      <path d="M15 25h83M15 46h83M45 25v21M15 49h35M15 52h25M15 55h27M15 58h21" stroke="currentColor"/>
      <Barcode x={48} y={28} w={50} h={15}/>
      <text x="15" y="42" fontWeight="900" fontSize="17">{code}</text>
      <text x="98" y="60" textAnchor="end" fontSize="5.5" fontWeight="800">PRIORITY</text>
    </g>
    <g transform="translate(142 106) rotate(-6)"><rect width="46" height="29" rx="1" fill="#ff922f"/>
      <path fill="currentColor" d="M3 16 10 4l7 12h-5v8H8v-8zm17 0L27 4l7 12h-5v8h-4v-8z"/>
      <text fontSize="5.7" transform="translate(42 25) rotate(-90)" fontWeight="900">UP</text>
    </g>
  </svg>;
}

const Faces = memo(function Faces({code}:{code:StateCode}) {
  return <>
    <div className="sa-face sa-front">
      <div className="sa-tape sa-cut" />
      <svg className="sa-print" viewBox="0 0 200 150">
        <g transform="rotate(1 100 70)"><Label code={code}/></g>
        <text x="12" y="142" fontSize="6.5" fill="#fff" fontWeight="800" letterSpacing=".45">E-COMMERCE</text>
        <text x="187" y="142" textAnchor="end" fontSize="5" fill="#fff" fontWeight="650">BRASIL</text>
      </svg>
    </div>
    <div className="sa-face sa-back"><div className="sa-tape sa-cut"/><Side/></div>
    <div className="sa-face sa-right"><Side/></div>
    <div className="sa-face sa-left"><Side/></div>
    <div className="sa-face sa-top"><div className="sa-tape"/><Top code={code}/></div>
    <div className="sa-face sa-under"><div className="sa-tape"/></div>
  </>;
});

export function Parcel({code}:{code:StateCode}) {
  const [angle,setAngle] = useState(0);
  const [dragging,setDragging] = useState(false);
  const origin = useRef<{x:number; a:number; id:number} | null>(null);
  const start = (e:PointerEvent<HTMLDivElement>)=>{
    if (e.button !== 0 || !e.isPrimary) return;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    origin.current = {x:e.clientX,a:angle,id:e.pointerId};
    setDragging(true);
  };
  const move = (e:PointerEvent<HTMLDivElement>)=>{
    if (origin.current?.id === e.pointerId) {
      setAngle(Math.max(-180,Math.min(180,Math.round(origin.current.a+(e.clientX-origin.current.x)*.65))));
    }
  };
  const stop = ()=>{origin.current=null;setDragging(false)};
  function keys(e:KeyboardEvent<HTMLDivElement>){
    const a:Record<string,number> = { ArrowLeft:angle-15,ArrowDown:angle-15,ArrowRight:angle+15,ArrowUp:angle+15,Home:-180,End:180,Enter:0,' ':0 };
    if (!Object.hasOwnProperty.call(a,e.key)) return;
    e.preventDefault();
    setAngle(Math.max(-180,Math.min(180,a[e.key])));
  }
  return <div className="sa-model" tabIndex={0} role="slider" aria-label="Rotate the parcel. Press Enter to face forward."
      aria-valuemin={-180} aria-valuemax={180} aria-valuenow={angle} aria-valuetext={angle+' degrees'}
      onKeyDown={keys} onPointerDown={start} onPointerMove={move} onPointerUp={stop}
      onPointerCancel={stop} onLostPointerCapture={stop} onDoubleClick={()=>setAngle(0)}>
    <div className="sa-camera" aria-hidden="true">
      <div className={'sa-box'+(dragging?' sa-dragging':'')} style={{'--sa-y': angle+'deg'} as CSSProperties}>
        <Faces code={code}/>
      </div>
    </div>
  </div>;
}

export function Mini({code}:{code:StateCode}) {
  return <svg aria-hidden="true" className="sa-mini" viewBox="0 0 50 50" style={shade(code)}>
    <path d="M3 11 31 6l16 8-29 7z" fill="var(--sa-ink)"/>
    <path d="M3 11 31 6l16 8-29 7z" fill="white" opacity=".32"/>
    <path d="M3 11l15 10v24L3 34z" fill="var(--sa-deep)"/>
    <path d="M18 21l29-7v23l-29 8z" fill="var(--sa-ink)"/>
    <path d="M13 9l5-1 16 9v5l-5 1v-5z" fill="#0b124f" opacity=".47"/>
    <path d="M23 26l19-5v11l-19 5z" fill="#fff"/>
    <path d="M26 29l6-1.5M26 31l10-2.5M26 33l13-3.25" fill="none" stroke="#101831" strokeWidth="1"/>
    <path d="m8 22 5 3v5l-5-3z" fill="#fff" opacity=".95"/>
  </svg>;
}
