import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { states, type StateCode } from './brazil';
import type { Currency } from '../money';
import { csv,atlasFormatter,percent,normalize,rank,labels,metrics,shortlist,type Metric,type SalesRow } from './data';
import { Locator,MapView,type View } from './MapView';
import { Logo,Mini,Parcel,shade } from './Parcel';
import { Flag,Icon } from './Symbols';
import { Sky,useFlight } from './Motion';
import './atlas.css';

export type { SalesRow, Metric } from './data';
export type { StateCode } from './brazil';
export type AtlasProps = {
  rows:readonly SalesRow[];
  period:string;
  initialState?:StateCode;
  initialMetric?:Metric;
  sample?:boolean;
  onClose?:()=>void;
  filterLabel?:string;
  accountControl?:ReactNode;
  currency?:Currency;
  footerCredit?:ReactNode;
  editState?:(code?:StateCode)=>ReactNode;
};

type Screen = 'spotlight'|'map'|'rankings';

function Rankings({view,changeMetric,go,footerCredit}:{view:View;footerCredit?:ReactNode;changeMetric:(m:Metric)=>void;go:(target:Screen)=>void}){
  const {metric,ordered,select,selected} = view;
  const format = atlasFormatter(view.currency);
  const download = () => {
    const link = document.createElement('a');
    link.href=URL.createObjectURL(new Blob(['\uFEFF',csv(ordered,view.currency)],{type:'text/csv;charset=utf-8'}));
    link.download='state-sales-by-'+metric+'.csv';
    link.click();
    const href=link.href;
    setTimeout(()=>URL.revokeObjectURL(href),3000);
  };
  return <section className="sa-ranking" data-screen="rankings" tabIndex={-1} aria-label="State rankings">
    <div className="sa-wide">
      <div className="sa-headline"><h2>State rankings</h2>
        <button type="button" className="sa-export" onClick={download}><Icon name="export"/> Export CSV</button>
      </div>
      <p>Showing {ordered.length===1?'one state':ordered.length+' states'} with {labels[metric].toLowerCase()} data. Select a state to locate it on the map.</p>
      <div className="sa-table-wrap" tabIndex={0} role="region" aria-label="State comparisons">
        <table><thead><tr><th>#</th><th>State</th><th>Region</th>
          {metrics.map(m=><th key={m} aria-sort={metric===m?'descending':'none'}>
            <button type="button" disabled={!view.enabled.includes(m)} onClick={()=>changeMetric(m)}>
              {labels[m]}{metric===m&&<Icon name="down"/>}
            </button>
          </th>)}
        </tr></thead><tbody>{ordered.map(s=><tr key={s.code} className={selected.code===s.code?'sa-picked':''}>
          <td>{s.rank}</td><td><button type="button" onClick={()=>{select(s.code);go('map')}}>
            <span>{s.code}</span>{states[s.code].name}
          </button></td><td>{states[s.code].region}</td>
          {metrics.map(m=><td key={m}>{format(s[m],m)}</td>)}
        </tr>)}</tbody></table>
      </div>
      <footer className="sa-row"><span>Map by <a href="https://mapsvg.com/maps/brazil" target="_blank" rel="noreferrer">MapSVG</a> and <a href="https://github.com/VictorCazanave/svg-maps/tree/master/packages/brazil" target="_blank" rel="noreferrer">Victor Cazanave</a>, adapted under <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a>.</span>
        {footerCredit}
        <button type="button" onClick={()=>go('spotlight')}>Back to top <Icon name="up"/></button></footer>
    </div>
  </section>;
}

function Spotlight({view,go,scope}:{view:View;go:(target:Screen)=>void;scope?:string}){
  const { selected:r,ordered,metric,select } = view;
  const format = atlasFormatter(view.currency);
  const code = r.code, location = states[code], name = location.name, index = r.rank-1;
  const step = (d:number) => select(ordered[(index+d+ordered.length)%ordered.length].code);
  const small = name.length>13?' is-long':name.length>9||(!name.includes(' ')&&name.length>=8)?' is-medium':'';
  const top = r.share===null?labels[metric]:'of reported '+labels[metric].toLowerCase();
  return <section className="sa-deck" aria-label="State spotlight" data-screen="spotlight" tabIndex={-1}>
    <div className="sa-sky"><Sky/>
      <svg viewBox="0 0 1440 740" className="sa-route" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <path d="M-60 579C449 806 742 52 1103 150S1488 497 1660 258" stroke="var(--sa-deep)" opacity=".46" fill="none" strokeWidth="1.35" strokeDasharray="6 8"/>
        <path d="M-16 0l11-2 8-16h4L4-2l12 .3q6 .5 6 2t-6 2L4 3 7 19H3l-8-16-11-1-4 5h-2l2-7-2-7h2z" fill="var(--sa-deep)" transform="translate(1085 146) rotate(14) scale(.8)"/>
      </svg>
    </div>
    <div className="sa-stage">
      <div className="sa-copy" key={code} aria-live="polite" aria-atomic="true">
        <div className="sa-country"><Flag/> Brazil<span>/</span>{location.region}</div>
        {scope&&scope!=='Region / '+location.region&&<p className="sa-scope">{scope}</p>}
        <h2 className={'sa-title'+small}>{name}</h2>
        <div className="sa-result">
          <strong title={format(r.value,metric)}>{format(r.value,metric,true)}</strong>
          <span>{r.share!==null&&<b>{percent(r.share)} </b>}{top}</span>
        </div>
      </div>
      <div className="sa-anchor">
        <div className="sa-cast"/>
        <div className="sa-fly"><div className="sa-enter" key={code}><Parcel code={code}/></div></div>
        <div className="sa-hint"><Icon name="rotate"/> Drag to rotate</div>
      </div>
      <div className="sa-glance">
        <button type="button" className="sa-locate" onClick={()=>go('map')} aria-label={'View '+name+' on the map'}><Locator code={code}/></button>
        <div className="sa-quick">{metrics.filter(m=>m!==metric).map(m=>
          <div key={m}><span>{labels[m]}</span><strong title={format(r[m],m)}>{format(r[m],m,true)}</strong></div>)}</div>
      </div>
    </div>
    <div className="sa-tray">
      <div className="sa-step">
        <button type="button" disabled={ordered.length<2} aria-label="Previous state" onClick={()=>step(-1)}><Icon name="left"/></button>
        <button type="button" disabled={ordered.length<2} aria-label="Next state" onClick={()=>step(1)}><Icon name="right"/></button>
        <span aria-label={'State '+r.rank+' of '+ordered.length}><b>{String(r.rank).padStart(2,'0')}</b> / {ordered.length}</span>
      </div>
      <div className="sa-rail" role="group" aria-label="Choose a state">{shortlist(ordered,index).map(s=>
        <button type="button" key={s.code} aria-pressed={s.code===code} title={states[s.code].name} aria-label={states[s.code].name} onClick={()=>select(s.code)}>
          <Mini code={s.code}/><span>{s.code}</span></button>)}</div>
      <button type="button" className="sa-explore" onClick={()=>go('map')}>Explore map <Icon name="down"/></button>
    </div>
  </section>;
}

export function SalesAtlas({rows:input,initialState,initialMetric,period,sample=false,onClose,filterLabel,accountControl,editState,currency='BRL',footerCredit}:AtlasProps) {
  const host = useRef<HTMLElement>(null);
  const {rows,issue} = useMemo(()=>normalize(input),[input]);
  const [choice,select] = useState<StateCode|null>(initialState??null);
  const [requested,changeMetric] = useState<Metric>(initialMetric??'revenue');
  const [screen,setScreen] = useState<Screen>('spotlight');
  const enabled = metrics.filter(m=>rows.some(r=>r[m]!=null));
  const metric = enabled.includes(requested)?requested:enabled[0]??'revenue';
  const ordered = rank(rows,metric);
  const selected = ordered.find(s=>s.code===choice)??ordered[0];
  const go = (target:Screen) => {
    const node = host.current?.querySelector<HTMLElement>('[data-screen="'+target+'"]');
    node?.focus({preventScroll:true});
    node?.scrollIntoView?.({behavior:window.matchMedia?.('(prefers-reduced-motion: reduce)').matches?'instant':'smooth',block:'start'});
  };
  useFlight(host,selected?.code??'');
  useEffect(()=>{
    const el=host.current;
    if(!el) return;
    const measure=()=>{
      const head = el.querySelector('header')?.getBoundingClientRect();
      if(!head) return;
      const cut = head.bottom + Math.min(240,window.innerHeight*.34);
      const passed = (id:Screen) => (el.querySelector('[data-screen="'+id+'"]')?.getBoundingClientRect().top??Infinity) <= cut;
      setScreen(passed('rankings')?'rankings':passed('map')?'map':'spotlight');
    };
    measure();
    window.addEventListener('scroll',measure,{passive:true,capture:true});
    window.addEventListener('resize',measure);
    return ()=>{window.removeEventListener('scroll',measure,true);window.removeEventListener('resize',measure)};
  },[!!selected]);
  const view:View = {metric,ordered,selected,select,enabled,currency};
  return <article ref={host} className="sa-atlas" aria-label="Brazil sales atlas" style={shade(selected?.code??'SP')}>
    <header className={'sa-header'+(screen==='spotlight'?'':' is-paper')}>
      <div className="sa-brand"><Logo/><span>E-Commerce</span></div>
      {selected&&<nav aria-label="Sales atlas">
        {(['spotlight','map','rankings'] as Screen[]).map(s=><button type="button" key={s} aria-current={screen===s?'page':undefined} onClick={()=>go(s)}>
          {s==='spotlight'?'Spotlight':s==='map'?'Map':'Rankings'}
        </button>)}
      </nav>}
      <div className="sa-source">{sample&&<span>Sample data</span>}<small><Icon name="calendar"/>{period}</small>
        {onClose&&<button type="button" className="sa-dashboard" onClick={onClose}>Dashboard <Icon name="right"/></button>}
        {accountControl}{editState?.(selected?.code)}
      </div>
    </header>
    {selected?<><Spotlight view={view} go={go} scope={filterLabel}/>
      {issue&&<p className="sa-warning" role="status">Some rows are missing, invalid or duplicated. Rankings only include valid measurements.</p>}
      <MapView view={view} changeMetric={changeMetric} goList={()=>go('rankings')}/>
      <Rankings footerCredit={footerCredit} view={view} changeMetric={changeMetric} go={go}/>
    </>:<div role="status" className="sa-empty"><h2>No state data</h2><p>{issue?'Check the state codes and provide one row per state.':'Try a wider date range or clear your filters.'}</p></div>}
  </article>;
}
