const paths = {
  left:'M19 12H5m7-7-7 7 7 7',right:'M5 12h14m-7-7 7 7-7 7',
  down:'M12 4v16m-7-7 7 7 7-7',up:'M12 20V4m-7 7 7-7 7 7',close:'M6 6l12 12M6 18 18 6',
  export:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  calendar:'M3 6q0-1 1-1h16q1 0 1 1v14H3zM3 10h18M8 3v4m8-4v4',
  rotate:'M12 18c6 0 10-2.4 10-5.6S18 7 12 7 2 9.3 2 12.4c0 1.6 1.5 3 4 4M9 15l3 3-3 3',
  list:'M8 6h13M8 12h13M8 18h13M3 6h.1M3 12h.1M3 18h.1',
  map:'M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15M15 6v15',
  focus:'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5M16 12a4 4 0 1 0-8 0 4 4 0 0 0 8 0z'
};
export function Icon({name}:{name:keyof typeof paths}) {
  return <svg className="sa-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinejoin="round" strokeLinecap="round"><path d={paths[name]}/></svg>;
}
export function Flag(){
  return <svg className="sa-flag" aria-hidden="true" viewBox="0 0 28 20">
    <rect width="28" height="20" rx="2.4" fill="#189c53"/><path d="M2.6 10 14 2.3 25.4 10 14 17.7Z" fill="#ffe45b"/>
    <circle cx="14" cy="10" r="4.45" fill="#173596"/><path d="M9.8 8.7q5-.1 8 3.4" fill="none" stroke="white" strokeWidth=".85"/>
  </svg>;
}
