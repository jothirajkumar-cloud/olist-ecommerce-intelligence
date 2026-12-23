import {MetricsHelp} from '../MetricsHelp'
import { useState, useRef, type KeyboardEvent } from 'react';
import { codes,states, type StateCode } from './brazil';
import type { Currency } from '../money';
import { atlasFormatter, percent, metrics, labels, type Metric, type Ranked } from './data';
import { Icon } from './Symbols';

export type View = { currency:Currency; enabled:Metric[]; metric:Metric; ordered:Ranked[]; selected:Ranked; select:(code:StateCode)=>void; };
export function Locator({code}:{code:StateCode}) {
  const [x,y] = states[code].center;
  return <svg className="sa-locator" viewBox="-20 -20 655 680" aria-hidden="true">
    {codes.map(s=><path key={s} d={states[s].path} fill={code===s?'var(--sa-ink)':'#fff'} opacity={code===s?1:.73} stroke="var(--sa-sky)" strokeWidth="3"/>)}
    <circle cx={x} cy={y} r={35} fill="var(--sa-ink)" opacity=".18"/>
    <circle cx={x} cy={y} r={18} fill="var(--sa-deep)" stroke="#fff" strokeWidth={8}/>
  </svg>;
}

export function MapView({view,changeMetric,goList}:{view:View;changeMetric:(m:Metric)=>void;goList:()=>void}){
  const {ordered,selected,select,metric} = view;
  const format = atlasFormatter(view.currency);
  const [over,point] = useState<StateCode|null>(null);
  const svg = useRef<SVGSVGElement>(null);
  const lookup = new Map(ordered.map(s=>[s.code,s]));
  const read = over && lookup.get(over) || selected;
  const max = ordered[0].value;
  const [x,y] = states[selected.code].center;
  const count = ordered.length;
  const choose = (s:StateCode)=>{ point(null);select(s) };
  function keys(e:KeyboardEvent<SVGPathElement>, row:Ranked) {
    if(e.key==='Enter' || e.key===' ') {e.preventDefault();choose(row.code);return}
    if(e.key==='Escape'){point(null);return}
    const delta = e.key==='ArrowRight'||e.key==='ArrowDown'?1:e.key==='ArrowLeft'||e.key==='ArrowUp'?-1:0;
    if(!delta) return;
    e.preventDefault();
    const next = ordered[(row.rank-1+count+delta)%count];
    svg.current?.querySelector<SVGPathElement>('[data-uf="'+next.code+'"]')?.focus({preventScroll:true});
  }
  const color = (v:number) => {
    const value = max ? v/max : 0;
    return value===0?'#f1f5fd':value<.01?'#dce8fa':value<.05?'#adc9f7':value<.1?'#74a8f6':value<.25?'#3875dd':'#14429c';
  };
  return <section className="sa-map-section" data-screen="map" tabIndex={-1} aria-label="Sales map">
    <div className="sa-wide">
      <div className="sa-headline"><h2>Sales by state</h2>
        <div className="sa-toggle" role="group" aria-label="Map metric">{metrics.map(m=>
          <button key={m} type="button" disabled={!view.enabled.includes(m)} aria-pressed={m===metric}
            onClick={()=>{point(null);changeMetric(m)}}>{labels[m]}</button>)}</div>
      </div>
      <div className="sa-map-grid">
        <div className="sa-geography">
          <svg ref={svg} className="sa-map" viewBox="-12 -12 637 669" role="group" aria-label="Brazil. Use arrow keys to preview states and Enter to select.">
            {codes.map(s=>{
              const row = lookup.get(s), chosen = read.code === s;
              return <path d={states[s].path} data-uf={s} key={s}
                role={row?'button':undefined} aria-pressed={row?selected.code===s:undefined}
                aria-label={states[s].name+' — '+(row?format(row.value,metric):'No data')}
                fill={row?color(row.value):'#d9dde1'}
                stroke="#fafcff" strokeWidth="1.7" strokeLinejoin="round"
                className={(row?'sa-state':'')+(chosen?' sa-over':'')}
                tabIndex={s===selected.code?0:-1}
                onPointerEnter={e=>{if(row&&e.pointerType==='mouse')point(s)}}
                onPointerLeave={e=>{if(e.pointerType==='mouse')point(null)}}
                onClick={()=>{if(row)choose(s)}} onBlur={()=>point(null)}
                onFocus={()=>{if(row)point(s)}} onKeyDown={e=>{if(row)keys(e,row)}}/>;
            })}
            <g pointerEvents="none" aria-hidden="true">
              <path d={states[read.code].path} stroke="#101f3a" strokeWidth="3" fill="none" strokeLinejoin="round"/>
              {codes.map(s=>{
                const [cx,cy]=states[s].center;
                const row=lookup.get(s);
                if(!row||s===selected.code||['DF','SE','AL','RN','PB','RJ','ES'].includes(s)) return null;
                return <text key={s} x={cx} y={cy+5} fontSize={14} fontWeight={720} textAnchor="middle" fill={max&&row.value/max>=.1?'white':'#1d3151'}>{s}</text>;
              })}
              <circle cx={x} cy={y} r={20} fill="#0b1c42" opacity=".14"/>
              <circle className="sa-landing" cx={x} cy={y} r="9.5" stroke="white" strokeWidth="4" fill="#0b1937"/>
            </g>
          </svg>
          <div className="sa-legend"><span>0</span><i/><span>1%</span><i/><span>5%</span><i/><span>10%</span><i/><span>25%+</span><i/></div>
          <p>Colour shows the share of the leading state’s {labels[metric].toLowerCase()}. Grey means no data.</p>
        </div>
        <div className="sa-inspector">
          <div className="sa-row sa-region"><div><span className="sa-location">{states[read.code].region}</span></div><span>{read.rank} of {count} by {labels[metric].toLowerCase()}</span></div>
          <h3>{states[read.code].name}</h3>
          <div className="sa-exact">{format(read.value,metric)}</div>
          <p>{read.share!=null?percent(read.share)+' of reported '+labels[metric].toLowerCase():labels[metric]+' in this state'}</p>
          <div className="sa-others">
            {metrics.filter(m=>m!==metric).map(m=><div key={m}><span>{labels[m]}</span><strong title={format(read[m],m)}>{format(read[m],m,true)}</strong></div>)}
          </div>
          <div className="sa-row sa-leaders"><h4>Leading states</h4><button type="button" onClick={goList}>All rankings <Icon name="down"/></button></div>
          <div className="sa-race">
            {ordered.slice(0,5).map(row=><button type="button" key={row.code} aria-pressed={row.code===selected.code} onClick={()=>choose(row.code)}>
              <span>{row.code}</span>
              <i><b style={{width:(max?row.value*100/max:0)+'%'}}/></i>
              <span title={format(row.value,metric)}>{format(row.value,metric,true)}</span>
            </button>)}
          </div>
          <MetricsHelp currency={view.currency}/>
        </div>
      </div>
    </div>
  </section>;
}
