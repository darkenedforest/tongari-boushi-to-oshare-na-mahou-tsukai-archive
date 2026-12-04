import { useMemo, useRef, useState, type CSSProperties } from 'react';
import {
  editRoom,
  readRoom,
  roomFootprint,
  roomForPlayer,
  NPC_HOUSE_AREAS,
  ROOM_FLOORING_IDS,
  ROOM_FURNITURE_IDS,
  ROOM_WALLPAPER_IDS,
  type RoomArea,
  type RoomCell,
  type RoomChange,
  type RoomLayout,
  type RoomPlacement,
} from '../../lib/savefile/rooms';
import { readPlayerCard } from '../../lib/savefile/regions';
import { roomFurnitureArt } from '../../lib/savefile/roomArt';
import { saveIcon } from '../../lib/savefile/visuals';
import {
  CatalogPicker,
  gridNavigation,
  SectionTitle,
  Sprite,
  npcName,
  type PanelProps,
} from './shared';
import { useDeskDrag } from './drag';
import './room-drag.css';

type Finish = 'wallpaper' | 'flooring';
type Furniture = {
  kind: 'furniture';
  stored: number;
  direction: number;
  slot: number | null;
  grab: number;
  area: RoomArea;
  original?: RoomPlacement;
};
type Source = Furniture | { kind: Finish; stored: number; area: RoomArea };
type Target =
  | { ok: true; change: RoomChange; cells: RoomCell[] }
  | { ok: false; reason: string; cells: RoomCell[] };

function cellAt(key: string | null): RoomCell | null {
  const match = /^cell:([1-8]):([1-8])$/.exec(key ?? '');
  return match ? { x: Number(match[1]), y: Number(match[2]) } : null;
}
function targetFor(room: RoomLayout, s: Source, key: string | null): Target {
  let cells: RoomCell[] = [];
  try {
    if (s.area !== room.area) throw new Error('Choose an item for this room.');
    const pos = cellAt(key);
    let change: RoomChange;
    if (s.kind !== 'furniture') {
      if (
        key !== s.kind &&
        !(s.kind === 'wallpaper' && key === 'wallpaper-swatch') &&
        !(s.kind === 'flooring' && pos)
      )
        throw new Error(s.kind === 'wallpaper' ? 'Choose the wall.' : 'Choose the floor.');
      change = { action: s.kind, storedValue: s.stored };
    } else {
      if (!pos) throw new Error('Choose a floor square.');
      const offset = roomFootprint(s.stored, 0, 0, s.direction)[s.grab] ?? { x: 0, y: 0 };
      const x = pos.x - offset.x,
        y = pos.y - offset.y;
      cells = roomFootprint(s.stored, x, y, s.direction);
      if (s.slot !== null) {
        const current = room.placements[s.slot],
          old = s.original;
        if (
          !current ||
          !old ||
          current.storedValue !== old.storedValue ||
          current.x !== old.x ||
          current.y !== old.y ||
          current.direction !== old.direction ||
          current.layer !== old.layer
        ) {
          throw new Error('This piece has moved. Pick it up again.');
        }
      }
      change =
        s.slot === null
          ? { action: 'place', storedValue: s.stored, x, y, direction: s.direction }
          : { action: 'move', index: s.slot, x, y, direction: s.direction };
    }
    editRoom(room, change);
    return { ok: true, change, cells };
  } catch (e) {
    return { ok: false, reason: e instanceof Error ? e.message : String(e), cells };
  }
}

function TurnIcon({ step }: { step: number }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="22"
      height="22"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <g transform={step === 1 ? 'translate(24 0) scale(-1 1)' : undefined}>
        <path d="M4 9h9a6 6 0 0 1 0 12h-2" />
        <path d="M8 4 3 9l5 5" />
      </g>
    </svg>
  );
}
function FurnitureArt({
  stored,
  direction,
  iid,
}: {
  stored: number;
  direction: number;
  iid: number | null;
}) {
  const art = roomFurnitureArt(stored, direction);
  if (!art)
    return (
      <span className="desk-picture-fallback">
        <Sprite kind="furniture" id={iid} size={48} />
      </span>
    );
  return (
    <svg
      className="desk-furniture-picture"
      aria-hidden="true"
      viewBox={'0 0 ' + art.width + ' ' + art.height}
      preserveAspectRatio="xMidYMid meet"
    >
      <svg
        width={art.width}
        height={art.height}
        viewBox={[art.x, art.y, art.width, art.height].join(' ')}
        overflow="hidden"
      >
        <image href={art.url} width={art.atlasWidth} height={art.atlasHeight} />
      </svg>
    </svg>
  );
}

function bounds(cells: RoomCell[]) {
  const xs = cells.map((c) => c.x),
    ys = cells.map((c) => c.y);
  return {
    left: Math.min(...xs),
    right: Math.max(...xs),
    top: Math.min(...ys),
    bottom: Math.max(...ys),
  };
}
function artBox(cells: RoomCell[]): CSSProperties {
  const b = bounds(cells);
  return {
    left: (b.left - 1) * 12.5 + '%',
    top: (b.top - 1) * 12.5 + '%',
    width: (b.right - b.left + 1) * 12.5 + '%',
    height: (b.bottom - b.top + 1) * 12.5 + '%',
  };
}
function handleBox(cells: RoomCell[]): CSSProperties {
  const b = bounds(cells);
  const center = (b.left + b.right - 1) * 6.25;
  const y =
    b.top > 1
      ? 'calc(' + (b.top - 1) * 12.5 + '% - var(--room-handle-height))'
      : b.bottom * 12.5 + '%';
  return {
    left:
      'clamp(0px, calc(' +
      center +
      '% - var(--room-handles-width) / 2), calc(100% - var(--room-handles-width)))',
    top: 'clamp(0px, ' + y + ', calc(100% - var(--room-handle-height)))',
  };
}

export default function RoomsPanel({
  bytes,
  player,
  npcs,
  encoding,
  lookups,
  commit,
  disabled,
}: PanelProps) {
  const myRoom = roomForPlayer(player);
  const [area, setArea] = useState<RoomArea>(myRoom);
  const room = useMemo(() => readRoom(bytes, area), [bytes, area]);
  const homes = useMemo(
    () =>
      NPC_HOUSE_AREAS.map((a) => readRoom(bytes, a)).filter(
        (r) => r.enrolled && r.residentId !== null,
      ),
    [bytes],
  );
  const [choosing, setChoosing] = useState(false);
  const [palette, setPalette] = useState<'furniture' | Finish>('furniture');
  const [selected, setSelected] = useState<number | null>(null);
  const [held, setHeld] = useState<Source | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [focusCell, setFocusCell] = useState(0);
  const [problem, setProblem] = useState('');
  const floor = useRef<HTMLDivElement>(null);
  const pane = useRef<HTMLDivElement>(null);
  const selectedPiece = selected === null ? null : room.placements[selected];
  const pieces = useMemo(
    () =>
      room.placements
        .filter((v): v is RoomPlacement => v !== null)
        .sort((a, b) => a.layer - b.layer),
    [room],
  );
  const iid = (stored: number) => encoding?.storedToIid[stored] ?? null;
  const itemName = (stored: number) => {
    const id = iid(stored);
    return (id !== null && lookups?.items[id]) || 'Item ' + stored;
  };
  const playerName = readPlayerCard(bytes, player).name || 'Player ' + (player + 1);
  const roomName =
    room.residentId === null ? playerName + '’s room' : npcName(room.residentId, npcs) + '’s home';
  const wall = room.wallpaper === null ? null : saveIcon('surface', iid(room.wallpaper));
  const flooring = room.flooring === null ? null : saveIcon('surface', iid(room.flooring));
  const options = useMemo(() => {
    const list =
      palette === 'wallpaper'
        ? ROOM_WALLPAPER_IDS
        : palette === 'flooring'
          ? ROOM_FLOORING_IDS
          : ROOM_FURNITURE_IDS;
    return list
      .flatMap((v) => {
        const id = encoding?.storedToIid[v],
          name = id === undefined ? null : lookups?.items[id];
        if (id === undefined || !name || (room.playerIndex === null && v === 3886)) return [];
        return [{ id, name }];
      })
      .sort((a, b) => a.name.localeCompare(b.name) || a.id - b.id);
  }, [palette, encoding, lookups, room.playerIndex]);

  function sourceFromPiece(p: RoomPlacement, grab = 0): Furniture {
    return {
      kind: 'furniture',
      stored: p.storedValue,
      direction: p.direction,
      slot: p.index,
      grab,
      original: p,
      area,
    };
  }
  function fromCatalog(id: number): Source {
    const stored = encoding!.iidToStored[id];
    return palette === 'furniture'
      ? { kind: 'furniture', stored, direction: 0, slot: null, grab: 0, area }
      : { kind: palette, stored, area };
  }
  function rotated(s: Source, step: number): Source {
    return s.kind === 'furniture' ? { ...s, direction: (s.direction + step + 4) % 4 } : s;
  }
  async function apply(change: RoomChange) {
    if (disabled) return;
    try {
      const edit = editRoom(room, change);
      const labels = {
        place: 'Place furniture',
        move: 'Move furniture',
        remove: 'Remove furniture',
        wallpaper: 'Set wallpaper',
        flooring: 'Set flooring',
      };
      if (await commit(roomName + ' · ' + labels[change.action], [edit])) {
        setHeld(null);
        setHover(null);
        setProblem('');
        if (change.action === 'place') setSelected(room.placements.findIndex((p) => p === null));
        if (change.action === 'move') setSelected(change.index);
        if (change.action === 'remove') setSelected(null);
      }
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e));
    }
  }
  async function applyDrop(source: Source, target: string) {
    const result = targetFor(room, source, target);
    if (!result.ok) {
      setProblem(result.reason);
      return;
    }
    await apply(result.change);
  }
  function focusFloor() {
    requestAnimationFrame(() =>
      floor.current?.querySelector<HTMLButtonElement>('[tabindex="0"]')?.focus(),
    );
  }
  const drag = useDeskDrag<Source>({
    disabled,
    resetKey: area,
    label: (s) => itemName(s.stored),
    canDrop: (s, t) => targetFor(room, s, t).ok,
    onDrop: applyDrop,
    rejectReason: (s, t) => {
      const result = targetFor(room, s, t);
      return result.ok ? 'Unavailable destination.' : result.reason;
    },
    onRotate: rotated,
    onPickup: (s, mode) => {
      setProblem('');
      setHeld(null);
      setHover(null);
      setChoosing(false);
      setSelected(s.kind === 'furniture' ? s.slot : null);
      if (mode === 'keyboard') {
        if (s.kind === 'furniture' || s.kind === 'flooring') focusFloor();
        else
          requestAnimationFrame(() =>
            pane.current
              ?.querySelector<HTMLButtonElement>('[data-desk-target="wallpaper"]')
              ?.focus(),
          );
      }
    },
    preview: (s) =>
      s.kind === 'furniture' ? (
        <span className="desk-ghost-picture">
          <FurnitureArt stored={s.stored} direction={s.direction} iid={iid(s.stored)} />
        </span>
      ) : (
        <Sprite kind="surface" id={iid(s.stored)} size={30} />
      ),
  });
  const taking = drag.active ?? held,
    where = drag.active ? drag.over : hover;
  const candidate = taking && where !== null ? targetFor(room, taking, where) : null;
  const previewCells = candidate?.cells ?? [];
  const outline = (
    previewCells.length ? previewCells : !taking && selectedPiece ? selectedPiece.cells : []
  ).filter((c) => c.x >= 1 && c.x <= 8 && c.y >= 1 && c.y <= 8);
  const showHandles =
    outline.length > 0 &&
    !disabled &&
    (taking?.kind === 'furniture' || (!taking && !!selectedPiece?.footprintKnown));
  function switchArea(next: RoomArea) {
    drag.cancel();
    setArea(next);
    setSelected(null);
    setHeld(null);
    setHover(null);
    setProblem('');
    setChoosing(false);
    setFocusCell(0);
  }
  function pick(s: Source) {
    drag.cancel();
    setHeld(s);
    setSelected(s.kind === 'furniture' ? s.slot : null);
    setHover(null);
    setProblem('');
  }
  function turn(step: number) {
    if (drag.active) {
      drag.rotate(step);
      return;
    }
    if (held) {
      setHeld(rotated(held, step));
      return;
    }
    if (selectedPiece)
      void apply({
        action: 'move',
        index: selectedPiece.index,
        x: selectedPiece.x,
        y: selectedPiece.y,
        direction: (selectedPiece.direction + step + 4) % 4,
      });
  }
  function chooseFinish(kind: Finish) {
    if (held?.kind === kind) {
      void applyDrop(held, kind);
      return;
    }
    setPalette(kind);
    setHeld(null);
    setProblem('');
  }
  function keydown(e: React.KeyboardEvent) {
    const el = e.target as HTMLElement;
    if (
      el.matches('input,textarea,select') ||
      el.isContentEditable ||
      e.altKey ||
      e.metaKey ||
      e.ctrlKey
    )
      return;
    if (e.key === 'Escape') {
      setHeld(null);
      setSelected(null);
      setHover(null);
      setProblem('');
    }
    if (
      e.key.toLowerCase() === 'r' &&
      !drag.active &&
      (held?.kind === 'furniture' || selectedPiece?.footprintKnown)
    ) {
      e.preventDefault();
      turn(e.shiftKey ? -1 : 1);
    }
  }
  return (
    <div {...drag.rootProps} onKeyDown={keydown}>
      <SectionTitle>Rooms</SectionTitle>
      <div className="desk-home-selector">
        <span>{roomName}</span>
        {homes.length > 0 && (
          <button type="button" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}>
            Choose room
          </button>
        )}
      </div>
      {choosing && (
        <div className="desk-residents desk-house-menu" role="group" aria-label="Choose a room">
          <button type="button" aria-pressed={area === myRoom} onClick={() => switchArea(myRoom)}>
            {playerName}
          </button>
          {homes.map((h) => (
            <button
              type="button"
              key={h.area}
              aria-pressed={area === h.area}
              onClick={() => switchArea(h.area)}
            >
              <Sprite kind="npc" id={h.residentId} size={28} />
              {npcName(h.residentId!, npcs)}
            </button>
          ))}
        </div>
      )}
      {room.residentId !== null && (
        <p className="desk-home-note">A new resident moving in can redecorate this house.</p>
      )}
      <div className="desk-room-studio" ref={pane}>
        <div className="desk-room-scene">
          <div className="desk-inventory-head">
            <h3>Floor plan</h3>
            <span>{pieces.length} / 32 objects</span>
          </div>
          <div className="desk-room-preview">
            <button
              type="button"
              {...drag.targetProps('wallpaper')}
              aria-label={
                'Wallpaper: ' +
                (room.wallpaper === null ? 'Custom or unlisted' : itemName(room.wallpaper))
              }
              className="desk-back-wall"
              style={wall ? { backgroundImage: 'url("' + wall.url + '")' } : undefined}
              onClick={() => chooseFinish('wallpaper')}
            />
            <div
              className={'desk-floor' + (flooring ? ' textured' : '')}
              ref={floor}
              role="group"
              aria-label="Floor plan. Use the arrow keys to navigate."
              onKeyDown={(e) => gridNavigation(e, setFocusCell)}
              onPointerLeave={() => {
                if (!held) setHover(null);
              }}
            >
              {flooring && (
                <div className="desk-floor-texture" aria-hidden="true">
                  {[0, 1, 2, 3].map((i) => (
                    <span key={i} style={{ backgroundImage: 'url("' + flooring.url + '")' }} />
                  ))}
                </div>
              )}
              {Array.from({ length: 64 }, (_, i) => {
                const x = (i % 8) + 1,
                  y = Math.floor(i / 8) + 1,
                  key = 'cell:' + x + ':' + y;
                const hits = pieces.filter((p) => p.cells.some((c) => c.x === x && c.y === y));
                const top = hits[hits.length - 1];
                const grab = top
                  ? Math.max(
                      0,
                      top.cells.findIndex((c) => c.x === x && c.y === y),
                    )
                  : 0;
                const title =
                  'Column ' +
                  x +
                  ', row ' +
                  y +
                  (top
                    ? ', ' +
                      [...hits]
                        .reverse()
                        .map((p) => itemName(p.storedValue))
                        .join(' on ')
                    : ', empty');
                const occupied = !!top,
                  highlight = previewCells.some((c) => c.x === x && c.y === y);
                return (
                  <button
                    type="button"
                    key={i}
                    tabIndex={i === focusCell ? 0 : -1}
                    {...(!disabled && top?.footprintKnown
                      ? drag.sourceProps(sourceFromPiece(top, grab))
                      : {})}
                    {...drag.targetProps(key)}
                    title={title}
                    aria-label={title}
                    aria-pressed={!taking && !!top && top.index === selected}
                    className={
                      'desk-room-cell' +
                      (occupied ? ' occupied' : '') +
                      (highlight ? (candidate?.ok ? ' preview' : ' blocked') : '')
                    }
                    onPointerEnter={() => {
                      if (held) setHover(key);
                    }}
                    onFocus={() => {
                      setFocusCell(i);
                      if (held) setHover(key);
                    }}
                    onClick={() => {
                      if (held) {
                        void applyDrop(held, key);
                        return;
                      }
                      setSelected(top?.index ?? null);
                      setProblem('');
                    }}
                  />
                );
              })}
              <div className="desk-room-art" aria-hidden="true">
                {pieces.map((p) => (
                  <div
                    key={p.index}
                    style={artBox(p.cells)}
                    className={
                      'desk-room-figure' +
                      (p.layer ? ' stacked' : '') +
                      (taking?.kind === 'furniture' &&
                      taking.slot === p.index &&
                      previewCells.length
                        ? ' moving'
                        : '')
                    }
                  >
                    <FurnitureArt
                      stored={p.storedValue}
                      direction={p.direction}
                      iid={iid(p.storedValue)}
                    />
                  </div>
                ))}
                {taking?.kind === 'furniture' && previewCells.length > 0 && (
                  <div
                    className={'desk-room-figure pending' + (candidate?.ok ? '' : ' blocked')}
                    style={artBox(previewCells)}
                  >
                    <FurnitureArt
                      stored={taking.stored}
                      direction={taking.direction}
                      iid={iid(taking.stored)}
                    />
                  </div>
                )}
              </div>
              {outline.length > 0 && (
                <div
                  aria-hidden="true"
                  className={'desk-piece-outline' + (candidate && !candidate.ok ? ' blocked' : '')}
                  style={artBox(outline)}
                />
              )}
              {showHandles && (
                <div
                  className="desk-rotate-handles"
                  data-dragging={drag.active ? true : undefined}
                  style={handleBox(outline)}
                  aria-label="Rotate selected furniture"
                >
                  <button
                    type="button"
                    aria-label="Rotate left"
                    title="Rotate left (Shift+R)"
                    onClick={() => turn(-1)}
                  >
                    <TurnIcon step={-1} />
                  </button>
                  <button
                    type="button"
                    aria-label="Rotate right"
                    title="Rotate right (R)"
                    onClick={() => turn(1)}
                  >
                    <TurnIcon step={1} />
                  </button>
                </div>
              )}
            </div>
          </div>
          <div className="desk-room-actionbar">
            {taking ? (
              <>
                <span>{itemName(taking.stored)}</span>
                {taking.kind === 'furniture' && !showHandles && (
                  <button type="button" onClick={() => turn(1)}>
                    ↷ Rotate
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    drag.cancel();
                    setHeld(null);
                    setHover(null);
                    setProblem('');
                  }}
                >
                  Cancel
                </button>
              </>
            ) : selectedPiece ? (
              <>
                <span>{itemName(selectedPiece.storedValue)}</span>
                <button
                  type="button"
                  disabled={disabled || !selectedPiece.footprintKnown}
                  onClick={() => {
                    pick(sourceFromPiece(selectedPiece));
                    focusFloor();
                  }}
                >
                  Move
                </button>
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => void apply({ action: 'remove', index: selectedPiece.index })}
                >
                  Remove
                </button>
              </>
            ) : (
              <span>Drag furniture onto the floor, or choose it and tap a square.</span>
            )}
          </div>
          {candidate && !candidate.ok && <p className="desk-room-problem">{candidate.reason}</p>}
          {problem && (
            <p className="desk-room-problem" role="alert">
              {problem}
            </p>
          )}
          <div className="desk-surfaces">
            {(['wallpaper', 'flooring'] as const).map((k) => (
              <button
                type="button"
                key={k}
                {...(k === 'flooring' ? drag.targetProps(k) : drag.targetProps('wallpaper-swatch'))}
                disabled={disabled || !encoding?.ok}
                aria-pressed={palette === k}
                onClick={() => chooseFinish(k)}
              >
                <Sprite kind="surface" id={room[k] === null ? null : iid(room[k]!)} size={32} />
                <span>
                  <small>{k === 'wallpaper' ? 'Wallpaper' : 'Floor'}</small>
                  {room[k] === null ? 'Custom or unlisted' : itemName(room[k]!)}
                </span>
              </button>
            ))}
          </div>
          <details className="desk-room-list">
            <summary>Room contents ({pieces.length})</summary>
            <div className="desk-room-objects">
              {pieces.map((p) => (
                <button
                  type="button"
                  key={p.index}
                  {...(!disabled && p.footprintKnown ? drag.sourceProps(sourceFromPiece(p)) : {})}
                  aria-pressed={selected === p.index}
                  onClick={() => {
                    drag.cancel();
                    setHeld(null);
                    setSelected(p.index);
                    setProblem('');
                  }}
                >
                  <Sprite kind="item" id={iid(p.storedValue)} size={24} />
                  <span>
                    {itemName(p.storedValue)}
                    <small>
                      {p.x}, {p.y}
                      {p.layer ? ' · On furniture' : ''}
                    </small>
                  </span>
                </button>
              ))}
            </div>
          </details>
        </div>
        <aside className="desk-room-palette" aria-label="Room catalog">
          <div className="desk-switchers" aria-label="Catalog categories">
            {(['furniture', 'wallpaper', 'flooring'] as const).map((k) => (
              <button
                type="button"
                key={k}
                aria-pressed={palette === k}
                onClick={() => {
                  setPalette(k);
                  setHeld(null);
                  setHover(null);
                  setProblem('');
                }}
              >
                {k === 'furniture' ? 'Furniture' : k === 'wallpaper' ? 'Walls' : 'Floors'}
              </button>
            ))}
          </div>
          <CatalogPicker
            key={palette}
            kind={palette === 'furniture' ? 'furniture' : 'surface'}
            label={
              palette === 'furniture'
                ? 'Furniture catalog'
                : palette === 'wallpaper'
                  ? 'Wallpaper catalog'
                  : 'Floor catalog'
            }
            options={options}
            disabled={disabled || !encoding?.ok}
            selected={taking ? iid(taking.stored) : null}
            choiceProps={(id) => drag.sourceProps(fromCatalog(id))}
            renderIcon={(id) =>
              palette === 'furniture' ? (
                <span className="desk-palette-art">
                  <FurnitureArt stored={encoding!.iidToStored[id]} direction={0} iid={id} />
                </span>
              ) : (
                <Sprite kind="surface" id={id} size={32} />
              )
            }
            onPick={(id) => {
              const source = fromCatalog(id);
              pick(source);
              if (source.kind === 'wallpaper')
                requestAnimationFrame(() =>
                  pane.current
                    ?.querySelector<HTMLButtonElement>('[data-desk-target="wallpaper"]')
                    ?.focus(),
                );
              else focusFloor();
            }}
          />
        </aside>
      </div>
      {drag.feedback}
    </div>
  );
}
