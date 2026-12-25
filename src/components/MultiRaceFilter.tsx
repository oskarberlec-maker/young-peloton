import { useEffect, useRef, useState } from 'react';
import { ChevronDown, Search, X } from 'lucide-react';
import { useCopy, type Translations } from '@/lib/i18n';

const COPY: Translations<{ all: string; selected: string; allOptions: string; clear: string; close: string; search: string; none: string; done: string }> = {
  en: { all: 'All', selected: 'selected', allOptions: 'All options', clear: 'Clear', close: 'Close', search: 'Search countries', none: 'No matches', done: 'Done' },
  sl: { all: 'Vse', selected: 'izbranih', allOptions: 'Vse možnosti', clear: 'Počisti', close: 'Zapri', search: 'Išči države', none: 'Ni zadetkov', done: 'Končano' },
  it: { all: 'Tutti', selected: 'selezionati', allOptions: 'Tutte le opzioni', clear: 'Cancella', close: 'Chiudi', search: 'Cerca paesi', none: 'Nessun risultato', done: 'Fatto' },
  de: { all: 'Alle', selected: 'ausgewählt', allOptions: 'Alle Optionen', clear: 'Zurücksetzen', close: 'Schließen', search: 'Länder suchen', none: 'Keine Treffer', done: 'Fertig' },
  fr: { all: 'Tous', selected: 'sélectionnés', allOptions: 'Toutes les options', clear: 'Effacer', close: 'Fermer', search: 'Rechercher un pays', none: 'Aucun résultat', done: 'Terminé' },
};

export type FilterChoice = { value: string; label: string };

export function MultiRaceFilter({label,choices,selected,onChange,searchable=false,className=''}:{label:string;className?:string;choices:FilterChoice[];selected:string[];onChange:(values:string[])=>void;searchable?:boolean}) {
  const [open,setOpen]=useState(false);
  const [search,setSearch]=useState('');
  const t=useCopy(COPY);
  const visible=choices.filter(x=>!searchable||x.label.toLowerCase().includes(search.trim().toLowerCase()));
  const summary=selected.length===0?t.all:selected.length===1?(choices.find(x=>x.value===selected[0])?.label||selected[0]):selected.length+' '+t.selected;
  const box=useRef<HTMLDivElement>(null);
  const toggle=useRef<HTMLButtonElement>(null);
  useEffect(()=>{
    if(!open)return;
    const outside=(e:PointerEvent)=>{if(!box.current?.contains(e.target as Node))setOpen(false);};
    const escape=(e:KeyboardEvent)=>{if(e.key==='Escape'){setOpen(false);toggle.current?.focus();}};
    document.addEventListener('pointerdown',outside);
    document.addEventListener('keydown',escape);
    return ()=>{document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',escape);};
  },[open]);
  return <div ref={box} className={`yp-filter ${className}`} data-set={selected.length>0}>
    <button ref={toggle} type="button" aria-expanded={open} aria-label={label+': '+summary} onClick={()=>setOpen(!open)} className="yp-filter-control">
      <span className="yp-filter-label">{label}</span>
      <span className="yp-filter-value"><span className="truncate">{summary}</span><ChevronDown size={17} aria-hidden="true" className={`shrink-0 transition-transform ${open?'rotate-180':''}`}/></span>
    </button>
    {open&&<div className="yp-menu">
      <div className="flex items-center justify-between gap-2 px-2">
        <span className="text-sm text-ink-soft">{selected.length?selected.length+' '+t.selected:t.allOptions}</span>
        <div className="flex items-center">
          <button type="button" onClick={()=>onChange([])} className="min-h-11 px-2 text-sm yp-link">{t.clear}</button>
          <button type="button" onClick={()=>{setOpen(false);toggle.current?.focus();}} className="grid size-11 place-items-center rounded hover:bg-mist" aria-label={t.close+' '+label}><X size={18}/></button>
        </div>
      </div>
      {searchable&&<div className="relative mb-1"><Search size={16} aria-hidden="true" className="absolute left-3 top-3.5 text-ink-soft"/><input value={search} onChange={e=>setSearch(e.target.value)} placeholder={t.search} className="yp-field !pl-9" aria-label={t.search}/></div>}
      <div className="max-h-72 overflow-y-auto overscroll-contain" role="group" aria-label={label}>
        {visible.map(choice=><label key={choice.value} className="yp-menu-option">
          <input type="checkbox" checked={selected.includes(choice.value)} onChange={e=>onChange(e.target.checked?[...selected,choice.value]:selected.filter(v=>v!==choice.value))}/>
          <span>{choice.label}</span>
        </label>)}
        {!visible.length&&<p className="px-2 py-3 text-ink-soft">{t.none}</p>}
      </div>
      <button type="button" className="yp-button yp-button-solid mt-2 w-full" onClick={()=>{setOpen(false);toggle.current?.focus();}}>{t.done}</button>
    </div>}
  </div>;
}
