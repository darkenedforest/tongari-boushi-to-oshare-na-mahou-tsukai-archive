import { useEffect, useId, useMemo, useRef, useState, type CSSProperties } from 'react';
import { readResidents, type ResidentSlot } from '../../lib/savefile/residents';
import { saveIcon } from '../../lib/savefile/visuals';
import { useDeskDrag } from './drag';
import { SectionTitle, Sprite, npcName, type PanelProps } from './shared';
import './residents-drag.css';

type Source = { id: number; slotIndex?: number; houseMap?: number };
const numbers = Array.from({ length: 11 }, (_, index) => index + 26);
const pageSize = 16;

function Portrait({ id, className = '' }: { id: number; className?: string }) {
  const art = saveIcon('character', id);
  return (
    <span className={'resident-portrait ' + className} aria-hidden="true">
      {art ? <img src={art.url} alt="" draggable={false} loading="lazy" decoding="async" /> :
        <Sprite kind="npc" id={id} size={44} />}
    </span>
  );
}

function Meter({ label, value, max, hearts, disabled, onCommit }: {
  label: string;
  value: number;
  max: number;
  hearts?: boolean;
  disabled: boolean;
  onCommit: (value: number) => Promise<boolean>;
}) {
  const id = useId();
  const [preview, setPreview] = useState(value);
  const gesture = useRef<'pointer' | 'key' | null>(null);
  useEffect(() => { setPreview(value); }, [value]);
  async function finish(next: number) {
    gesture.current = null;
    if (next !== value && !(await onCommit(next))) setPreview(value);
  }
  const keys = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'PageUp', 'PageDown'];
  return (
    <div className={'resident-meter ' + (hearts ? 'friendship-meter' : 'affinity-meter')}>
      <div className="resident-meter-label">
        <label htmlFor={id}>{label}</label>
        <output htmlFor={id}>{preview} <span>/ {max}</span></output>
      </div>
      <div className="resident-meter-track" style={{ '--meter-position': preview / max * 100 + '%' } as CSSProperties}>
        {hearts ? (
          <span className="resident-hearts" aria-hidden="true">
            {Array.from({ length: 8 }, (_, i) => (
              <span key={i}>♥<i style={{ width: Math.min(1, Math.max(0, preview / max * 8 - i)) * 100 + '%' }}>♥</i></span>
            ))}
          </span>
        ) : <span className="resident-affinity-track" aria-hidden="true"><i /></span>}
        <input id={id} type="range" min={0} max={max} step={1} value={preview} disabled={disabled}
          aria-valuetext={preview + ' of ' + max}
          onPointerDown={e => { gesture.current = 'pointer'; e.currentTarget.setPointerCapture(e.pointerId); }}
          onPointerUp={e => { if (gesture.current === 'pointer') void finish(e.currentTarget.valueAsNumber); }}
          onPointerCancel={() => { gesture.current = null; setPreview(value); }}
          onKeyDown={e => { if (keys.includes(e.key)) gesture.current = 'key'; }}
          onKeyUp={e => { if (gesture.current === 'key' && keys.includes(e.key)) void finish(e.currentTarget.valueAsNumber); }}
          onChange={e => {
            const next = e.currentTarget.valueAsNumber;
            setPreview(next);
            if (gesture.current === null) void finish(next);
          }}
          onBlur={e => { if (gesture.current !== null) void finish(e.currentTarget.valueAsNumber); }}
        />
      </div>
    </div>
  );
}

function keyFor(resident: ResidentSlot) {
  return resident.slotIndex + ':' + resident.houseMap + ':' + resident.npcId;
}

function homeSource(resident: ResidentSlot): Source {
  return { id: resident.npcId!, slotIndex: resident.slotIndex, houseMap: resident.houseMap };
}

function queryKey(text: string): string {
  return text.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
}

export default function ResidentsPanel({ bytes, player, npcs, slot, commit, disabled }: PanelProps) {
  const residents = useMemo(() => readResidents(bytes), [bytes]);
  const homeByMap = new Map(residents.filter(r => r.editable &&
    residents.filter(other => other.editable && other.houseMap === r.houseMap).length === 1 &&
    residents.filter(other => other.npcId === r.npcId).length === 1).map(r => [r.houseMap, r]));
  const peopleById = new Map(residents.filter(r => r.npcId !== null).map(r => [r.npcId!, r]));
  const occupied = [...homeByMap.values()].sort((a, b) => a.houseMap - b.houseMap);
  const [focusId, setFocusId] = useState<number | null>(occupied[0]?.npcId ?? null);
  const lastHome = useRef<number | null>(occupied[0]?.houseMap ?? null);
  const [pending, setPending] = useState<Source | null>(null);
  const [filter, setFilter] = useState<'available' | 'all'>('available');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const label = (id: number) => npcName(id, npcs);
  const people = useMemo(() => Array.from({ length: 140 }, (_, i) => ({
    id: 1000 + i, name: npcName(1000 + i, npcs),
  })).sort((a, b) => a.name.localeCompare(b.name)), [npcs]);
  const terms = queryKey(query.trim()).split(/\s+/).filter(Boolean);
  const options = people.filter(p => (filter === 'all' || !peopleById.has(p.id)) &&
    terms.every(t => queryKey(p.name).includes(t) || String(p.id) === t));
  const pages = Math.max(1, Math.ceil(options.length / pageSize));
  const shownPage = Math.min(page, pages - 1);
  const person = focusId === null ? undefined : peopleById.get(focusId);
  const searchId = useId();
  const panelHintId = useId();
  const affinity = focusId === null ? undefined : slot.npcRecords[focusId - 1000]?.affinity;

  function targetFor(source: Source, key: string) {
    const target = occupied.find(r => keyFor(r) === key);
    if (disabled || !target || source.id === target.npcId) return undefined;
    const resident = peopleById.get(source.id);
    if (source.slotIndex === undefined) return resident ? undefined : target;
    if (resident?.editable && resident.slotIndex === source.slotIndex && resident.houseMap === source.houseMap) return target;
    return undefined;
  }

  async function place(source: Source, key: string) {
    const target = targetFor(source, key);
    if (!target || target.npcId === null) return;
    let success: boolean;
    if (source.slotIndex !== undefined && source.houseMap !== undefined) {
      success = await commit('Swap ' + label(source.id) + ' and ' + label(target.npcId), [{
        kind: 'resident_swap',
        slotIndex: source.slotIndex, expectedId: source.id, expectedHouseMap: source.houseMap,
        otherSlotIndex: target.slotIndex, otherExpectedId: target.npcId, otherExpectedHouseMap: target.houseMap,
      }]);
    } else {
      success = await commit('Replace ' + label(target.npcId) + ' with ' + label(source.id), [{
        kind: 'resident_replace', slotIndex: target.slotIndex, expectedId: target.npcId, npcId: source.id,
      }]);
    }
    if (success) { lastHome.current = target.houseMap; setFocusId(source.id); setPending(null); }
  }

  const drag = useDeskDrag<Source>({
    disabled, resetKey: player,
    label: s => label(s.id),
    preview: s => <Portrait id={s.id} className="resident-drag-portrait" />,
    canDrop: (s, key) => !!targetFor(s, key),
    onDrop: place,
  });
  const selectedSource: Source | null = focusId === null ? null :
    person?.editable && homeByMap.get(person.houseMap)?.npcId === focusId ? homeSource(person) :
      !person ? {id:focusId} : null;
  const held = drag.active ?? pending;
  useEffect(() => { setPending(null); }, [player]);
  useEffect(() => {
    // Undoing a replacement can take the selected classmate out of town.
    // Keep the house open so its restored occupant and friendship are visible.
    if (lastHome.current !== null && !residents.some(r => r.npcId === focusId)) {
      const restored = residents.find(r => r.editable && r.houseMap === lastHome.current);
      if (restored?.npcId !== null && restored?.npcId !== undefined) setFocusId(restored.npcId);
    }
  }, [residents, focusId]);
  function choosePerson(id: number) {
    lastHome.current = peopleById.get(id)?.houseMap ?? null;
    setFocusId(id);
    setPending(peopleById.has(id) ? null : { id });
  }
  function chooseHome(resident: ResidentSlot) {
    if (pending && targetFor(pending, keyFor(resident))) {
      void place(pending, keyFor(resident));
      return;
    }
    lastHome.current = resident.houseMap;
    setPending(null);
    setFocusId(resident.npcId);
  }

  return (
    <div className="resident-ledger" {...drag.rootProps} onKeyDown={e => {
      if (e.key === 'Escape' && pending) setPending(null);
    }}>
      <SectionTitle>Residents</SectionTitle>
      {focusId !== null && (
        <section className="resident-profile" aria-label="Selected classmate">
          {selectedSource ? (
            <button type="button" className="resident-profile-pick" disabled={disabled}
              {...drag.sourceProps(selectedSource)} aria-label={'Pick up ' + label(focusId)}
              onClick={() => setPending(selectedSource)}>
              <Portrait id={focusId} className="resident-profile-art" />
            </button>
          ) : <Portrait id={focusId} className="resident-profile-art" />}
          <div className="resident-profile-body">
            <div className="resident-profile-title">
              <Sprite kind="npc" id={focusId} size={30} />
              <div><h3>{label(focusId)}</h3><small>{person?.editable ? 'House ' + (person.houseMap - 25) :
                person ? (person.slotIndex === 12 ? 'Departing resident' : 'Guest resident') : 'Classmate'}</small></div>
            </div>
            <div className="resident-meters">
              {person?.editable && (
                <Meter key={'friend-' + focusId + '-' + player} label="Friendship with this player"
                  value={person.friendship[player]} max={255} hearts disabled={disabled}
                  onCommit={value => commit('Set friendship with ' + label(focusId), [{
                    kind:'resident_friendship', slotIndex:person.slotIndex, expectedId:focusId, playerIndex:player, value,
                  }])} />
              )}
              {affinity !== undefined && <Meter key={'affinity-' + focusId} label="Shared affinity" max={100}
                value={affinity} disabled={disabled} onCommit={value => commit('Set affinity for ' + label(focusId), [{
                  kind:'npc_affinity', npcIndex:focusId - 1000, value,
                }])} />}
            </div>
          </div>
        </section>
      )}
      <div className="resident-place-hint" id={panelHintId}>
        <span aria-live="polite">{held
          ? (held.slotIndex === undefined ? 'Choose a home for ' + label(held.id) + '. The incoming resident inherits its friendships.' :
              'Choose another home to swap with ' + label(held.id) + '.')
          : 'Drag classmates onto homes. Drag between homes to swap residents.'}</span>
        {pending && <button type="button" onClick={() => setPending(null)}>Cancel</button>}
      </div>
      <div className="resident-workspace">
        <section className="resident-houses" aria-label="Resident homes">
          <div className="resident-section-title"><h3>Town homes</h3>
            {person?.editable && !held && <button type="button" className="resident-move" disabled={disabled}
              onClick={() => setPending(homeSource(person))}>Move {label(person.npcId!)}</button>}
          </div>
          <div className="resident-house-grid">
            {numbers.map(map => {
              const r = homeByMap.get(map);
              if (!r || r.npcId === null) return <div key={map} className="resident-house vacant" {...drag.targetProps('vacant:' + map)}><span>House {map - 25}</span><small>{residents.some(other=>other.editable && other.houseMap===map) ? 'Unavailable' : 'Vacant'}</small></div>;
              const target = keyFor(r);
              return <button type="button" key={map} className="resident-house" disabled={disabled}
                aria-label={'House ' + (map - 25) + ', ' + label(r.npcId)}
                aria-pressed={focusId === r.npcId} data-eligible={held ? !!targetFor(held, target) : undefined}
                {...drag.sourceProps(homeSource(r))} {...drag.targetProps(target)} onClick={() => chooseHome(r)}>
                <small>House {map - 25}</small>
                <Portrait id={r.npcId} />
                <span className="resident-name"><Sprite kind="npc" id={r.npcId} size={22} /><span>{label(r.npcId)}</span></span>
              </button>;
            })}
          </div>
          {residents.some(r => r.npcId !== null && !r.editable) && <div className="resident-visitors">
            {residents.filter(r => r.npcId !== null && !r.editable).map(r => <button key={r.slotIndex} type="button" {...drag.targetProps('visitor:' + r.slotIndex)}
              onClick={() => {lastHome.current=null;setFocusId(r.npcId);setPending(null);}}>
              <Sprite kind="npc" id={r.npcId} size={22}/>{label(r.npcId!)}<small>{r.slotIndex===12 ? 'Departing' : 'Guest'}</small>
            </button>)}
          </div>}
        </section>
        <section className="resident-library" aria-label="Classmate roster">
          <div className="resident-section-title"><h3>Classmates</h3><small>{options.length}</small></div>
          <label className="resident-search-label" htmlFor={searchId}>Find a classmate</label>
          <input type="search" id={searchId} value={query} placeholder="Search classmates"
            onChange={e=>{setQuery(e.target.value);setPage(0);}} />
          <div className="resident-filter" role="group" aria-label="Roster filter">
            {(['available','all'] as const).map(v=><button key={v} type="button" aria-pressed={filter===v}
              onClick={()=>{setFilter(v);setPage(0);}}>{v==='all'?'All classmates':'Available'}</button>)}
          </div>
          <div className="resident-candidates">
            {options.slice(shownPage*pageSize,(shownPage+1)*pageSize).map(o=>{
              const r=peopleById.get(o.id);
              const move = r?.editable ? homeSource(r) : r ? null : {id:o.id};
              return <button key={o.id} type="button" className="resident-choice"
                {...(move ? drag.sourceProps(move) : {})} disabled={disabled} onClick={()=>choosePerson(o.id)}
                aria-label={o.name + (r?.editable ? ', house ' + (r.houseMap - 25) : '')} aria-pressed={focusId === o.id}>
                <Portrait id={o.id}/><span className="resident-name"><Sprite kind="npc" id={o.id} size={20}/><span>{o.name}</span></span>
              </button>;
            })}
            {options.length===0&&<p>No matching classmates.</p>}
          </div>
          {pages>1&&<div className="resident-pages">
            <button type="button" disabled={shownPage===0} onClick={()=>setPage(shownPage-1)} aria-label="Previous classmates">‹</button>
            <small aria-live="polite">{shownPage+1} / {pages}</small>
            <button type="button" disabled={shownPage===pages-1} onClick={()=>setPage(shownPage+1)} aria-label="Next classmates">›</button>
          </div>}
        </section>
      </div>
      {drag.feedback}
    </div>
  );
}
