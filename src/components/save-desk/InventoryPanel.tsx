import { useMemo, useState } from 'react';
import {
  firstInventoryTarget, inventoryCatalogValue, inventoryItemLimit, planInventoryDrop, readInventory, stockroomTab,
  type InventoryContainer, type InventoryDragSource, type InventoryEdit, type InventoryLocation, type InventoryRecord,
} from '../../lib/savefile/inventory';
import { useDeskDrag } from './drag';
import { CatalogPicker, gridNavigation, SectionTitle, Sprite, type PanelProps } from './shared';
import './inventory-drag.css';

const names: Record<InventoryContainer, string> = {
  bag: 'Bag', chest: 'Chest', raw: 'Raw items', materials: 'Material', goods: 'Goods', dustbox: 'Town dustbox',
};
type StorageView = Exclude<InventoryContainer, 'bag'>;

function slotSource(player: number, container: InventoryContainer, r: InventoryRecord): InventoryDragSource | null {
  return r.storedValue === null ? null : {
    kind: 'slot', playerIndex: player, location: { container, slotIndex: r.slotIndex },
    stack: { storedValue: r.storedValue, metadata: r.metadata, quantity: r.quantity },
  };
}

function slotEdit(player: number, location: InventoryLocation, storedValue: number | null, quantity: number): InventoryEdit {
  const fields = { slotIndex: location.slotIndex, storedValue, quantity };
  if (location.container === 'dustbox') return { kind: 'dustbox_slot', ...fields };
  if (location.container === 'bag') return { kind: 'inventory_slot', playerIndex: player, ...fields };
  return { kind: 'storage_slot', container: location.container, playerIndex: player, ...fields };
}

function ItemDesk({ bytes, player, encoding, lookups, commit, disabled }: PanelProps) {
  const [storage, setStorage] = useState<StorageView>('chest');
  const [selected, select] = useState<InventoryLocation>({ container: 'bag', slotIndex: 0 });
  const [tapSource, arm] = useState<InventoryDragSource | null>(null);
  const [replacing, setReplacing] = useState(false);
  const [replacement, setReplacement] = useState<number | null>(null);
  const [message, say] = useState('');
  const bag = useMemo(() => readInventory(bytes, player, 'bag'), [bytes, player]);
  const stored = useMemo(() => readInventory(bytes, player, storage), [bytes, player, storage]);
  const record = (selected.container === 'bag' ? bag : stored)[selected.slotIndex];
  const iidFor = (value: number | null) => value === null ? null : encoding?.storedToIid[inventoryCatalogValue(value)] ?? null;
  const itemName = (value: number | null) => {
    const iid = iidFor(value);
    return value === null ? 'Empty' : (iid !== null && lookups?.items[iid]) || 'Item ' + value;
  };
  const valueOf = (s: InventoryDragSource) => s.kind === 'catalog' ? s.storedValue : s.stack.storedValue;
  const sourceLabel = (s: InventoryDragSource) =>
    itemName(valueOf(s)) + (s.kind === 'slot' && s.stack.quantity > 1 ? ' ×' + s.stack.quantity : '');
  const choices = useMemo(() => {
    if (!encoding?.ok || !lookups?.ok) return [];
    return Object.entries(lookups.items).flatMap(([key, name]) => {
      const id = Number(key), value = encoding.iidToStored[id];
      if (value === undefined || !name.trim() || /^(?:dummy|invalid id)$/i.test(name.trim())) return [];
      const fits = replacing
        ? inventoryItemLimit(value, selected.container)
        : (Object.keys(names) as InventoryContainer[]).some(container => inventoryItemLimit(value, container) > 0);
      return fits ? [{ id, name }] : [];
    }).sort((a, b) => a.name.localeCompare(b.name) || a.id - b.id);
  }, [encoding, lookups, replacing, selected.container]);

  function cancelPick() {
    arm(null); setReplacing(false); setReplacement(null); say('');
  }
  function inspect(at: InventoryLocation) {
    select(at);
    if (at.container !== 'bag') setStorage(at.container);
    cancelPick();
  }
  function destination(source: InventoryDragSource, key: string) {
    const [containerName, index] = key.split(':');
    const container = containerName === 'stockroom' ? stockroomTab(valueOf(source)) : containerName as InventoryContainer;
    if (!container || !Object.hasOwn(names, container)) return null;
    const to = index === 'auto'
      ? firstInventoryTarget(bytes, player, source, container)
      : { container, slotIndex: Number(index) };
    return to ? planInventoryDrop(bytes, player, source, to) : null;
  }
  async function drop(source: InventoryDragSource, key: string) {
    if (disabled) return;
    const plan = destination(source, key);
    if (!plan) {
      say(source.kind === 'catalog' ? 'Choose an empty slot or a matching stack with space.' : 'This slot cannot take that stack.');
      return;
    }
    const { container } = plan.edit.to;
    const label = plan.action + ' ' + sourceLabel(source) + ' · ' + names[container];
    if (!await commit(label, [plan.edit])) return;
    select({ container, slotIndex: plan.selectedAfter });
    if (container !== 'bag') setStorage(container);
    arm(previous => source.kind === 'catalog' && previous?.kind === 'catalog' ? previous : null);
    setReplacing(false); setReplacement(null); say('');
  }
  const drag = useDeskDrag<InventoryDragSource>({
    disabled, resetKey: player, label: sourceLabel,
    canDrop: (s, key) => !!destination(s, key), onDrop: drop,
    preview: s => <Sprite kind="item" id={iidFor(valueOf(s))} variant={s.kind === 'slot' ? s.stack.metadata[2] : 0} size={32} />,
  });
  async function put(value: number | null, quantity: number) {
    const text = value === null ? 'Clear' : value === record.storedValue ? 'Set quantity' : 'Replace item';
    if (await commit(text + ' · ' + names[selected.container] + ' · Slot ' + (selected.slotIndex + 1), [
      slotEdit(player, selected, value, quantity),
    ])) cancelPick();
  }
  function pickCatalog(iid: number) {
    const value = encoding?.iidToStored[iid];
    if (value === undefined) return;
    say('');
    if (replacing) {
      if (inventoryItemLimit(value, selected.container) === 1) void put(value, 1);
      else setReplacement(value);
    }
    else arm({ kind: 'catalog', storedValue: value });
  }
  function chooseStorage(container: StorageView) {
    setStorage(container); select({ container, slotIndex: 0 });
    setReplacing(false); setReplacement(null); say('');
  }
  function slotGrid(container: InventoryContainer, entries: InventoryRecord[]) {
    return <section className="item-desk-box" aria-label={names[container]}>
      <div className="desk-inventory-head">
        <h3>{names[container]}</h3>
        <span>{entries.filter(r => r.storedValue !== null).length} / {entries.length}</span>
      </div>
      <div className={'desk-slots ' + (container === 'bag' ? 'bag' : 'stockroom')}
        role="group" aria-label={names[container] + ' slots. Use arrow keys to navigate.'}
        onKeyDown={e => gridNavigation(e, i => {
          select({ container, slotIndex: i });
          setReplacing(false); setReplacement(null);
        })}>
        {entries.map(r => {
          const { slotIndex, storedValue } = r;
          const to = { container, slotIndex }, key = container + ':' + slotIndex;
          const source = slotSource(player, container, r);
          const chosen = selected.container === container && selected.slotIndex === slotIndex;
          const label = 'Slot ' + (slotIndex + 1) + ', ' + itemName(storedValue) + (source ? ', quantity ' + r.quantity : '');
          return <button type="button" key={slotIndex} className={'desk-slot ' + (source ? '' : 'empty')}
            {...(source && !disabled ? drag.sourceProps(source) : {})} {...drag.targetProps(key)}
            aria-pressed={chosen} aria-label={label} title={label}
            tabIndex={chosen || (selected.container !== container && slotIndex === 0) ? 0 : -1}
            onClick={() => {
              if (tapSource?.kind === 'slot' && tapSource.location.container === container && tapSource.location.slotIndex === slotIndex) cancelPick();
              else if (tapSource && !disabled) void drop(tapSource, key);
              else inspect(to);
            }}>
            {storedValue === null
              ? <span className="desk-empty-mark" aria-hidden="true">+</span>
              : <Sprite kind="item" id={iidFor(storedValue)} variant={r.metadata[2]} size={32} />}
            {r.quantity > 1 && <span className="desk-quantity">×{r.quantity}</span>}
          </button>;
        })}
      </div>
    </section>;
  }

  const draftValue = replacing && replacement !== null ? replacement : record.storedValue;
  const same = draftValue === record.storedValue;
  const limit = draftValue === null ? 0 : inventoryItemLimit(draftValue, selected.container, same ? record.metadata : undefined);
  const currentSource = slotSource(player, selected.container, record);
  return <div {...drag.rootProps} className="item-desk" onKeyDown={e => {
    if (e.key === 'Escape') cancelPick();
  }}>
    <SectionTitle>Inventory</SectionTitle>
    <div className="item-desk-nav">
      <div className="desk-switchers" aria-label="Inventory container">
        <button type="button" aria-pressed={selected.container === 'bag'} {...drag.targetProps('bag:auto')}
          onClick={() => { select({ container: 'bag', slotIndex: 0 }); setReplacing(false); setReplacement(null); }}>Bag</button>
        <button type="button" aria-pressed={selected.container === 'chest'} {...drag.targetProps('chest:auto')} onClick={() => chooseStorage('chest')}>Chest</button>
        <button type="button" aria-pressed={['raw', 'materials', 'goods'].includes(selected.container)}
          {...drag.targetProps('stockroom:auto')}
          onClick={() => chooseStorage(['raw', 'materials', 'goods'].includes(storage) ? storage : 'raw')}>Shop stockroom</button>
        <button type="button" aria-pressed={selected.container === 'dustbox'} {...drag.targetProps('dustbox:auto')}
          onClick={() => chooseStorage('dustbox')}>Town dustbox</button>
      </div>
      <div className="desk-switchers item-desk-tabs" aria-label="Shop stockroom">
        {(['raw', 'materials', 'goods'] as const).map(c =>
          <button type="button" key={c} aria-pressed={storage === c} {...drag.targetProps(c + ':auto')}
            onClick={() => chooseStorage(c)}>{names[c]}</button>)}
      </div>
    </div>
    <div className="item-desk-work">
      <div className="item-desk-inventories">
        {slotGrid('bag', bag)}
        {slotGrid(storage, stored)}
        <section className="desk-selection item-desk-selection" aria-label="Selected slot">
          <Sprite kind="preview" id={iidFor(draftValue)} variant={same ? record.metadata[2] : 0} size={72} />
          <div className="item-desk-details">
            <small>{names[selected.container]} · Slot {selected.slotIndex + 1}</small>
            <h3>{itemName(draftValue)}</h3>
            {limit > 1 && <div className="item-desk-amount">
              <span>Quantity</span>
              <div className="item-desk-count" role="group" aria-label="Quantity">
              {Array.from({ length: limit }, (_, i) => i + 1).map(n =>
                <button type="button" key={n} aria-label={'Quantity ' + n}
                  aria-pressed={same && n === record.quantity} data-filled={same && n <= record.quantity || undefined} disabled={disabled}
                  onClick={() => { if (!same || n !== record.quantity) void put(draftValue, n); }}>{n}</button>)}
              </div>
            </div>}
            <div className="desk-row-actions">
              {currentSource && !replacing && <button type="button" disabled={disabled} onClick={() => {arm(currentSource); say('');}}>Move stack</button>}
              {!replacing && <button type="button" disabled={disabled || !encoding?.ok} onClick={() => { cancelPick(); setReplacing(true); }}>
                {record.storedValue === null ? 'Add item' : 'Replace item'}
              </button>}
              {record.storedValue !== null && !replacing &&
                <button type="button" disabled={disabled} onClick={() => void put(null, 0)}>Clear slot</button>}
            </div>
          </div>
        </section>
      </div>
      <aside className="item-desk-catalog">
        <CatalogPicker label="Item catalog" kind="item" options={choices}
          selected={iidFor(replacing ? replacement : tapSource?.kind === 'catalog' ? tapSource.storedValue : null)}
          disabled={disabled} onPick={pickCatalog}
          choiceProps={id => {
            const value = encoding?.iidToStored[id];
            return value === undefined ? {} : drag.sourceProps({kind: 'catalog', storedValue: value});
          }} />
      </aside>
    </div>
    {(tapSource || replacing || message) &&
      <div className="item-desk-held" role="status">
        {tapSource && <Sprite kind="item" id={iidFor(valueOf(tapSource))} size={32}
          variant={tapSource.kind === 'slot' ? tapSource.stack.metadata[2] : 0} />}
        <span>{message || (tapSource ? 'Choose a slot for ' + sourceLabel(tapSource) + '.' :
          replacement === null ? 'Choose an item for this slot.' : limit > 1 ? 'Choose its quantity.' : 'Confirm the item above.')}</span>
        <button type="button" onClick={cancelPick}>Cancel</button>
      </div>}
    {drag.feedback}
  </div>;
}

export default function InventoryPanel(props: PanelProps) {
  return <ItemDesk key={props.player} {...props} />;
}
