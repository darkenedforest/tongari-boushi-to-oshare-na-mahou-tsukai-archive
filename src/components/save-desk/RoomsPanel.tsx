import { useMemo, useState } from 'react';
import {
  editRoom,
  readRoom,
  roomFootprint,
  roomForPlayer,
  NPC_HOUSE_AREAS,
  ROOM_FLOORING_IDS,
  ROOM_FURNITURE_IDS,
  ROOM_WALLPAPER_IDS,
  type RoomCell,
  type RoomChange,
  type RoomArea,
  type RoomPlacement,
} from '../../lib/savefile/rooms';
import { saveIcon } from '../../lib/savefile/visuals';
import { readPlayerCard } from '../../lib/savefile/regions';
import {
  CatalogPicker,
  gridNavigation,
  SectionTitle,
  Sprite,
  npcName,
  type PanelProps,
} from './shared';

export default function RoomsPanel({
  bytes,
  player,
  npcs,
  encoding,
  lookups,
  commit,
  disabled,
}: PanelProps) {
  const [area, setArea] = useState<RoomArea>(roomForPlayer(player));
  const homes = useMemo(
    () =>
      NPC_HOUSE_AREAS.map((a) => readRoom(bytes, a)).filter(
        (r) => r.enrolled && r.residentId !== null,
      ),
    [bytes],
  );
  const [choosing, setChoosing] = useState(false);
  const myRoom = roomForPlayer(player);
  const playerName = readPlayerCard(bytes, player).name || 'Player ' + (player + 1);
  const [selected, setSelected] = useState<number | null>(null);
  const [focusCell, setFocusCell] = useState(0);
  const [tool, setTool] = useState<'inspect' | 'place' | 'move'>('inspect');
  const [chosen, setChosen] = useState<number | null>(null);
  const [cell, setCell] = useState<RoomCell | null>(null);
  const [dir, setDir] = useState(0);
  const [problem, setProblem] = useState('');
  const [surface, setSurface] = useState<'wallpaper' | 'flooring' | null>(null);
  const [newSurface, setNewSurface] = useState<number | null>(null);
  const room = useMemo(() => readRoom(bytes, area), [bytes, area]);
  const pieces = room.placements.filter((r): r is RoomPlacement => r !== null);
  const piece = selected === null ? null : room.placements[selected];
  const iid = (stored: number) => encoding?.storedToIid[stored] ?? null;
  const wallTexture = room.wallpaper === null ? null : saveIcon('surface', iid(room.wallpaper));
  const floorTexture = room.flooring === null ? null : saveIcon('surface', iid(room.flooring));
  const itemName = (stored: number) => {
    const id = iid(stored);
    return (id !== null && lookups?.items[id]) || 'Item ' + stored;
  };
  const options = useMemo(
    () =>
      ROOM_FURNITURE_IDS.filter((v) => room.playerIndex !== null || v !== 3886)
        .flatMap((token) => {
          const id = encoding?.storedToIid[token];
          const name = id !== undefined && lookups?.items[id];
          return id !== undefined && name ? [{ id, name }] : [];
        })
        .sort((a, b) => a.name.localeCompare(b.name)),
    [encoding, lookups, room.playerIndex],
  );
  const pendingItem = tool === 'move' ? piece?.storedValue : chosen;
  const shadow =
    tool !== 'inspect' && cell && pendingItem != null
      ? roomFootprint(pendingItem, cell.x, cell.y, dir)
      : [];
  function reset() {
    setSelected(null);
    setTool('inspect');
    setChosen(null);
    setCell(null);
    setProblem('');
  }
  function selectPiece(p: RoomPlacement) {
    setSelected(p.index);
    setDir(p.direction);
    setCell({ x: p.x, y: p.y });
    setTool('inspect');
    setProblem('');
  }
  function cellClick(pos: RoomCell, top: RoomPlacement | undefined) {
    setProblem('');
    if (tool === 'move' || (tool === 'place' && chosen !== null)) setCell(pos);
    else if (top) selectPiece(top);
    else {
      setSelected(null);
      setCell(pos);
    }
  }
  async function change(op: RoomChange) {
    try {
      const edit = editRoom(room, op);
      if (
        await commit(
          'Room ' +
            (area - 21) +
            ' · ' +
            {
              place: 'Place furniture',
              move: 'Move furniture',
              remove: 'Remove furniture',
              wallpaper: 'Set wallpaper',
              flooring: 'Set flooring',
            }[op.action],
          [edit],
        )
      ) {
        if (op.action === 'wallpaper' || op.action === 'flooring') {
          setSurface(null);
          setNewSurface(null);
          setProblem('');
        } else if (op.action === 'remove') reset();
        else {
          setSelected(
            op.action === 'place' ? room.placements.findIndex((p) => p === null) : op.index,
          );
          setCell({ x: op.x, y: op.y });
          setTool('inspect');
          setProblem('');
        }
      }
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e));
    }
  }
  return (
    <>
      <SectionTitle>Rooms</SectionTitle>
      <div className="desk-home-selector">
        <span>
          {room.residentId === null
            ? playerName + '’s room'
            : npcName(room.residentId, npcs) + '’s home'}
        </span>
        {homes.length > 0 && (
          <button type="button" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}>
            Choose room
          </button>
        )}
      </div>
      {choosing && (
        <div className="desk-residents desk-house-menu" role="group" aria-label="Choose a room">
          <button
            type="button"
            aria-pressed={area === myRoom}
            onClick={() => {
              setArea(myRoom);
              reset();
              setSurface(null);
              setChoosing(false);
            }}
          >
            {playerName}
          </button>
          {homes.map((h) => (
            <button
              type="button"
              key={h.area}
              aria-pressed={area === h.area}
              onClick={() => {
                setArea(h.area);
                reset();
                setSurface(null);
                setChoosing(false);
              }}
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
      <div className="desk-surfaces">
        {(['wallpaper', 'flooring'] as const).map((k) => {
          const value = room[k];
          return (
            <button
              type="button"
              key={k}
              aria-pressed={surface === k}
              disabled={disabled || !encoding?.ok}
              onClick={() => {
                setNewSurface(null);
                setSurface(k === surface ? null : k);
                setProblem('');
              }}
            >
              <Sprite kind="surface" id={value === null ? null : iid(value)} size={32} />
              <span>
                <small>{k === 'wallpaper' ? 'Wallpaper' : 'Floor'}</small>
                {value === null ? 'Custom or unlisted' : itemName(value)}
              </span>
            </button>
          );
        })}
      </div>
      {surface && (
        <div className="desk-selection">
          <CatalogPicker
            label={surface === 'wallpaper' ? 'Choose wallpaper' : 'Choose flooring'}
            kind="surface"
            options={(surface === 'wallpaper' ? ROOM_WALLPAPER_IDS : ROOM_FLOORING_IDS).flatMap(
              (v) => {
                const id = iid(v);
                return id === null ? [] : [{ id, name: itemName(v) }];
              },
            )}
            selected={newSurface}
            onPick={setNewSurface}
          />
          <div className="desk-row-actions">
            <button
              type="button"
              className="desk-apply"
              disabled={disabled || newSurface === null}
              onClick={() => {
                if (newSurface !== null && encoding)
                  void change({ action: surface, storedValue: encoding.iidToStored[newSurface] });
              }}
            >
              {surface === 'wallpaper' ? 'Apply wallpaper' : 'Apply flooring'}
            </button>
            <button type="button" onClick={() => setSurface(null)}>
              Cancel
            </button>
          </div>
        </div>
      )}
      <div className="desk-inventory-head">
        <h3>Floor plan</h3>
        <span>{pieces.length} / 32 objects</span>
      </div>
      <div className="desk-room-layout">
        <div className="desk-room-preview">
          {wallTexture && (
            <div
              className="desk-back-wall"
              aria-hidden="true"
              style={{ backgroundImage: 'url("' + wallTexture.url + '")' }}
            />
          )}
          <div
            className={'desk-floor' + (floorTexture ? ' textured' : '')}
            role="group"
            aria-label="Floor plan. Use the arrow keys to navigate."
            onKeyDown={(e) => gridNavigation(e, setFocusCell)}
          >
            {floorTexture && (
              <div className="desk-floor-texture" aria-hidden="true">
                {[0, 1, 2, 3].map((i) => (
                  <span key={i} style={{ backgroundImage: 'url("' + floorTexture.url + '")' }} />
                ))}
              </div>
            )}
            {Array.from({ length: 64 }, (_, i) => {
              const x = 1 + (i % 8),
                y = 1 + Math.floor(i / 8);
              const hits = pieces
                .filter((p) => p.cells.some((c) => c.x === x && c.y === y))
                .sort((a, b) => b.layer - a.layer);
              const top = hits[0];
              const anchor = hits.find((p) => p.x === x && p.y === y);
              const preview = shadow.some((c) => c.x === x && c.y === y);
              const text =
                'Column ' +
                x +
                ', row ' +
                y +
                (top ? ', ' + hits.map((p) => itemName(p.storedValue)).join(' on ') : ', empty');
              return (
                <button
                  type="button"
                  title={text}
                  aria-label={text}
                  tabIndex={i === focusCell ? 0 : -1}
                  onFocus={() => setFocusCell(i)}
                  aria-pressed={
                    tool === 'inspect'
                      ? !!top && top.index === selected
                      : cell?.x === x && cell?.y === y
                  }
                  className={
                    (top ? 'occupied ' : '') +
                    (top && top.index === selected ? 'selected ' : '') +
                    (preview ? 'preview' : '')
                  }
                  key={i}
                  onClick={() => cellClick({ x, y }, top)}
                >
                  {anchor && <Sprite kind="furniture" id={iid(anchor.storedValue)} size={34} />}
                </button>
              );
            })}
          </div>
        </div>
        <div className="desk-room-objects">
          <h3>Furniture</h3>
          {pieces.length === 0 && <p>This room is empty.</p>}
          {pieces.map((p) => (
            <button
              type="button"
              key={p.index}
              aria-pressed={p.index === selected}
              onClick={() => selectPiece(p)}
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
      </div>
      <section className="desk-selection">
        <div className="desk-selection-head">
          <h3>
            {tool === 'place'
              ? 'Place furniture'
              : piece
                ? itemName(piece.storedValue)
                : 'Furnish this room'}
          </h3>
          <div className="desk-row-actions">
            {tool === 'inspect' && (
              <button
                type="button"
                disabled={disabled || pieces.length === 32 || options.length === 0}
                onClick={() => {
                  setTool('place');
                  setCell(null);
                  setChosen(null);
                  setDir(0);
                  setProblem('');
                }}
              >
                Add furniture
              </button>
            )}
            {tool === 'inspect' && piece && (
              <>
                <button
                  type="button"
                  disabled={disabled || !piece.footprintKnown}
                  onClick={() => {
                    setTool('move');
                    setDir(piece.direction);
                    setCell({ x: piece.x, y: piece.y });
                  }}
                >
                  Move or turn
                </button>
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => void change({ action: 'remove', index: piece.index })}
                >
                  Remove
                </button>
              </>
            )}
            {tool !== 'inspect' && (
              <button
                type="button"
                onClick={() => {
                  setTool('inspect');
                  setProblem('');
                }}
              >
                Cancel
              </button>
            )}
          </div>
        </div>
        {tool === 'place' && (
          <CatalogPicker
            label="Choose furniture"
            kind="furniture"
            options={options}
            selected={chosen === null ? null : iid(chosen)}
            onPick={(id) => {
              setChosen(encoding?.iidToStored[id] ?? null);
              setProblem('');
            }}
          />
        )}
        {(tool === 'move' || (tool === 'place' && chosen !== null)) && (
          <>
            <p>
              {tool === 'place' && chosen !== null ? itemName(chosen) + '. ' : ''}Choose a square on
              the floor plan.
            </p>
            <div className="desk-room-controls">
              <label>
                Direction
                <select
                  value={dir}
                  onChange={(e) => {
                    setDir(Number(e.target.value));
                    setProblem('');
                  }}
                >
                  {[0, 1, 2, 3].map((d) => (
                    <option key={d} value={d}>
                      {['0°', '90°', '180°', '270°'][d]}
                    </option>
                  ))}
                </select>
              </label>
              <span>{cell ? 'Column ' + cell.x + ', row ' + cell.y : 'Select a square'}</span>
              <button
                type="button"
                className="desk-apply"
                disabled={disabled || !cell}
                onClick={() => {
                  if (!cell) return;
                  if (tool === 'move' && piece)
                    void change({ action: 'move', index: piece.index, ...cell, direction: dir });
                  if (tool === 'place' && chosen !== null)
                    void change({ action: 'place', storedValue: chosen, ...cell, direction: dir });
                }}
              >
                {tool === 'move' ? 'Apply placement' : 'Place here'}
              </button>
            </div>
          </>
        )}
        {problem && (
          <p className="desk-error" role="alert">
            {problem}
          </p>
        )}
      </section>
    </>
  );
}
