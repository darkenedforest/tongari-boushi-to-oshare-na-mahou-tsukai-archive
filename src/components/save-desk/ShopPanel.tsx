import { useMemo, useState } from 'react';
import { SHOP_MAX_PRICE, SHOP_MAX_QUANTITY, type ShopListing } from '../../lib/savefile/shop';
import {
  makeShopTransfer,
  readShopBoard,
  shopDropProblem,
  type ShopDestination,
  type ShopSource,
} from '../../lib/savefile/shopTransfers';
import { useDeskDrag } from './drag';
import { SectionTitle, Sprite, type PanelProps } from './shared';
import { saveIcon } from '../../lib/savefile/visuals';
import './shop-drag.css';

type Held = { source: ShopSource; copy: boolean; stamp: string; auto?: boolean };
const cash = (n: number) => n.toLocaleString();
const sourceId = (s: ShopSource) => s.token[0] | (s.token[1] << 8);
const slotKey = (t: ShopDestination) =>
  t.kind === 'countertop' ? 'shelf-' + t.x + '-' + t.y : t.kind + '-' + t.index;
const destinationFor = (l: ShopListing): ShopDestination =>
  l.counter ? { kind: 'menu', index: l.slotIndex - 15 } : { kind: 'display', index: l.slotIndex };

function PriceDesk({
  listing,
  name,
  iid,
  disabled,
  commit,
  pick,
}: {
  listing: ShopListing;
  name: string;
  iid: number | null;
  disabled: boolean;
  commit: PanelProps['commit'];
  pick: (copy: boolean) => void;
}) {
  const [exact, setExact] = useState(false);
  const [price, setPrice] = useState(String(listing.price));
  const [quantity, setQuantity] = useState(String(listing.quantity));
  const [remove, setRemove] = useState(false);
  const [error, setError] = useState('');
  const stockLabel = listing.counter ? 'Servings' : 'Stock';
  const target = {
    kind: 'shop_listing' as const,
    playerIndex: listing.playerIndex,
    setIndex: listing.setIndex,
    slotIndex: listing.slotIndex,
    itemStored: listing.itemStored,
  };
  async function change(p: number, q: number) {
    if (disabled || (listing.price === p && listing.quantity === q)) return;
    setError('');
    if (!(await commit('Update ' + name, [{ ...target, price: p, quantity: q }])))
      setError('The listing could not be updated.');
  }
  return (
    <section className="shop-register" aria-label={name + ' listing'}>
      <div className="shop-register-item">
        <Sprite
          kind={saveIcon('preview', iid, listing.token[4]) ? 'preview' : 'item'}
          id={iid}
          variant={listing.token[4]}
          size={72}
        />
        <h3>{name}</h3>
      </div>
      <div className="shop-register-values">
        <div className="shop-stepper">
          <span>Price</span>
          <button
            type="button"
            aria-label="Decrease price by 100 Ritch"
            disabled={disabled || listing.price < 100}
            onClick={() =>
              void change(
                listing.price > SHOP_MAX_PRICE ? SHOP_MAX_PRICE : listing.price - 100,
                listing.quantity,
              )
            }
          >
            −
          </button>
          <output>
            {cash(listing.price)} <small>Ritch</small>
          </output>
          <button
            type="button"
            aria-label="Increase price by 100 Ritch"
            disabled={disabled || listing.price >= SHOP_MAX_PRICE}
            onClick={() => void change(listing.price + 100, listing.quantity)}
          >
            +
          </button>
        </div>
        <div className="shop-stepper">
          <span>{stockLabel}</span>
          <button
            type="button"
            aria-label={'Decrease ' + stockLabel.toLowerCase()}
            disabled={disabled || listing.quantity === 0}
            onClick={() =>
              void change(
                listing.price,
                listing.quantity > SHOP_MAX_QUANTITY ? SHOP_MAX_QUANTITY : listing.quantity - 1,
              )
            }
          >
            −
          </button>
          <output>{listing.quantity}</output>
          <button
            type="button"
            aria-label={'Increase ' + stockLabel.toLowerCase()}
            disabled={disabled || listing.quantity >= SHOP_MAX_QUANTITY}
            onClick={() => void change(listing.price, listing.quantity + 1)}
          >
            +
          </button>
        </div>
        <div className="shop-actions">
          <button type="button" disabled={disabled} onClick={() => pick(false)}>
            Move
          </button>
          <button type="button" disabled={disabled} onClick={() => pick(true)}>
            Copy
          </button>
          <button type="button" aria-expanded={exact} onClick={() => setExact(!exact)}>
            Exact values
          </button>
          {listing.counter && (
            <button type="button" disabled={disabled} onClick={() => setRemove(!remove)}>
              Remove from menu
            </button>
          )}
        </div>
        {exact && (
          <form
            className="shop-exact"
            onSubmit={(e) => {
              e.preventDefault();
              void change(Number(price), Number(quantity));
            }}
          >
            <label>
              Selling price (Ritch)
              <input
                type="number"
                required
                min={0}
                max={Math.max(listing.price, SHOP_MAX_PRICE)}
                step={100}
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                disabled={disabled}
              />
            </label>
            <label>
              {listing.counter ? 'Servings remaining' : 'Units remaining'}
              <input
                type="number"
                required
                min={0}
                max={Math.max(listing.quantity, SHOP_MAX_QUANTITY)}
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                disabled={disabled}
              />
            </label>
            <button
              type="submit"
              disabled={
                disabled || (Number(price) === listing.price && Number(quantity) === listing.quantity)
              }
            >
              Save listing
            </button>
          </form>
        )}
        {remove && (
          <div className="shop-actions">
            <span>Remove {name}?</span>
            <button
              type="button"
              disabled={disabled}
              onClick={() => void commit('Remove ' + name, [{ ...target, action: 'remove_menu_item' }])}
            >
              Remove
            </button>
            <button type="button" onClick={() => setRemove(false)}>
              Cancel
            </button>
          </div>
        )}
        {error && <p role="alert">{error}</p>}
      </div>
    </section>
  );
}

export default function ShopPanel(props: PanelProps) {
  const { bytes, player } = props;
  const [chosen, setChosen] = useState(0);
  const boards = useMemo(
    () => [readShopBoard(bytes, player, 0), readShopBoard(bytes, player, 1)],
    [bytes, player],
  );
  const board = boards[chosen].active ? boards[chosen] : boards.find((b) => b.active);
  return (
    <section>
      <SectionTitle>Shop</SectionTitle>
      {!board ? (
        <p>This player has no registered shop displays.</p>
      ) : (
        <>
          {boards.filter((b) => b.active).length > 1 && (
            <div className="shop-tabs" aria-label="Shop">
              {boards.map((b, i) => (
                <button key={i} type="button" aria-pressed={board.set === i} onClick={() => setChosen(i)}>
                  {i === 0 ? 'Main shop' : 'Second shop'}
                </button>
              ))}
            </div>
          )}
          <ShopCounter key={player + '-' + board.set} {...props} board={board} />
        </>
      )}
    </section>
  );
}

function ShopCounter({
  bytes,
  board,
  encoding,
  lookups,
  commit,
  disabled,
}: PanelProps & { board: ReturnType<typeof readShopBoard> }) {
  const [selected, setSelected] = useState<number | null>(null);
  const [armed, setArmed] = useState<Held | null>(null);
  const [problem, setProblem] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const [filter, setFilter] = useState<'products' | 'recipes'>('products');
  const entries = [...board.displays, ...board.menu.filter((l): l is ShopListing => l !== null)];
  const current = entries.find((l) => l.slotIndex === selected) ?? entries[0];
  const iid = (id: number) => encoding?.storedToIid[id] ?? null;
  function name(id: number) {
    const item = iid(id);
    return (item !== null && lookups?.items[item]) || 'Item ' + id;
  }
  const label = (p: Held) => (p.auto ? '' : p.copy ? 'Copy ' : 'Move ') + name(sourceId(p.source));
  function copies(p: Held, target: ShopDestination) {
    if (p.copy || p.source.origin.kind !== 'listing') return true;
    return !!p.auto && p.source.origin.index >= 15 !== (target.kind === 'menu');
  }
  const using = armed?.stamp === board.stamp ? armed : null;
  const destinations: ShopDestination[] = [
    ...board.displays.map(destinationFor),
    ...board.openCounters.map((p) => ({ kind: 'countertop' as const, x: p.x, y: p.y })),
    ...board.menu.map((_, index) => ({ kind: 'menu' as const, index })),
  ];
  const targets = new Map(destinations.map((t) => [slotKey(t), t]));
  function held(source: ShopSource, copy: boolean, auto = false): Held {
    return { source, copy, auto, stamp: board.stamp };
  }
  function issue(payload: Held, target: ShopDestination) {
    return payload.stamp === board.stamp
      ? shopDropProblem(bytes, board, payload.source.origin, target, copies(payload, target))
      : 'The shop changed. Select the product again.';
  }
  async function drop(payload: Held, key: string) {
    const target = targets.get(key);
    if (!target || disabled) return;
    const why = issue(payload, target);
    if (why) {
      setProblem(why);
      return;
    }
    const copy = copies(payload, target);
    const occupied = target.kind === 'display' || (target.kind === 'menu' && board.menu[target.index]);
    const verb = copy ? (occupied ? 'Restock ' : 'Copy ') : 'Move ';
    const edit = makeShopTransfer(bytes, board, payload.source, target, copy);
    const ok = await commit(verb + name(sourceId(payload.source)), [edit]);
    if (ok) {
      setArmed(null);
      setProblem('');
      if (target.kind === 'menu') setSelected(15 + target.index);
      else if (!copy && payload.source.origin.kind === 'listing') setSelected(payload.source.origin.index);
    }
  }
  const drag = useDeskDrag<Held>({
    disabled,
    resetKey: board.stamp,
    label,
    canDrop: (p, k) => {
      const t = targets.get(k);
      return !!t && !issue(p, t);
    },
    onDrop: drop,
    preview: (p) => (
      <Sprite kind="item" id={iid(sourceId(p.source))} variant={p.source.token[4]} size={36} />
    ),
  });
  const pointing = drag.active ?? using;
  const sourceFor = (index: number) =>
    board.sources.find((s) => s.origin.kind === 'listing' && s.origin.index === index)!;
  function tile(target: ShopDestination, listing: ShopListing | null, caption: string, support?: number) {
    const key = slotKey(target);
    const source = listing ? sourceFor(listing.slotIndex) : null;
    const desc = listing ? name(listing.itemStored) : caption;
    const why = pointing ? issue(pointing, target) : null;
    return (
      <button
        key={key}
        type="button"
        className={'shop-tile ' + (listing ? 'filled' : 'vacant')}
        {...drag.targetProps(key)}
        {...(source ? drag.sourceProps(held(source, false, true)) : {})}
        aria-pressed={listing ? current?.slotIndex === listing.slotIndex : undefined}
        aria-disabled={disabled || !!why || (!listing && !pointing)}
        aria-label={
          listing
            ? desc +
              ', ' +
              caption +
              ', ' +
              cash(listing.price) +
              ' Ritch, ' +
              listing.quantity +
              ' remaining'
            : caption
        }
        title={why || caption}
        onClick={() => {
          if (disabled) return;
          if (using) {
            if (
              !using.copy &&
              source &&
              using.source.origin.kind === 'listing' &&
              listing?.slotIndex === using.source.origin.index
            ) {
              setArmed(null);
              setProblem('');
              return;
            }
            void drop(using, key);
            return;
          }
          if (listing && source) {
            setSelected(listing.slotIndex);
            pickPayload(held(source, false, true));
          } else
            setProblem(
              target.kind === 'menu'
                ? 'Choose a recipe to copy here.'
                : 'Choose a product to put on this counter.',
            );
        }}
      >
        {listing ? (
          <>
            <Sprite kind="item" id={iid(listing.itemStored)} variant={listing.token[4]} size={44} />
            <span className="shop-product-name">{desc}</span>
            <span className="shop-ticket">
              <b>{cash(listing.price)}</b> Ritch <span>×{listing.quantity}</span>
            </span>
          </>
        ) : (
          <>
            {support !== undefined ? (
              <Sprite kind="furniture" id={iid(support)} size={34} />
            ) : (
              <span className="shop-empty-mark" aria-hidden="true">
                +
              </span>
            )}
            <span>{target.kind === 'menu' ? 'Empty slot' : 'Open counter'}</span>
          </>
        )}
      </button>
    );
  }
  const choices = useMemo(() => {
    const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const seen = new Set<string>();
    return board.sources.filter((source) => {
      if (filter === 'recipes' && !source.recipe) return false;
      const id = sourceId(source),
        catalogId = encoding?.storedToIid[id];
      const text = (
        (catalogId === undefined ? '' : (lookups?.items[catalogId] ?? '')) +
        ' ' +
        id
      ).toLowerCase();
      if (!terms.every((term) => text.includes(term))) return false;
      const key = [...source.token, source.price, source.quantity].join(',');
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [board.sources, query, filter, encoding, lookups]);
  const lastPage = Math.max(0, Math.ceil(choices.length / 16) - 1),
    shownPage = Math.min(page, lastPage);
  function pickPayload(p: Held) {
    setArmed(p);
    setProblem('');
  }
  return (
    <div
      {...drag.rootProps}
      className="shop-workspace"
      onKeyDown={(e) => {
        if (e.key === 'Escape' && armed) {
          setArmed(null);
          setProblem('');
        }
      }}
    >
      <div className="shop-board">
        <section className="shop-goods">
          <h3>Display counter</h3>
          <div className="shop-tickets">
            {board.displays.map((l) =>
              tile(destinationFor(l), l, 'Display at column ' + l.x + ', row ' + l.y),
            )}
            {board.openCounters.map((p) =>
              tile(
                { kind: 'countertop', x: p.x, y: p.y },
                null,
                'Open counter at column ' + p.x + ', row ' + p.y,
                p.support,
              ),
            )}
          </div>
          {!board.displays.length && !board.openCounters.length && <p>No display space is available.</p>}
        </section>
        <section className="shop-menu">
          <h3>Menu board</h3>
          <div className="shop-tickets">
            {board.menu.map((l, i) => tile({ kind: 'menu', index: i }, l, 'Menu slot ' + (i + 1)))}
          </div>
        </section>
      </div>
      {using && (
        <div className="shop-pick" role="status">
          <span>{label(using)}. Choose a destination.</span>
          <button
            type="button"
            onClick={() => {
              setArmed(null);
              setProblem('');
            }}
          >
            Cancel
          </button>
        </div>
      )}
      {drag.active && drag.over && targets.get(drag.over) && (
        <p role="status" className="shop-pick">
          {issue(drag.active, targets.get(drag.over)!) ||
            (copies(drag.active, targets.get(drag.over)!) ? 'Copy or restock here' : 'Move here')}
        </p>
      )}
      {problem && (
        <p role="status" className="shop-problem">
          {problem}
        </p>
      )}
      {current && (
        <PriceDesk
          key={[current.slotIndex, current.itemStored, current.price, current.quantity].join('-')}
          listing={current}
          name={name(current.itemStored)}
          iid={iid(current.itemStored)}
          commit={commit}
          disabled={disabled}
          pick={(copy) => pickPayload(held(sourceFor(current.slotIndex), copy))}
        />
      )}
      <section className="shop-stock">
        <h3>Stock catalog</h3>
        <div className="shop-stock-tools">
          <div className="shop-tabs" aria-label="Stock choices">
            <button
              type="button"
              aria-pressed={filter === 'products'}
              onClick={() => {
                setFilter('products');
                setPage(0);
              }}
            >
              Products
            </button>
            <button
              type="button"
              aria-pressed={filter === 'recipes'}
              onClick={() => {
                setFilter('recipes');
                setPage(0);
              }}
            >
              Recipes
            </button>
          </div>
          <input
            type="search"
            aria-label="Search shop stock"
            placeholder={filter === 'recipes' ? 'Search recipes' : 'Search products'}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(0);
            }}
          />
        </div>
        <div className="shop-library">
          {choices.slice(shownPage * 16, (shownPage + 1) * 16).map((s) => {
            const p = held(s, true),
              id = sourceId(s);
            return (
              <button
                type="button"
                key={JSON.stringify(s.origin)}
                {...drag.sourceProps(p)}
                disabled={disabled}
                aria-pressed={
                  !!using && using.copy && JSON.stringify(using.source.origin) === JSON.stringify(s.origin)
                }
                aria-label={'Copy ' + name(id)}
                onClick={() => pickPayload(p)}
              >
                <Sprite kind="item" id={iid(id)} variant={s.token[4]} size={32} />
                <span>
                  {name(id)}
                  <small>
                    {s.label === 'recipe' || s.label === 'product' ? 'Standard · ' : ''}
                    {cash(s.price)} Ritch · ×{s.quantity}
                  </small>
                </span>
              </button>
            );
          })}
        </div>
        {lastPage > 0 && (
          <nav className="shop-pager" aria-label="Catalog pages">
            <button type="button" disabled={!shownPage} onClick={() => setPage(shownPage - 1)}>
              Previous
            </button>
            <span>
              {shownPage + 1} / {lastPage + 1}
            </span>
            <button type="button" disabled={shownPage === lastPage} onClick={() => setPage(shownPage + 1)}>
              Next
            </button>
          </nav>
        )}
        {!choices.length && (
          <p>{query ? 'No matching stock.' : 'No prepared items are available to copy.'}</p>
        )}
      </section>
      {drag.feedback}
    </div>
  );
}
