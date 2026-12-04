import { memo, useEffect, useMemo, useRef, useState } from 'react';
import {
  OUTDOOR_TILE,
  readOutdoor,
  type OutdoorField,
  type OutdoorPlant,
  type OutdoorPosition,
} from '../../lib/savefile/outdoor';
import { saveIcon } from '../../lib/savefile/visuals';
import { gardenArt } from '../../lib/savefile/outdoorArt';
import { useDeskDrag } from './drag';
import { SectionTitle, type PanelProps } from './shared';
import './garden.css';

type Zoom = 8 | 16;
const BLOCK = 16;
const ORIGIN = { x: 0, z: 0 };
const tileClass = ['unavailable', 'soil', 'plant', 'occupied'];

function tileKey({ x, z }: OutdoorPosition) {
  return 'garden:' + x + ':' + z;
}
function coordinate(key: string | null): OutdoorPosition | null {
  const m = /^garden:(\d+):(\d+)$/.exec(key ?? '');
  return m ? { x: Number(m[1]), z: Number(m[2]) } : null;
}
function sectionOf(p: OutdoorPosition, size: number) {
  return { x: Math.floor(p.x / size) * size, z: Math.floor(p.z / size) * size };
}
function inside(field: OutdoorField, p: OutdoorPosition) {
  return p.x >= 0 && p.x < field.width && p.z >= 0 && p.z < field.height;
}
function same(a: OutdoorPosition | null, b: OutdoorPosition | null) {
  return a !== null && b !== null && a.x === b.x && a.z === b.z;
}

function initialPlant(field: OutdoorField, size: Zoom): OutdoorPosition {
  const regions = new Map<string, { count: number; movable: number; first: OutdoorPlant }>();
  for (const p of field.plants) {
    const key = tileKey(sectionOf(p, size));
    const group = regions.get(key) ?? { count: 0, movable: 0, first: p };
    group.count++;
    if (p.movable) {
      if (!group.movable) group.first = p;
      group.movable++;
    }
    regions.set(key, group);
  }
  // Open on the densest patch of editable plants. Fields with no movable
  // plants can still open directly on their existing greenery.
  return (
    [...regions.values()].sort((a, b) => b.movable - a.movable || b.count - a.count)[0]?.first ??
    ORIGIN
  );
}

const PlantPicture = memo(function PlantPicture({ plant, iid }: { plant: OutdoorPlant; iid: number | null }) {
  const placed = gardenArt(plant.id, plant.attributes);
  const v = placed ?? (iid === null ? null : saveIcon('item', iid, plant.attributes >>> 16));
  if (!v)
    return (
      <span aria-hidden="true" className="garden-unspecified">
        ◆
      </span>
    );
  return (
    <svg aria-hidden="true" className="garden-plant-art" data-garden-art={placed ? 'planted' : 'inventory'} viewBox={'0 0 ' + v.size + ' ' + v.size}>
      <svg
        width={v.size}
        height={v.size}
        viewBox={[v.x, v.y, v.size, v.size].join(' ')}
        overflow="hidden"
      >
        <image href={v.url} width={v.width} height={v.height} />
      </svg>
    </svg>
  );
});

function Overview({
  field,
  view,
  size,
  jump,
  dragTarget,
}: {
  field: OutdoorField;
  view: OutdoorPosition;
  size: Zoom;
  jump: (p: OutdoorPosition) => void;
  dragTarget: (key: string) => { 'data-desk-target': string };
}) {
  const [focused, setFocused] = useState(0);
  // Draw adjacent runs together so the overview stays light even for a full town.
  const paths = useMemo(() => {
    const runs = ['', '', '', ''];
    for (let z = 0; z < field.height; z++) {
      for (let x = 0; x < field.width; ) {
        const type = field.tiles[z * field.width + x];
        let end = x + 1;
        while (end < field.width && field.tiles[z * field.width + end] === type) end++;
        if (type !== OUTDOOR_TILE.unavailable)
          runs[type] += 'M' + x + ' ' + z + 'h' + (end - x) + 'v1H' + x + 'Z ';
        x = end;
      }
    }
    return runs;
  }, [field]);
  const wide = field.width / BLOCK,
    high = field.height / BLOCK;
  return (
    <div className="garden-overview" role="group" aria-label="Town map sections">
      <svg
        viewBox={'0 0 ' + field.width + ' ' + field.height}
        aria-hidden="true"
        preserveAspectRatio="none"
      >
        {paths.map((d, i) => d && <path key={i} className={'garden-over-' + tileClass[i]} d={d} />)}
        <rect
          className="garden-view-outline"
          x={view.x + 0.45}
          y={view.z + 0.45}
          width={size - 0.9}
          height={size - 0.9}
        />
      </svg>
      <div
        className="garden-over-buttons"
        style={{ gridTemplateColumns: 'repeat(' + wide + ',1fr)' }}
        onKeyDown={(e) => {
          const deltas: Record<string, number> = {
            ArrowLeft: -1,
            ArrowRight: 1,
            ArrowUp: -wide,
            ArrowDown: wide,
          };
          const delta = deltas[e.key];
          if (delta === undefined) return;
          e.preventDefault();
          const current = Number((e.target as HTMLElement).dataset.section);
          const next = Math.min(wide * high - 1, Math.max(0, current + delta));
          e.currentTarget
            .querySelector<HTMLButtonElement>('[data-section="' + next + '"]')
            ?.focus();
        }}
      >
        {Array.from({ length: wide * high }, (_, i) => {
          const x = (i % wide) * BLOCK,
            z = Math.floor(i / wide) * BLOCK;
          const active = view.x >= x && view.x < x + BLOCK && view.z >= z && view.z < z + BLOCK;
          return (
            <button
              type="button"
              key={i}
              data-section={i}
              tabIndex={i === focused ? 0 : -1}
              onFocus={() => setFocused(i)}
              {...dragTarget('section:' + x + ':' + z)}
              aria-pressed={active}
              aria-label={'Show columns ' + x + '–' + (x + 15) + ', rows ' + z + '–' + (z + 15)}
              onClick={(e) => {
                // Pointing at an overview section chooses the corresponding quadrant
                // at close zoom. Keyboard activation starts at its upper left.
                if (size === 8 && e.detail > 0) {
                  const box = e.currentTarget.getBoundingClientRect();
                  jump({
                    x: x + (e.clientX >= box.left + box.width / 2 ? 8 : 0),
                    z: z + (e.clientY >= box.top + box.height / 2 ? 8 : 0),
                  });
                } else jump({ x, z });
              }}
            />
          );
        })}
      </div>
    </div>
  );
}

export default function GardenPanel({ bytes, lookups, encoding, commit, disabled }: PanelProps) {
  const field = useMemo(() => readOutdoor(bytes), [bytes]);
  const plants = useMemo(() => new Map(field.plants.map((p) => [tileKey(p), p])), [field]);
  const [size, setSize] = useState<Zoom>(() =>
    typeof window !== 'undefined' && window.matchMedia('(max-width:600px)').matches ? 8 : 16,
  );
  const [first] = useState(() => initialPlant(field, size));
  const [view, setView] = useState<OutdoorPosition>(() => sectionOf(first, size));
  const [focus, setFocus] = useState<OutdoorPosition>(() => ({ x: first.x, z: first.z }));
  const [selected, setSelected] = useState<OutdoorPosition | null>(null);
  const [held, setHeld] = useState<OutdoorPlant | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [problem, setProblem] = useState('');
  const [query, setQuery] = useState('');
  const [listPage, setListPage] = useState(0);
  const grid = useRef<HTMLDivElement>(null);
  const requestFocus = useRef(false);
  const iid = (p: OutdoorPlant) => encoding?.storedToIid[p.id] ?? null;
  const name = (p: OutdoorPlant) => {
    const id = iid(p);
    return (id !== null && lookups?.items[id]) || 'Plant ' + p.id;
  };
  const readOnly = disabled || field.layout !== 0;
  const validSource = (p: OutdoorPlant) => {
    const live = plants.get(tileKey(p));
    return !readOnly && live?.movable && live.id === p.id && live.attributes === p.attributes;
  };
  function reason(p: OutdoorPlant, id: string | null) {
    if (!validSource(p)) return 'This plant cannot be moved.';
    const to = coordinate(id);
    if (!to || !inside(field, to)) return 'Choose a square in the detailed map.';
    if (field.tiles[to.z * field.width + to.x] !== OUTDOOR_TILE.empty)
      return 'Choose empty planting ground.';
    return '';
  }
  function point(p: OutdoorPosition, moveFocus = false) {
    const clipped = {
      x: Math.max(0, Math.min(field.width - 1, p.x)),
      z: Math.max(0, Math.min(field.height - 1, p.z)),
    };
    setFocus(clipped);
    setView(sectionOf(clipped, size));
    setHover(null);
    if (moveFocus) {
      requestFocus.current = true;
      // Also handles the already-focused cell, which needs no React update.
      requestAnimationFrame(() =>
        grid.current
          ?.querySelector<HTMLButtonElement>('[tabindex="0"]')
          ?.focus({ preventScroll: true }),
      );
    }
  }
  useEffect(() => {
    if (!requestFocus.current) return;
    requestFocus.current = false;
    const button = grid.current?.querySelector<HTMLButtonElement>('[tabindex="0"]');
    if (!button) return;
    button.focus({ preventScroll: true });
    const rect = button.getBoundingClientRect();
    const header = document.querySelector('.site-header')?.getBoundingClientRect().bottom ?? 0;
    if (rect.top < header + 5 || rect.bottom > window.innerHeight - 5)
      button.scrollIntoView({ block: 'center', inline: 'nearest' });
  }, [focus, view, size]);
  useEffect(() => {
    if (held && !validSource(held)) setHeld(null);
  }, [field, held, readOnly]);
  async function move(p: OutdoorPlant, key: string) {
    const why = reason(p, key);
    const to = coordinate(key);
    if (why || !to) {
      setProblem(why);
      return false;
    }
    const ok = await commit('Move ' + name(p), [
      {
        kind: 'outdoor_move',
        from: { x: p.x, z: p.z },
        to,
        expectedId: p.id,
        expectedAttributes: p.attributes,
      },
    ]);
    if (ok) {
      setHeld(null);
      setHover(null);
      setProblem('');
      setSelected(to);
    }
    return ok;
  }
  const drag = useDeskDrag<OutdoorPlant>({
    disabled: readOnly,
    resetKey: field.layout,
    label: name,
    canDrop: (p, k) => reason(p, k) === '',
    onDrop: move,
    rejectReason: reason,
    preview: (p) => (
      <span className="garden-ghost">
        <PlantPicture plant={p} iid={iid(p)} />
      </span>
    ),
    onPickup: (p, mode) => {
      setHeld(null);
      setSelected(p);
      setProblem('');
      if (mode === 'keyboard') point(focus, true);
    },
  });
  const overSection = drag.active && drag.over?.startsWith('section:') ? drag.over : null;
  useEffect(() => {
    if (!overSection) return;
    const [, x, z] = overSection.split(':');
    const target = { x: Number(x), z: Number(z) };
    if (same(sectionOf(view, BLOCK), target)) return;
    const timer = window.setTimeout(() => point(target), 350);
    return () => window.clearTimeout(timer);
  }, [overSection, view.x, view.z]);
  const pan = drag.active && drag.over?.startsWith('pan:') ? drag.over : null;
  useEffect(() => {
    if (!pan) return;
    const [, dx, dz] = pan.split(':');
    const timer = window.setTimeout(
      () => point({ x: view.x + Number(dx) * size, z: view.z + Number(dz) * size }),
      500,
    );
    return () => window.clearTimeout(timer);
  }, [pan, view.x, view.z, size]);
  const carrying = drag.active ?? held;
  const onTile = drag.active ? drag.over : hover;
  const selectedPlant = selected ? plants.get(tileKey(selected)) : undefined;
  const movableCount = useMemo(() => field.plants.filter((p) => p.movable).length, [field]);
  const matches = useMemo(() => {
    const visible = (p: OutdoorPlant) =>
      p.x >= view.x && p.x < view.x + size && p.z >= view.z && p.z < view.z + size;
    const lookup = query.trim().toLowerCase();
    return field.plants
      .filter((p) => name(p).toLowerCase().includes(lookup))
      .sort(
        (a, b) =>
          Number(visible(b)) - Number(visible(a)) ||
          Number(b.movable) - Number(a.movable) ||
          a.z - b.z ||
          a.x - b.x,
      );
  }, [field, query, lookups, encoding, view.x, view.z, size]);
  const pages = Math.max(1, Math.ceil(matches.length / 24));
  const shownPage = Math.min(listPage, pages - 1);
  function pick(p: OutdoorPlant, jump = false) {
    setSelected(p);
    setHeld(!readOnly && p.movable ? p : null);
    setProblem('');
    setHover(null);
    if (jump) point(p, true);
  }
  function chooseCell(pos: OutdoorPosition) {
    setProblem('');
    const key = tileKey(pos),
      p = plants.get(key);
    if (p) {
      if (held && same(p, held)) {
        setHeld(null);
        setSelected(p);
      } else pick(p);
      return;
    }
    if (held) {
      void move(held, key);
      return;
    }
    setSelected(pos);
  }
  function handleGridKey(e: React.KeyboardEvent<HTMLDivElement>) {
    if (!(e.target instanceof HTMLButtonElement)) return;
    const pos = coordinate(e.target.dataset.deskTarget ?? '') ?? focus;
    let next: OutdoorPosition;
    switch (e.key) {
      case 'ArrowLeft':
        next = { ...pos, x: pos.x - 1 };
        break;
      case 'ArrowRight':
        next = { ...pos, x: pos.x + 1 };
        break;
      case 'ArrowUp':
        next = { ...pos, z: pos.z - 1 };
        break;
      case 'ArrowDown':
        next = { ...pos, z: pos.z + 1 };
        break;
      case 'PageUp':
        next = { ...pos, z: pos.z - size };
        break;
      case 'PageDown':
        next = { ...pos, z: pos.z + size };
        break;
      case 'Home':
        next = { x: 0, z: e.ctrlKey ? 0 : pos.z };
        break;
      case 'End':
        next = { x: field.width - 1, z: e.ctrlKey ? field.height - 1 : pos.z };
        break;
      default:
        return;
    }
    e.preventDefault();
    point(next, true);
    if (held) setHover(tileKey(next));
  }
  function zoom(next: Zoom) {
    setSize(next);
    setView(sectionOf(focus, next));
    setHover(null);
  }
  function page(dx: number, dz: number) {
    point({ x: view.x + dx * size, z: view.z + dz * size });
  }

  return (
    <div
      {...drag.rootProps}
      onKeyDown={(e) => {
        if (e.key === 'Escape') {
          setHeld(null);
          setHover(null);
          setProblem('');
        }
      }}
    >
      <SectionTitle detail={field.plants.length + ' plants'}>Garden</SectionTitle>
      {field.layout !== 0 && (
        <p className="desk-message">
          This town layout is available for inspection. Its planting ground has not been verified.
        </p>
      )}
      <div className="garden-workspace">
        <section className="garden-detail" aria-label="Garden plot">
          <div className="garden-toolbar">
            <h3>Outdoor map</h3>
            <div role="group" aria-label="Map zoom">
              <button
                type="button"
                aria-label="Zoom out"
                disabled={size === 16}
                onClick={() => zoom(16)}
              >
                −
              </button>
              <button
                type="button"
                aria-label="Zoom in"
                disabled={size === 8}
                onClick={() => zoom(8)}
              >
                +
              </button>
            </div>
          </div>
          <div className="garden-bounds">
            <span>
              X {view.x}–{view.x + size - 1}
            </span>
            <span>
              Z {view.z}–{view.z + size - 1}
            </span>
          </div>
          <div
            className="garden-grid"
            role="group"
            aria-label="Outdoor tiles. Use the arrow keys to explore."
            ref={grid}
            style={{
              gridTemplateColumns: 'repeat(' + size + ',minmax(0,1fr))',
              gridTemplateRows: 'repeat(' + size + ',minmax(0,1fr))',
            }}
            onKeyDown={handleGridKey}
          >
            {Array.from({ length: size * size }, (_, i) => {
              const x = view.x + (i % size),
                z = view.z + Math.floor(i / size),
                pos = { x, z },
                key = tileKey(pos);
              const type = field.tiles[z * field.width + x],
                p = plants.get(key);
              const accessible = p
                ? name(p) + (p.movable ? '' : ' · read-only')
                : type === OUTDOOR_TILE.empty
                  ? 'Empty planting ground'
                  : type === OUTDOOR_TILE.occupied
                    ? 'Occupied'
                    : 'Unavailable';
              const highlighted = !!carrying && onTile === key;
              // Touch events remain attached to the finger's original DOM node.
              // Reuse each visible square when panning; its target coordinates
              // change, while the drag retains the original plant and attributes.
              return (
                <button
                  type="button"
                  key={i}
                  {...(p && p.movable && !readOnly ? drag.sourceProps(p) : {})}
                  {...drag.targetProps(key)}
                  aria-label={'X ' + x + ', Z ' + z + ' · ' + accessible}
                  title={'X ' + x + ', Z ' + z + ' · ' + accessible +
                    (p && !gardenArt(p.id, p.attributes) && iid(p) !== null ? ' · Inventory icon' : '')}
                  aria-pressed={same(selected, pos)}
                  tabIndex={same(focus, pos) ? 0 : -1}
                  className={
                    'garden-cell ' +
                    tileClass[type] +
                    (p ? ' greenery' : '') +
                    (p && !p.movable ? ' stationary' : '') +
                    (highlighted ? (reason(carrying!, key) ? ' blocked' : ' ready') : '')
                  }
                  onFocus={() => {
                    setFocus(pos);
                    if (held) setHover(key);
                  }}
                  onPointerEnter={() => {
                    if (held) setHover(key);
                  }}
                  onClick={() => chooseCell(pos)}
                >
                  {p && <PlantPicture plant={p} iid={iid(p)} />}
                </button>
              );
            })}
          </div>
          <div className="garden-controls">
            <div className="garden-pan" role="group" aria-label="Pan map">
              <button
                type="button"
                {...drag.targetProps('pan:-1:0')}
                aria-label="Pan west"
                disabled={view.x === 0}
                onClick={() => page(-1, 0)}
              >
                ←
              </button>
              <button
                type="button"
                {...drag.targetProps('pan:0:-1')}
                aria-label="Pan north"
                disabled={view.z === 0}
                onClick={() => page(0, -1)}
              >
                ↑
              </button>
              <button
                type="button"
                {...drag.targetProps('pan:0:1')}
                aria-label="Pan south"
                disabled={view.z + size >= field.height}
                onClick={() => page(0, 1)}
              >
                ↓
              </button>
              <button
                type="button"
                {...drag.targetProps('pan:1:0')}
                aria-label="Pan east"
                disabled={view.x + size >= field.width}
                onClick={() => page(1, 0)}
              >
                →
              </button>
            </div>
            <span aria-live="polite">
              {selectedPlant
                ? name(selectedPlant) + ' · X ' + selectedPlant.x + ', Z ' + selectedPlant.z
                : selected
                  ? 'X ' + selected.x + ', Z ' + selected.z
                  : ''}
            </span>
          </div>
          {held ? (
            <div className="garden-instruction">
              <span>Choose empty planting ground for {name(held)}.</span>
              <button
                type="button"
                onClick={() => {
                  setHeld(null);
                  setHover(null);
                  setProblem('');
                }}
              >
                Cancel
              </button>
            </div>
          ) : selectedPlant && !selectedPlant.movable ? (
            <p className="garden-note">This plant or location is read-only.</p>
          ) : (
            movableCount > 0 && (
              <p className="garden-note">
                Drag a plant to empty planting ground, or tap the plant and then the ground.
              </p>
            )
          )}
          {problem && (
            <p role="alert" className="desk-error">
              {problem}
            </p>
          )}
          <div className="garden-key">
            <span>
              <i className="soil" />
              Planting ground
            </span>
            <span>
              <i className="occupied" />
              Occupied
            </span>
            <span>
              <i className="unavailable" />
              Unavailable
            </span>
          </div>
        </section>
        <aside className="garden-index">
          <h3>Town map</h3>
          <Overview
            field={field}
            view={view}
            size={size}
            jump={(p) => point(p)}
            dragTarget={drag.targetProps}
          />
          <label>
            Find a plant
            <input
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setListPage(0);
              }}
              placeholder="Search plants"
            />
          </label>
          <div className="garden-plant-list" role="group" aria-label="Plants in town">
            {matches.slice(shownPage * 24, (shownPage + 1) * 24).map((p, i) => (
              <button
                type="button"
                key={i}
                {...(p.movable && !readOnly ? drag.sourceProps(p) : {})}
                aria-pressed={same(p, selected)}
                onClick={() => pick(p, true)}
              >
                <span className="garden-list-icon">
                  <PlantPicture plant={p} iid={iid(p)} />
                </span>
                <span>
                  {name(p)}
                  <small>
                    X {p.x}, Z {p.z}
                    {p.movable ? '' : ' · Read-only'}
                  </small>
                </span>
              </button>
            ))}
            {matches.length === 0 && <p>{query ? 'No matching plants.' : 'No plants recorded.'}</p>}
          </div>
          {pages > 1 && (
            <div className="garden-pages">
              <button
                type="button"
                aria-label="Previous plants"
                disabled={shownPage === 0}
                onClick={() => setListPage(shownPage - 1)}
              >
                ←
              </button>
              <span aria-live="polite">
                {shownPage + 1} / {pages}
              </span>
              <button
                type="button"
                aria-label="Next plants"
                disabled={shownPage + 1 === pages}
                onClick={() => setListPage(shownPage + 1)}
              >
                →
              </button>
            </div>
          )}
        </aside>
      </div>
      {drag.feedback}
    </div>
  );
}
