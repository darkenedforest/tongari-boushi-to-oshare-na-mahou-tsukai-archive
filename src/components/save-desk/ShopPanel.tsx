import { useState } from 'react';
import { readShopListings, SHOP_MAX_PRICE, SHOP_MAX_QUANTITY, type ShopListing } from '../../lib/savefile/shop';
import { SectionTitle, Sprite, type PanelProps } from './shared';

type ListingFormProps = {
  listing: ShopListing;
  name: string;
  iid: number | null;
  commit: PanelProps['commit'];
  disabled: boolean;
};

function ListingForm({ listing, name, iid, commit, disabled }: ListingFormProps) {
  const [price, setPrice] = useState(String(listing.price));
  const [quantity, setQuantity] = useState(String(listing.quantity));
  const [busy, setBusy] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [error, setError] = useState('');
  const stockLabel = listing.counter ? 'Servings remaining' : 'Units remaining';
  const changed = Number(price) !== listing.price || Number(quantity) !== listing.quantity;
  return <form className="desk-card" onSubmit={async event => {
    event.preventDefault();
    if (busy || disabled || !changed) return;
    setBusy(true);
    setError('');
    try {
      const saved = await commit(name, [{
        kind: 'shop_listing', playerIndex: listing.playerIndex, setIndex: listing.setIndex,
        slotIndex: listing.slotIndex, itemStored: listing.itemStored, price: Number(price), quantity: Number(quantity),
      }]);
      if (!saved) setError('The listing could not be updated.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The listing could not be updated.');
    } finally {
      setBusy(false);
    }
  }}>
    <Sprite kind="item" id={iid} variant={listing.token[4]} size={48}/>
    <h3>{name}</h3>
    <label>Selling price (Ritch)
      <input type="number" required min={0} max={Math.max(SHOP_MAX_PRICE, listing.price)}
        step={100} value={price} onChange={e => setPrice(e.target.value)} disabled={disabled || busy}/>
    </label>
    <label>{stockLabel}
      <input type="number" required min={0} max={Math.max(SHOP_MAX_QUANTITY, listing.quantity)}
        step={1} value={quantity} onChange={e => setQuantity(e.target.value)} disabled={disabled || busy}/>
    </label>
    <button type="submit" disabled={disabled || busy || !changed}>Save listing</button>
    {listing.counter && (confirmRemove ? <div>
      <p>Remove {name} from this menu?</p>
      <button type="button" disabled={disabled || busy} onClick={async () => {
        setBusy(true);
        setError('');
        try {
          const saved = await commit('Remove ' + name, [{
            kind: 'shop_listing', action: 'remove_menu_item', playerIndex: listing.playerIndex,
            setIndex: listing.setIndex, slotIndex: listing.slotIndex, itemStored: listing.itemStored,
          }]);
          if (!saved) setError('The menu item could not be removed.');
        } catch (err) {
          setError(err instanceof Error ? err.message : 'The menu item could not be removed.');
        } finally {
          setBusy(false);
        }
      }}>Remove</button>
      <button type="button" onClick={() => setConfirmRemove(false)}>Cancel</button>
    </div> : <button type="button" disabled={disabled || busy}
      onClick={() => setConfirmRemove(true)}>Remove from menu</button>)}
    {error && <p role="alert">{error}</p>}
  </form>;
}

export default function ShopPanel({ bytes, player, encoding, lookups, commit, disabled }: PanelProps) {
  const listings = readShopListings(bytes, player);
  const [chosen, setChosen] = useState('');
  const key = (l: ShopListing) => [l.playerIndex, l.setIndex, l.slotIndex, l.itemStored].join('-');
  const selected = listings.find(l => key(l) === chosen) ?? listings[0];
  const iid = (l: ShopListing) => encoding?.storedToIid[l.itemStored] ?? null;
  const name = (l: ShopListing) => {
    const id = iid(l);
    return (id !== null && lookups?.items[id]) || 'Item ' + l.itemStored;
  };
  return <section>
    <SectionTitle>Shop</SectionTitle>
    {!selected ? <p>This player has no items listed for sale.</p> : <>
      {[0, 1].map(set => {
        const entries = listings.filter(l => l.setIndex === set);
        if (!entries.length) return null;
        return <section key={set}>
          <h3>{set === 0 ? 'Main shop' : 'Second shop'}</h3>
          {[false, true].map(counter => {
            const group = entries.filter(l => l.counter === counter);
            return group.length > 0 && <div key={String(counter)}>
              <h4>{counter ? 'Menu' : 'On display'}</h4>
              <div className="desk-catalog-choices">
                {group.map(l => <button type="button" key={key(l)} className="desk-choice" aria-pressed={key(l) === key(selected)}
                  onClick={() => setChosen(key(l))}>
                  <Sprite kind="item" id={iid(l)} variant={l.token[4]} size={36}/>
                  <span>{name(l)}<small>{l.price.toLocaleString()} Ritch · {l.quantity} left</small></span>
                </button>)}
              </div>
            </div>;
          })}
        </section>;
      })}
      <ListingForm key={key(selected) + '-' + selected.price + '-' + selected.quantity}
        listing={selected} name={name(selected)} iid={iid(selected)} commit={commit} disabled={disabled}/>
    </>}
  </section>;
}
