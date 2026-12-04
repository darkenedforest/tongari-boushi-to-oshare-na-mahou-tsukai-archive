import { useEffect, useId, useState, type CSSProperties } from 'react';
import {
  BANK_MAX,
  WALLET_MAX,
  WIZARD_LEVEL_MAX,
  WIZARD_RANK_NAMES,
  readPlayerCard,
} from '../../lib/savefile/regions';
import type { PendingEdit } from '../../lib/savefile/editor';
import { nameIssue } from '../../lib/savefile/names';
import {
  wizardLicense,
  readPlayerProgress,
  MEISTER_RANK_NAMES,
  MEISTER_LEVEL_MAX,
  DESIGNER_RANK_NAMES,
  LICENSE_TITLE_NAMES,
  WAND_NAMES,
} from '../../lib/savefile/progression';
import { GameArt, SectionTitle, Sprite, siteBase, type Commit, type PanelProps } from './shared';
import { useDeskDrag } from './drag';
import './player.css';

type Controls = { disabled: boolean; commit: Commit; player: number };
const EQUIPMENT = {
  title: { names: LICENSE_TITLE_NAMES, firstIid: 3284 },
  wand: { names: WAND_NAMES, firstIid: 636 },
};
type Gear = keyof typeof EQUIPMENT;
type GearChoice = { kind: Gear; value: number; player: number };
type Progress = ReturnType<typeof readPlayerProgress>;
const DENOMINATIONS = [1, 10, 100, 1_000, 10_000, 100_000] as const;

function Registration({
  name,
  shop,
  school,
  level,
  rank,
  player,
  disabled,
  commit,
}: Controls & {
  name: string;
  shop: string;
  school: string;
  level: number;
  rank: number;
}) {
  const [editing, setEditing] = useState(false);
  const [playerName, setPlayerName] = useState(name);
  const [shopName, setShopName] = useState(shop);
  const [schoolName, setSchoolName] = useState(school);
  useEffect(() => {
    setPlayerName(name);
    setShopName(shop);
    setSchoolName(school);
  }, [name, shop, school]);
  const messageId = useId();
  const playerIssue = playerName !== name ? nameIssue('player', playerName) : null;
  const schoolIssue = schoolName !== school ? nameIssue('school', schoolName) : null;
  const shopIssue = shopName !== shop ? nameIssue('shop', shopName) : null;
  function cancel() {
    setPlayerName(name);
    setShopName(shop);
    setSchoolName(school);
    setEditing(false);
  }

  return (
    <section className="player-register" aria-label="Registration">
      <div className="player-register-heading">
        <div className="player-reg-seal" aria-hidden="true">
          <GameArt name="quill-pen" />
        </div>
        <div>
          <h3>{name || 'Player ' + (player + 1)}</h3>
          <div className="player-reg-rank">
            {WIZARD_RANK_NAMES[rank] ?? 'Unknown rank'} · Level {level}
          </div>
          <dl className="player-signature">
            <dt>School</dt>
            <dd>{school || '—'}</dd>
            <dt>Shop</dt>
            <dd>{shop || '—'}</dd>
          </dl>
        </div>
        <button
          type="button"
          className="player-edit-name"
          disabled={disabled}
          onClick={() => (editing ? cancel() : setEditing(true))}
          aria-expanded={editing}
        >
          {editing ? 'Cancel' : 'Edit names'}
        </button>
      </div>
      {editing && (
        <form
          className="player-registration-form"
          onSubmit={async (e) => {
            e.preventDefault();
            if (playerIssue || schoolIssue || shopIssue) return;
            const edits: PendingEdit[] = [];
            if (playerName !== name)
              edits.push({ kind: 'player_name', playerIndex: player, value: playerName });
            if (shopName !== shop)
              edits.push({ kind: 'shop_name', playerIndex: player, value: shopName });
            if (schoolName !== school) edits.push({ kind: 'town_name', value: schoolName });
            if (edits.length && (await commit('Edit names', edits))) setEditing(false);
          }}
        >
          <label>
            Player name
            <input
              required
              aria-label="Player name"
              aria-invalid={Boolean(playerIssue)}
              aria-describedby={playerIssue ? messageId + '-player' : undefined}
              value={playerName}
              disabled={disabled}
              onChange={(e) => setPlayerName(e.target.value)}
            />
            {playerIssue && <small role="status" id={messageId + '-player'}>{playerIssue}</small>}
          </label>
          <label>
            School name
            <input
              aria-label="School name"
              aria-invalid={Boolean(schoolIssue)}
              aria-describedby={schoolIssue ? messageId + '-school' : undefined}
              value={schoolName}
              disabled={disabled}
              onChange={(e) => setSchoolName(e.target.value)}
            />
            {schoolIssue && <small role="status" id={messageId + '-school'}>{schoolIssue}</small>}
          </label>
          <label>
            Shop name
            <input
              aria-label="Shop name"
              aria-invalid={Boolean(shopIssue)}
              aria-describedby={shopIssue ? messageId + '-shop' : undefined}
              value={shopName}
              disabled={disabled}
              onChange={(e) => setShopName(e.target.value)}
            />
            {shopIssue && <small role="status" id={messageId + '-shop'}>{shopIssue}</small>}
          </label>
          <button
            className="desk-apply"
            disabled={
              disabled || Boolean(playerIssue || schoolIssue || shopIssue) ||
                (playerName === name && schoolName === school && shopName === shop)
            }
          >
            Apply names
          </button>
        </form>
      )}
    </section>
  );
}

function RitchLedger({
  wallet,
  bank,
  player,
  disabled,
  commit,
}: Controls & {
  wallet: number;
  bank: number;
}) {
  const [account, setAccount] = useState<'wallet' | 'bank'>('wallet');
  const [adding, setAdding] = useState(true);
  const [draft, setDraft] = useState({ wallet, bank });
  const [precise, setPrecise] = useState(false);
  const [exact, setExact] = useState('');
  useEffect(() => {
    setDraft({ wallet, bank });
    setPrecise(false);
  }, [wallet, bank]);
  const limit = account === 'wallet' ? WALLET_MAX : BANK_MAX;
  const changed = draft.wallet !== wallet || draft.bank !== bank;
  const exactValid = /^\d+$/.test(exact) && Number(exact) <= limit;
  function changeAccount(target: typeof account) {
    setAccount(target);
    setPrecise(false);
  }
  return (
    <section className="player-purse" aria-label="Ritch">
      <h3>Ritch</h3>
      <div className="player-accounts" role="group" aria-label="Choose an account">
        {(['wallet', 'bank'] as const).map((a) => (
          <button
            key={a}
            type="button"
            aria-pressed={account === a}
            disabled={disabled}
            onClick={() => changeAccount(a)}
          >
            <Sprite kind="item" id={a === 'wallet' ? 289 : 2342} size={36} />
            <span>
              <small>{a === 'wallet' ? 'Wallet' : 'Bank'}</small>
              <b aria-live={account === a ? 'polite' : undefined} aria-atomic="true">
                {draft[a].toLocaleString()}
              </b>{' '}
              <span className="player-unit">Ritch</span>
            </span>
          </button>
        ))}
      </div>
      <div className="player-coin-counter">
        <div className="player-purse-mode" role="group" aria-label="Balance adjustment">
          <button
            type="button"
            aria-pressed={adding}
            disabled={disabled}
            onClick={() => setAdding(true)}
          >
            Add
          </button>
          <button
            type="button"
            aria-pressed={!adding}
            disabled={disabled}
            onClick={() => setAdding(false)}
          >
            Remove
          </button>
        </div>
        <div className="player-coins" role="group" aria-label="Ritch denominations">
          {DENOMINATIONS.map((amount, i) => {
            const delta = adding ? amount : -amount;
            const next = draft[account] + delta;
            return (
              <button
                key={amount}
                type="button"
                disabled={disabled || next < 0 || next > limit}
                aria-label={
                  (adding ? 'Add ' : 'Remove ') +
                  amount.toLocaleString() +
                  ' Ritch ' +
                  (adding ? 'to ' : 'from ') +
                  account
                }
                onClick={() => {
                  setDraft((old) => ({
                    ...old,
                    [account]: Math.max(0, Math.min(limit, old[account] + delta)),
                  }));
                  setPrecise(false);
                }}
              >
                <Sprite kind="item" id={289 + i} size={24} />
                <span>{amount.toLocaleString()}</span>
              </button>
            );
          })}
        </div>
      </div>
      <div className="player-ledger-foot">
        <button
          type="button"
          className="player-link"
          disabled={disabled}
          aria-expanded={precise}
          onClick={() => {
            setExact(String(draft[account]));
            setPrecise(!precise);
          }}
        >
          {precise ? 'Close exact amount' : 'Set exact amount'}
        </button>
        {changed && (
          <button
            type="button"
            className="desk-apply"
            disabled={disabled}
            onClick={() => {
              const edits: PendingEdit[] = [];
              if (draft.wallet !== wallet)
                edits.push({ kind: 'ritch', playerIndex: player, value: draft.wallet });
              if (draft.bank !== bank)
                edits.push({ kind: 'bank', playerIndex: player, value: draft.bank });
              void commit('Edit Ritch', edits);
            }}
          >
            Apply balances
          </button>
        )}
      </div>
      {precise && (
        <form
          className="player-exact-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (!exactValid || disabled) return;
            setDraft((old) => ({ ...old, [account]: Number(exact) }));
            setPrecise(false);
          }}
        >
          <label>
            Exact {account} balance
            <input
              inputMode="numeric"
              type="text"
              value={exact}
              disabled={disabled}
              aria-invalid={!exactValid}
              onChange={(e) => setExact(e.target.value)}
            />
          </label>
          <button disabled={disabled || !exactValid}>Set amount</button>
          {!exactValid && <small role="status">Enter 0–{limit.toLocaleString()} Ritch.</small>}
        </form>
      )}
    </section>
  );
}

function Badge({ tier }: { tier: number }) {
  return tier > 0 ? (
    <img
      className="player-native-badge"
      src={siteBase + '/images/save-editor/license-badge-' + tier + '.png'}
      alt=""
      draggable={false}
    />
  ) : (
    <span className="player-badge-empty" aria-hidden="true">
      —
    </span>
  );
}

function Stepper({
  label,
  value,
  min,
  max,
  disabled,
  change,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  disabled: boolean;
  change: (value: number) => void;
}) {
  return (
    <div className="player-stepper" role="group" aria-label={label}>
      <button
        type="button"
        aria-label={'Decrease ' + label.toLowerCase()}
        disabled={disabled || value <= min}
        onClick={() => change(Math.min(max, Math.max(min, value - 1)))}
      >
        −
      </button>
      <span>
        <small>{label}</small>
        <strong>{value}</strong>
      </span>
      <button
        type="button"
        aria-label={'Increase ' + label.toLowerCase()}
        disabled={disabled || value >= max}
        onClick={() => change(Math.min(max, value + 1))}
      >
        +
      </button>
    </div>
  );
}

function WizardLicense({
  name,
  storedLevel,
  storedRank,
  player,
  disabled,
  commit,
}: Controls & {
  name: string;
  storedLevel: number;
  storedRank: number;
}) {
  const [level, setLevel] = useState(storedLevel);
  const [rank, setRank] = useState(storedRank);
  const [chooseRank, setChooseRank] = useState(false);
  useEffect(() => {
    setLevel(storedLevel);
    setRank(storedRank);
  }, [storedLevel, storedRank]);
  const card = wizardLicense(level);
  const rankName = WIZARD_RANK_NAMES[rank] ?? 'Unknown rank';
  const changed = level !== storedLevel || rank !== storedRank;
  return (
    <section className="player-license" aria-label="Wizard license card">
      <div className="player-license-head">
        <div>
          <span>Wizard license</span>
          <h3>{name || 'Player ' + (player + 1)}</h3>
        </div>
        <Badge tier={card.badgeTier} />
      </div>
      <div className="player-license-controls">
        <div className="player-rank-line">
          <div>
            <small>Wizard rank</small>
            <b>{rankName}</b>
          </div>
          <button
            type="button"
            disabled={disabled}
            aria-expanded={chooseRank}
            onClick={() => setChooseRank(!chooseRank)}
          >
            {chooseRank ? 'Close ranks' : 'Choose rank'}
          </button>
        </div>
        {chooseRank && (
          <div className="player-ranks" role="group" aria-label="Wizard ranks">
            {WIZARD_RANK_NAMES.map((label, i) => (
              <button
                key={label}
                type="button"
                aria-pressed={rank === i}
                disabled={disabled}
                onClick={() => {
                  setRank(i);
                  setChooseRank(false);
                }}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        <div className="player-level">
          <Stepper
            label="Wizard level"
            value={level}
            min={1}
            max={WIZARD_LEVEL_MAX}
            disabled={disabled}
            change={setLevel}
          />
          <div className="player-star-block">
            <div className="player-star-caption">
              <span>
                {card.stars} {card.stars === 1 ? 'star' : 'stars'}
              </span>
              {card.badgeTier > 0 && card.badgeTier < 5 && card.stars > 0 && (
                <button
                  type="button"
                  className="player-link"
                  disabled={disabled}
                  onClick={() => setLevel(card.badgeTier * 10)}
                >
                  Clear stars
                </button>
              )}
            </div>
            <div className="player-stars" role="group" aria-label="Wizard stars">
              {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
                <button
                  key={n}
                  type="button"
                  className={n <= card.stars ? 'filled' : ''}
                  aria-label={n + ' wizard ' + (n === 1 ? 'star' : 'stars')}
                  aria-pressed={n === card.stars}
                  disabled={disabled || (card.badgeTier === 5 ? n !== 10 : n === 10)}
                  onClick={() => setLevel(card.badgeTier === 5 ? 50 : card.badgeTier * 10 + n)}
                >
                  <Sprite kind="star" id={1} size={20} />
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="player-badges" role="group" aria-label="Wizard badge tiers">
          {[0, 1, 2, 3, 4, 5].map((tier) => (
            <button
              type="button"
              key={tier}
              disabled={disabled}
              aria-label={tier ? 'Wizard badge tier ' + tier : 'No wizard badge'}
              aria-pressed={card.badgeTier === tier}
              onClick={() => {
                // Preserve stars within the native range for the newly selected tier.
                setLevel(tier === 5 ? 50 : Math.max(1, tier * 10 + Math.min(9, card.stars)));
              }}
            >
              <Badge tier={tier} />
              <small>{tier ? 'Tier ' + tier : 'No badge'}</small>
            </button>
          ))}
        </div>
        {changed && (
          <button
            type="button"
            className="desk-apply"
            disabled={disabled}
            onClick={() => {
              const edits: PendingEdit[] = [];
              if (level !== storedLevel)
                edits.push({ kind: 'wizard_level', playerIndex: player, value: level });
              if (rank !== storedRank)
                edits.push({ kind: 'wizard_rank', playerIndex: player, value: rank });
              void commit('Edit wizard license', edits);
            }}
          >
            Apply license
          </button>
        )}
      </div>
    </section>
  );
}

function Equipment({
  progress,
  player,
  disabled,
  commit,
  visible,
}: Controls & { progress: Progress; visible: boolean }) {
  const [picker, setPicker] = useState<Gear | null>(null);
  const id = useId();
  function canEquip(source: GearChoice, target: string) {
    return (
      !disabled &&
      source.player === player &&
      source.kind === target &&
      Number.isInteger(source.value) &&
      source.value >= 0 &&
      source.value < EQUIPMENT[source.kind].names.length &&
      (target === 'title' ? progress.licenseTitleIndex : progress.wandType) !== null
    );
  }
  async function equip(source: GearChoice, target: string) {
    if (!canEquip(source, target)) return;
    const { kind, value } = source;
    if (
      await commit('Equip ' + EQUIPMENT[kind].names[value], [
        { kind: kind === 'title' ? 'license_title' : 'license_wand', playerIndex: player, value },
      ])
    ) {
      setPicker(null);
      requestAnimationFrame(() => document.getElementById(id + '-' + target)?.focus());
    }
  }
  const drag = useDeskDrag<GearChoice>({
    disabled: disabled || !visible,
    resetKey: player,
    label: (s) => EQUIPMENT[s.kind].names[s.value],
    onDrop: equip,
    canDrop: canEquip,
    preview: (s) => <Sprite kind="item" id={EQUIPMENT[s.kind].firstIid + s.value} size={38} />,
  });
  return (
    <section className="player-equipment" aria-label="License equipment">
      <h3>License equipment</h3>
      <div {...drag.rootProps}>
        <div className="desk-equipment player-slots">
          {(['title', 'wand'] as const).map((kind) => {
            const index = kind === 'title' ? progress.licenseTitleIndex : progress.wandType;
            const { names, firstIid } = EQUIPMENT[kind];
            return (
              <button
                {...drag.targetProps(kind)}
                key={kind}
                id={id + '-' + kind}
                type="button"
                disabled={disabled || index === null}
                aria-expanded={picker === kind}
                aria-controls={picker === kind ? id + '-choices' : undefined}
                onClick={() => setPicker(picker === kind ? null : kind)}
              >
                <Sprite kind="item" id={index === null ? null : firstIid + index} size={54} />
                <span>
                  <small>{kind === 'title' ? 'Title' : 'Wand'}</small>
                  <b>{index === null ? 'Unequipped' : names[index]}</b>
                  {kind === 'wand' && !progress.wandVisible && index !== null && (
                    <small>Hidden on license</small>
                  )}
                </span>
              </button>
            );
          })}
        </div>
        {picker && (
          <div
            id={id + '-choices'}
            role="group"
            aria-label={picker === 'title' ? 'Available titles' : 'Available wands'}
            className="desk-catalog-choices"
          >
            {EQUIPMENT[picker].names.map((name, index) => {
              const source: GearChoice = { kind: picker, value: index, player };
              return (
                <button
                  {...drag.sourceProps(source)}
                  key={name}
                  type="button"
                  className="desk-choice"
                  disabled={disabled}
                  aria-label={'Equip ' + name}
                  aria-pressed={
                    (picker === 'title' ? progress.licenseTitleIndex : progress.wandType) === index
                  }
                  onClick={() => void equip(source, picker)}
                >
                  <Sprite kind="item" id={EQUIPMENT[picker].firstIid + index} size={32} />
                  {name}
                </button>
              );
            })}
          </div>
        )}
        {drag.feedback}
      </div>
    </section>
  );
}

function Career({ progress, player, disabled, commit }: Controls & { progress: Progress }) {
  const [level, setLevel] = useState(progress.meisterLevel);
  const [designer, setDesigner] = useState(progress.designerRank);
  useEffect(() => {
    setLevel(progress.meisterLevel);
    setDesigner(progress.designerRank);
  }, [progress.meisterLevel, progress.designerRank]);
  const currentTier = Math.min(5, Math.floor(level / 10));
  return (
    <section className="player-career" aria-label="Shop and fashion">
      <h3>Shop &amp; fashion</h3>
      <div className="player-career-block">
        <div className="player-career-head">
          <div>
            <small>Meister rank</small>
            <strong>{MEISTER_RANK_NAMES[currentTier]}</strong>
          </div>
          <Stepper
            label="Meister level"
            min={0}
            max={MEISTER_LEVEL_MAX}
            value={level}
            disabled={disabled}
            change={setLevel}
          />
        </div>
        <div className="player-milestones" role="group" aria-label="Meister rank levels">
          {MEISTER_RANK_NAMES.map((name, i) => (
            <button
              type="button"
              key={name}
              aria-label={'Set Meister level ' + i * 10 + ', ' + name}
              aria-pressed={currentTier === i}
              disabled={disabled}
              onClick={() => setLevel(i * 10)}
            >
              <span>
                {i === 0 ? (
                  '0'
                ) : i === 5 ? (
                  <GameArt name="crown" />
                ) : (
                  <Sprite kind="star" id={1} size={18} />
                )}
              </span>
              {name}
            </button>
          ))}
        </div>
      </div>
      <div className="player-career-block">
        <div className="player-career-head">
          <div>
            <small>Designer rank</small>
            <strong>{DESIGNER_RANK_NAMES[designer] || 'Unknown rank'}</strong>
          </div>
        </div>
        <div className="player-milestones" role="group" aria-label="Designer ranks">
          {DESIGNER_RANK_NAMES.map((name, i) => (
            <button
              key={name}
              type="button"
              aria-label={name}
              aria-pressed={designer === i}
              disabled={disabled}
              onClick={() => setDesigner(i)}
            >
              <span>
                {i === 0 ? (
                  '0'
                ) : (
                  <>
                    <Sprite kind="star" id={1} size={17} />
                    {i}
                  </>
                )}
              </span>
              {name}
            </button>
          ))}
        </div>
      </div>
      {(level !== progress.meisterLevel || designer !== progress.designerRank) && (
        <button
          type="button"
          className="desk-apply"
          disabled={disabled}
          onClick={() => {
            const edits: PendingEdit[] = [];
            if (level !== progress.meisterLevel)
              edits.push({ kind: 'meister_level', playerIndex: player, value: level });
            if (designer !== progress.designerRank)
              edits.push({ kind: 'designer_rank', playerIndex: player, value: designer });
            void commit('Edit shop and fashion progress', edits);
          }}
        >
          Apply progress
        </button>
      )}
    </section>
  );
}

export default function PlayerPanel({ slot, bytes, player, commit, disabled }: PanelProps) {
  const [section, setSection] = useState<'profile' | 'license' | 'career'>('profile');
  const record = slot.playerRecords[player];
  if (!record?.exists || record.blank) {
    return (
      <>
        <SectionTitle>Player</SectionTitle>
        <p>No saved character in this slot.</p>
      </>
    );
  }
  const card = readPlayerCard(bytes, player);
  const progress = readPlayerProgress(bytes, player),
    controls = { player, commit, disabled };
  return (
    <div
      className="desk-player"
      style={
        {
          '--player-stationery': 'url("' + siteBase + '/images/save-editor/license-paper.png")',
        } as CSSProperties
      }
    >
      <SectionTitle>Player</SectionTitle>
      <div className="desk-switchers" role="group" aria-label="Player sections">
        {(
          [
            ['profile', 'Profile'],
            ['license', 'Wizard license'],
            ['career', 'Shop & fashion'],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={section === key}
            onClick={() => setSection(key)}
          >
            {label}
          </button>
        ))}
      </div>
      <div key={player} className="player-sections">
        <div hidden={section !== 'profile'}>
          <Registration
            {...controls}
            name={card.name}
            school={slot.townName}
            shop={card.shopName}
            level={record.wizardLevel}
            rank={record.rankIndex}
          />
          <RitchLedger {...controls} wallet={record.wallet} bank={record.bank} />
        </div>
        <div hidden={section !== 'license'}>
          <WizardLicense
            {...controls}
            name={card.name}
            storedLevel={record.wizardLevel}
            storedRank={record.rankIndex}
          />
          <Equipment {...controls} progress={progress} visible={section === 'license'} />
        </div>
        <div hidden={section !== 'career'}>
          <Career {...controls} progress={progress} />
        </div>
      </div>
    </div>
  );
}
