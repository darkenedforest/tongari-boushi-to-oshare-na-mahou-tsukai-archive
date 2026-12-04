import { useEffect, useMemo, useState } from 'react';
import { readResidents } from '../../lib/savefile/residents';
import { CatalogPicker, SectionTitle, Sprite, npcName, type PanelProps } from './shared';

export default function ResidentsPanel({
  bytes,
  player,
  npcs,
  slot,
  commit,
  disabled,
}: PanelProps) {
  const residents = useMemo(() => readResidents(bytes), [bytes]);
  const people = useMemo(
    () =>
      Array.from({ length: 140 }, (_, i) => ({ id: 1000 + i, name: npcName(1000 + i, npcs) })).sort(
        (a, b) => a.name.localeCompare(b.name),
      ),
    [npcs],
  );
  const [view, setView] = useState<'town' | 'all'>('town');
  const first =
    residents.find((r) => r.npcId !== null && r.editable) ??
    residents.find((r) => r.npcId !== null);
  const [house, setHouse] = useState(first?.slotIndex ?? 0);
  const [picked, setPicked] = useState<number>(first?.npcId ?? 1000);
  const resident =
    view === 'town'
      ? residents.find((r) => r.slotIndex === house)
      : residents.find((r) => r.editable && r.npcId === picked);
  const id = view === 'town' ? (resident?.npcId ?? null) : picked;
  const name = id === null ? 'Empty home' : npcName(id, npcs);
  const [replacing, setReplacing] = useState(false);
  const [replacement, setReplacement] = useState<number | null>(null);
  const affinity =
    id !== null ? slot.npcRecords.find((r) => r.index === id - 1000)?.affinity : undefined;
  const currentFriend = resident?.friendship[player];
  const [friend, setFriend] = useState(String(currentFriend ?? 0));
  const [shop, setShop] = useState(String(affinity ?? 0));
  useEffect(() => {
    setFriend(String(currentFriend ?? 0));
    setShop(String(affinity ?? 0));
  }, [id, player, currentFriend, affinity, house]);
  useEffect(() => {
    setReplacing(false);
    setReplacement(null);
  }, [id, house, view]);
  const others = people.filter((p) => p.id !== id && !residents.some((r) => r.npcId === p.id));
  return (
    <>
      <SectionTitle>Residents</SectionTitle>
      <div className="desk-switchers">
        <button type="button" aria-pressed={view === 'town'} onClick={() => setView('town')}>
          Town residents
        </button>
        <button type="button" aria-pressed={view === 'all'} onClick={() => setView('all')}>
          All classmates
        </button>
      </div>
      {view === 'all' ? (
        <CatalogPicker
          label="Find a classmate"
          kind="npc"
          options={people}
          selected={picked}
          onPick={setPicked}
        />
      ) : (
        <div className="desk-residents" role="group" aria-label="Resident homes">
          {residents
            .filter((r) => r.editable && r.npcId !== null)
            .map((r) => (
              <button
                type="button"
                key={r.slotIndex}
                aria-pressed={r.slotIndex === house}
                onClick={() => setHouse(r.slotIndex)}
              >
                <Sprite kind="npc" id={r.npcId} size={36} />
                <span>{npcName(r.npcId!, npcs)}</span>
              </button>
            ))}
        </div>
      )}
      {id === null ? (
        <p className="desk-empty">No resident in this home.</p>
      ) : (
        <section className="desk-selection">
          <div className="desk-character-card">
            <Sprite kind="character" id={id} size={80} />
            <div>
              <h3>{name}</h3>
              <span>{resident ? 'Town resident' : 'Classmate'}</span>
            </div>
            {view === 'town' && resident?.editable && (
              <button type="button" disabled={disabled} onClick={() => setReplacing(!replacing)}>
                {replacing ? 'Close picker' : 'Change resident'}
              </button>
            )}
          </div>
          {replacing && resident && (
            <div className="desk-replacement">
              <p>The new resident keeps this house and its friendships.</p>
              <CatalogPicker
                label="Choose a new resident"
                kind="npc"
                options={others}
                selected={replacement}
                onPick={setReplacement}
              />
              {replacement !== null && (
                <div className="desk-confirm-row">
                  <span>
                    {name} → {npcName(replacement, npcs)}
                  </span>
                  <button
                    type="button"
                    className="desk-apply"
                    disabled={disabled}
                    onClick={() =>
                      void commit('Change resident', [
                        {
                          kind: 'resident_replace',
                          slotIndex: resident.slotIndex,
                          expectedId: id,
                          npcId: replacement,
                        },
                      ])
                    }
                  >
                    Apply resident
                  </button>
                </div>
              )}
            </div>
          )}
          <form
            className="desk-form-row desk-stat-form"
            onSubmit={(e) => {
              e.preventDefault();
              const changes: Parameters<typeof commit>[1] = [];
              if (resident?.editable && Number(friend) !== currentFriend)
                changes.push({
                  kind: 'resident_friendship',
                  slotIndex: resident.slotIndex,
                  expectedId: id,
                  playerIndex: player,
                  value: Number(friend),
                });
              if (affinity !== undefined && Number(shop) !== affinity)
                changes.push({ kind: 'npc_affinity', npcIndex: id - 1000, value: Number(shop) });
              void commit('Edit ' + name, changes);
            }}
          >
            {resident?.editable && currentFriend !== undefined && (
              <label>
                Friendship with this player
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={255}
                  required
                  value={friend}
                  disabled={disabled}
                  onChange={(e) => setFriend(e.target.value)}
                />
              </label>
            )}
            {affinity !== undefined && (
              <label>
                NPC affinity
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={100}
                  required
                  value={shop}
                  disabled={disabled}
                  onChange={(e) => setShop(e.target.value)}
                />
              </label>
            )}
            {((resident?.editable && Number(friend) !== currentFriend) ||
              (affinity !== undefined && Number(shop) !== affinity)) && (
              <button className="desk-apply" disabled={disabled}>
                Apply changes
              </button>
            )}
          </form>
        </section>
      )}
    </>
  );
}
