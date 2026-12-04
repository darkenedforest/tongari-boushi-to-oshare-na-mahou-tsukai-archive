import { useEffect, useMemo, useState } from 'react';
import {
  inventoryCatalogValue,
  inventoryItemLimit,
  readInventory,
  type InventoryContainer,
} from '../../lib/savefile/inventory';
import { CatalogPicker, gridNavigation, SectionTitle, Sprite, type PanelProps } from './shared';

const containers: { id: InventoryContainer; name: string }[] = [
  { id: 'bag', name: 'Bag' },
  { id: 'chest', name: 'Chest' },
  { id: 'raw', name: 'Raw items' },
  { id: 'materials', name: 'Material' },
  { id: 'goods', name: 'Goods' },
  { id: 'dustbox', name: 'Town dustbox' },
];

export default function InventoryPanel({
  bytes,
  player,
  encoding,
  lookups,
  commit,
  disabled,
}: PanelProps) {
  const [container, setContainer] = useState<InventoryContainer>('bag');
  const [selected, setSelected] = useState(0);
  const [picking, setPicking] = useState(false);
  const records = useMemo(
    () => readInventory(bytes, player, container),
    [bytes, player, container],
  );
  const record = records[selected];
  const iidFor = (value: number) => encoding?.storedToIid[inventoryCatalogValue(value)] ?? null;
  const current = record.storedValue === null ? null : iidFor(record.storedValue);
  const [draft, setDraft] = useState<number | null>(current);
  const [qty, setQty] = useState(String(record.quantity || 1));
  useEffect(() => {
    setDraft(current);
    setQty(String(record.quantity || 1));
    setPicking(false);
  }, [container, player, selected, current, record.quantity, record.storedValue]);
  const choices = useMemo(() => {
    if (!encoding?.ok || !lookups?.ok) return [];
    return Object.entries(lookups.items)
      .flatMap(([k, name]) => {
        const id = Number(k),
          stored = encoding.iidToStored[id];
        return stored !== undefined &&
          name.trim() &&
          !/^(?:dummy|invalid id)$/i.test(name.trim()) &&
          inventoryItemLimit(stored, container) > 0
          ? [{ id, name }]
          : [];
      })
      .sort((a, b) => a.name.localeCompare(b.name) || a.id - b.id);
  }, [encoding, lookups, container]);
  const stored =
    draft === null
      ? undefined
      : draft === current && record.storedValue !== null
        ? record.storedValue
        : encoding?.iidToStored[draft];
  const limit =
    stored === undefined
      ? 0
      : inventoryItemLimit(
          stored,
          container,
          stored === record.storedValue ? record.metadata : undefined,
        );
  const title = containers.find((c) => c.id === container)!.name;
  const nameOf = (id: number | null, token: number | null) =>
    id === null ? (token === null ? 'Empty' : 'Item ' + token) : lookups?.items[id] || 'Item ' + id;
  async function put(value: number | null, quantity: number) {
    const fields = { slotIndex: selected, storedValue: value, quantity };
    const op =
      container === 'dustbox'
        ? { kind: 'dustbox_slot' as const, ...fields }
        : container === 'bag'
          ? { kind: 'inventory_slot' as const, playerIndex: player, ...fields }
          : { kind: 'storage_slot' as const, container, playerIndex: player, ...fields };
    const ok = await commit(title + ' · Slot ' + (selected + 1), [op]);
    if (ok) setPicking(false);
  }
  return (
    <>
      <SectionTitle>Inventory</SectionTitle>
      <div className="desk-switchers" aria-label="Inventory container">
        {(
          [
            { id: 'bag', name: 'Bag' },
            { id: 'chest', name: 'Chest' },
            { id: 'raw', name: 'Shop stockroom' },
            { id: 'dustbox', name: 'Town dustbox' },
          ] as const
        ).map((c) => (
          <button
            key={c.id}
            type="button"
            aria-pressed={
              c.id === container ||
              (c.id === 'raw' && (container === 'materials' || container === 'goods'))
            }
            onClick={() => {
              setSelected(0);
              setContainer(c.id);
            }}
          >
            {c.name}
          </button>
        ))}
      </div>
      {(container === 'raw' || container === 'materials' || container === 'goods') && (
        <div className="desk-switchers" aria-label="Shop stockroom">
          {containers
            .filter((c) => c.id === 'raw' || c.id === 'materials' || c.id === 'goods')
            .map((c) => (
              <button
                type="button"
                key={c.id}
                aria-pressed={container === c.id}
                onClick={() => {
                  setSelected(0);
                  setContainer(c.id);
                }}
              >
                {c.name}
              </button>
            ))}
        </div>
      )}
      <div className="desk-inventory-head">
        <h3>{title}</h3>
        <span>
          {records.filter((r) => r.storedValue !== null).length} / {records.length} slots
        </span>
      </div>
      <div
        className={'desk-slots ' + (container === 'bag' ? 'bag' : 'stockroom')}
        role="group"
        aria-label={title + ' slots. Use arrow keys to navigate.'}
        onKeyDown={(e) => gridNavigation(e, setSelected)}
      >
        {records.map((r, i) => {
          const iid = r.storedValue === null ? null : iidFor(r.storedValue);
          const name = nameOf(iid, r.storedValue);
          const caption =
            'Slot ' +
            (i + 1) +
            ', ' +
            name +
            (r.storedValue !== null ? ', quantity ' + r.quantity : '');
          return (
            <button
              type="button"
              className={'desk-slot ' + (r.storedValue === null ? 'empty' : '')}
              key={i}
              aria-pressed={i === selected}
              title={caption}
              tabIndex={i === selected ? 0 : -1}
              aria-label={caption}
              onClick={() => setSelected(i)}
            >
              {r.storedValue === null ? (
                <span className="desk-empty-mark" aria-hidden="true">
                  +
                </span>
              ) : (
                <Sprite
                  kind="item"
                  id={iid}
                  variant={r.metadata[2]}
                  size={container === 'bag' ? 48 : 32}
                />
              )}
              {r.quantity > 1 && <span className="desk-quantity">×{r.quantity}</span>}
            </button>
          );
        })}
      </div>
      <section className="desk-selection">
        <div className="desk-selection-head">
          <div>
            <small>Slot {selected + 1}</small>
            <h3>{nameOf(current, record.storedValue)}</h3>
          </div>
          <div className="desk-row-actions">
            <button
              type="button"
              disabled={disabled || !encoding?.ok}
              onClick={() => setPicking(!picking)}
            >
              {picking
                ? 'Close catalog'
                : record.storedValue === null
                  ? 'Add item'
                  : 'Replace item'}
            </button>
            {record.storedValue !== null && (
              <button type="button" disabled={disabled} onClick={() => void put(null, 0)}>
                Clear slot
              </button>
            )}
          </div>
        </div>
        {picking && (
          <CatalogPicker
            label="Item catalog"
            kind="item"
            options={choices}
            selected={draft}
            disabled={disabled}
            onPick={(id) => {
              setDraft(id);
              const v = encoding?.iidToStored[id];
              const cap = v === undefined ? 1 : inventoryItemLimit(v, container);
              setQty(String(Math.min(Math.max(1, Number(qty) || 1), cap)));
            }}
          />
        )}
        {draft !== null && stored !== undefined && (
          <form
            className="desk-item-confirm"
            onSubmit={(e) => {
              e.preventDefault();
              void put(stored, limit === 1 ? 1 : Number(qty));
            }}
          >
            <Sprite
              kind="preview"
              id={draft}
              size={72}
              variant={stored === record.storedValue ? record.metadata[2] : 0}
            />
            <strong>{nameOf(draft, stored)}</strong>
            <label>
              Quantity
              <input
                type="number"
                inputMode="numeric"
                min={1}
                max={Math.max(1, limit)}
                step={1}
                required
                disabled={disabled || limit <= 1}
                value={limit === 1 ? '1' : qty}
                onChange={(e) => setQty(e.target.value)}
              />
            </label>
            <button
              type="submit"
              className="desk-apply"
              disabled={
                disabled ||
                limit === 0 ||
                (stored === record.storedValue && Number(qty) === record.quantity)
              }
            >
              Apply
            </button>
          </form>
        )}
        {record.storedValue !== null && current === null && (
          <p>This slot contains an item without a catalog entry.</p>
        )}
      </section>
    </>
  );
}
