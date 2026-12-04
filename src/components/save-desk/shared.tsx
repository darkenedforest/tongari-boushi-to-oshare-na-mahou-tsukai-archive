import { useId, useState } from 'react';
import type { PendingEdit } from '../../lib/savefile/editor';
import type { InventoryEncoding, NpcEncoding, SavefileLookups } from '../../lib/savefile/lookups';
import type { SlotParse } from '../../lib/savefile/types';
import { saveIcon, type SaveIconKind } from '../../lib/savefile/visuals';

export const siteBase = (import.meta.env.BASE_URL || '/').replace(/\/$/, '');
export type Commit = (label: string, edits: PendingEdit[]) => Promise<boolean>;
export interface PanelProps {
  slot: SlotParse;
  bytes: Uint8Array;
  player: number;
  lookups: SavefileLookups | null;
  encoding: InventoryEncoding | null;
  npcs: NpcEncoding | null;
  commit: Commit;
  disabled: boolean;
}
export interface Choice {
  id: number;
  name: string;
}
type VisualKind = SaveIconKind;

export function gridNavigation(
  event: React.KeyboardEvent<HTMLDivElement>,
  select: (index: number) => void,
) {
  if (!(event.target instanceof HTMLButtonElement)) return;
  const cells = Array.from(
    event.currentTarget.querySelectorAll<HTMLButtonElement>(':scope > button'),
  );
  const index = cells.indexOf(event.target);
  if (index < 0) return;
  const columns = getComputedStyle(event.currentTarget).gridTemplateColumns.split(' ').length;
  const steps: Record<string, number> = {
    ArrowLeft: index - 1,
    ArrowRight: index + 1,
    ArrowUp: index - columns,
    ArrowDown: index + columns,
    Home: 0,
    End: cells.length - 1,
  };
  const target = steps[event.key];
  if (target === undefined) return;
  event.preventDefault();
  const next = Math.min(cells.length - 1, Math.max(0, target));
  select(next);
  cells[next].focus();
}

export function GameArt({ name, className = '' }: { name: string; className?: string }) {
  return (
    <img
      className={'desk-art ' + className}
      src={siteBase + '/decorations/' + name + '.png'}
      alt=""
      draggable={false}
    />
  );
}

export function Sprite({
  kind,
  id,
  size = 40,
  variant = 0,
}: {
  kind: VisualKind;
  id: number | null;
  size?: number;
  variant?: number;
}) {
  const icon =
    saveIcon(kind, id, variant) ??
    (kind === 'furniture'
      ? saveIcon('item', id, variant)
      : kind === 'character'
        ? saveIcon('npc', id)
        : null);
  if (!icon)
    return (
      <span className="desk-unknown-art" style={{ width: size, height: size }} aria-hidden="true">
        {id === null ? '·' : '?'}
      </span>
    );
  const scale = size / icon.size;
  return (
    <span
      className="desk-sprite"
      aria-hidden="true"
      style={{
        width: size,
        height: size,
        backgroundImage: 'url("' + icon.url + '")',
        backgroundSize: icon.width * scale + 'px ' + icon.height * scale + 'px',
        backgroundPosition: -icon.x * scale + 'px ' + -icon.y * scale + 'px',
      }}
    />
  );
}

function searchKey(s: string) {
  return s
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}
export function CatalogPicker({
  label,
  kind,
  options,
  onPick,
  selected,
  disabled = false,
  choiceProps,
  renderIcon,
}: {
  label: string;
  kind: VisualKind;
  options: Choice[];
  onPick: (id: number) => void;
  selected?: number | null;
  disabled?: boolean;
  choiceProps?: (
    id: number,
  ) => React.ButtonHTMLAttributes<HTMLButtonElement> & React.RefAttributes<HTMLButtonElement>;
  renderIcon?: (id: number) => React.ReactNode;
}) {
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const searchId = useId();
  const terms = searchKey(query.trim()).split(/\s+/).filter(Boolean);
  const matches = options.filter((o) =>
    terms.every((t) => searchKey(o.name).includes(t) || String(o.id) === t),
  );
  const pages = Math.max(1, Math.ceil(matches.length / 24));
  const shownPage = Math.min(page, pages - 1);
  return (
    <section className="desk-catalog" aria-label={label}>
      <label htmlFor={searchId}>{label}</label>
      <input
        type="search"
        id={searchId}
        value={query}
        placeholder={
          kind === 'npc'
            ? 'Search residents'
            : kind === 'furniture'
              ? 'Search furniture'
              : kind === 'surface'
                ? 'Search finishes'
                : 'Search items'
        }
        onChange={(e) => {
          setQuery(e.target.value);
          setPage(0);
        }}
      />
      <div className="desk-catalog-choices">
        {matches.slice(shownPage * 24, (shownPage + 1) * 24).map((o) => (
          <button
            {...choiceProps?.(o.id)}
            key={o.id}
            type="button"
            className="desk-choice"
            disabled={disabled}
            aria-pressed={o.id === selected}
            onClick={() => onPick(o.id)}
          >
            {renderIcon ? (
              renderIcon(o.id)
            ) : (
              <Sprite kind={kind} id={o.id} size={kind === 'furniture' ? 42 : 32} />
            )}
            <span>{o.name}</span>
          </button>
        ))}
      </div>
      {matches.length === 0 ? (
        <p role="status">No matches.</p>
      ) : (
        <div className="desk-catalog-pages">
          <span>
            {matches.length.toLocaleString()} {kind === 'npc' ? 'resident' : 'item'}{matches.length === 1 ? '' : 's'}
          </span>
          {pages > 1 && (
            <>
              <button
                type="button"
                disabled={shownPage === 0}
                onClick={() => setPage(shownPage - 1)}
              >
                Previous
              </button>
              <span aria-live="polite">
                {shownPage + 1} / {pages}
              </span>
              <button
                type="button"
                disabled={shownPage + 1 === pages}
                onClick={() => setPage(shownPage + 1)}
              >
                Next
              </button>
            </>
          )}
        </div>
      )}
    </section>
  );
}

export function SectionTitle({
  children,
  detail,
}: {
  children: React.ReactNode;
  detail?: React.ReactNode;
}) {
  return (
    <div className="desk-section-title">
      <h2>{children}</h2>
      {detail && <span>{detail}</span>}
    </div>
  );
}

export function npcName(id: number, npcs: NpcEncoding | null) {
  return npcs?.storedToNpc[500 + id - 1000]?.enName || 'Resident ' + id;
}
