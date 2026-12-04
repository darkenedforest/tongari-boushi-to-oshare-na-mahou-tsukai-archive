import { useEffect, useState } from 'react';
import {
  BANK_MAX,
  WALLET_MAX,
  WIZARD_LEVEL_MAX,
  WIZARD_RANK_NAMES,
  readPlayerCard,
} from '../../lib/savefile/regions';
import {
  PLAYER_NAME_MAX_CHARS,
  SHOP_NAME_MAX_CHARS,
  TOWN_NAME_MAX_CHARS,
} from '../../lib/savefile/editor';
import type { PendingEdit } from '../../lib/savefile/editor';
import {
  wizardLicense,
  readPlayerProgress,
  MEISTER_RANK_NAMES,
  MEISTER_LEVEL_MAX,
  DESIGNER_RANK_NAMES,
  LICENSE_TITLE_NAMES,
  WAND_NAMES,
} from '../../lib/savefile/progression';
import { GameArt, SectionTitle, Sprite, type PanelProps } from './shared';

export default function PlayerPanel({ slot, bytes, player, commit, disabled }: PanelProps) {
  const [section, setSection] = useState<'profile' | 'license' | 'career'>('profile');
  const [choosingGear, setGear] = useState<'title' | 'wand' | null>(null);
  const record = slot.playerRecords[player];
  const card = readPlayerCard(bytes, player);
  const progress = readPlayerProgress(bytes, player);
  const [playerName, setPlayerName] = useState(card.name);
  const [shopName, setShopName] = useState(card.shopName);
  const [townName, setTownName] = useState(slot.townName);
  const [wallet, setWallet] = useState(String(record.wallet));
  const [bank, setBank] = useState(String(record.bank));
  const [level, setLevel] = useState(String(record.wizardLevel));
  const [rank, setRank] = useState(String(record.rankIndex));
  const [meister, setMeister] = useState(String(progress.meisterLevel));
  const [designer, setDesigner] = useState(String(progress.designerRank));

  useEffect(() => {
    setPlayerName(card.name);
    setShopName(card.shopName);
    setTownName(slot.townName);
  }, [player, card.name, card.shopName, slot.townName]);
  useEffect(() => {
    setWallet(String(record.wallet));
    setBank(String(record.bank));
  }, [player, record.wallet, record.bank]);
  useEffect(() => {
    setLevel(String(record.wizardLevel));
    setRank(String(record.rankIndex));
    setMeister(String(progress.meisterLevel));
    setDesigner(String(progress.designerRank));
  }, [player, record.wizardLevel, record.rankIndex, progress.meisterLevel, progress.designerRank]);

  const license = wizardLicense(Math.max(0, Math.min(WIZARD_LEVEL_MAX, Number(level) || 0)));
  const changedNames =
    playerName !== card.name || shopName !== card.shopName || townName !== slot.townName;
  const changedFunds = wallet !== String(record.wallet) || bank !== String(record.bank);
  const changedLicense = level !== String(record.wizardLevel) || rank !== String(record.rankIndex);
  const changedCareer =
    meister !== String(progress.meisterLevel) || designer !== String(progress.designerRank);
  return (
    <>
      <SectionTitle>Player</SectionTitle>
      <div className="desk-switchers" aria-label="Player sections">
        {(
          [
            ['profile', 'Profile'],
            ['license', 'Wizard license'],
            ['career', 'Shop & fashion'],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={section === value}
            onClick={() => setSection(value)}
          >
            {label}
          </button>
        ))}
      </div>
      {section === 'profile' && (
        <>
          <form
            className="desk-sheet"
            onSubmit={(e) => {
              e.preventDefault();
              const changes: PendingEdit[] = [];
              if (playerName !== card.name)
                changes.push({ kind: 'player_name', value: playerName, playerIndex: player });
              if (shopName !== card.shopName)
                changes.push({ kind: 'shop_name', value: shopName, playerIndex: player });
              if (townName !== slot.townName) changes.push({ kind: 'town_name', value: townName });
              void commit('Edit names', changes);
            }}
          >
            <div className="desk-sheet-head">
              <GameArt name="quill-pen" />
              <h3>Registration</h3>
            </div>
            <div className="desk-form-row">
              <label>
                Player name
                <input
                  required
                  value={playerName}
                  maxLength={PLAYER_NAME_MAX_CHARS}
                  onChange={(e) => setPlayerName(e.target.value)}
                  disabled={disabled}
                />
              </label>
              <label>
                Shop name
                <input
                  value={shopName}
                  maxLength={SHOP_NAME_MAX_CHARS}
                  onChange={(e) => setShopName(e.target.value)}
                  disabled={disabled}
                />
              </label>
              <label>
                School name
                <input
                  value={townName}
                  maxLength={TOWN_NAME_MAX_CHARS}
                  onChange={(e) => setTownName(e.target.value)}
                  disabled={disabled}
                />
              </label>
            </div>
            {changedNames && (
              <button disabled={disabled} className="desk-apply">
                Apply names
              </button>
            )}
          </form>
          <form
            className="desk-sheet"
            onSubmit={(e) => {
              e.preventDefault();
              const changes: PendingEdit[] = [];
              if (Number(wallet) !== record.wallet)
                changes.push({ kind: 'ritch', value: Number(wallet), playerIndex: player });
              if (Number(bank) !== record.bank)
                changes.push({ kind: 'bank', value: Number(bank), playerIndex: player });
              void commit('Edit Ritch', changes);
            }}
          >
            <h3>Ritch</h3>
            <div className="desk-form-row">
              <label>
                Wallet
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={WALLET_MAX}
                  required
                  disabled={disabled}
                  value={wallet}
                  onChange={(e) => setWallet(e.target.value)}
                />
              </label>
              <label>
                Bank
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={BANK_MAX}
                  required
                  disabled={disabled}
                  value={bank}
                  onChange={(e) => setBank(e.target.value)}
                />
              </label>
            </div>
            {changedFunds && (
              <button className="desk-apply" disabled={disabled}>
                Apply Ritch
              </button>
            )}
          </form>
        </>
      )}
      {section === 'license' && (
        <form
          className="desk-sheet"
          onSubmit={(e) => {
            e.preventDefault();
            const changes: PendingEdit[] = [];
            if (Number(level) !== record.wizardLevel)
              changes.push({ kind: 'wizard_level', value: Number(level), playerIndex: player });
            if (Number(rank) !== record.rankIndex)
              changes.push({ kind: 'wizard_rank', value: Number(rank), playerIndex: player });
            void commit('Edit wizard license', changes);
          }}
        >
          <div className="desk-licence">
            <GameArt name="crown" />
            <div>
              <h3>Wizard license</h3>
              <span>
                {WIZARD_RANK_NAMES[Number(rank)] ?? 'Unranked'} · Badge {license.badgeTier}
              </span>
              <div className="desk-star-picker" role="group" aria-label="Wizard stars">
                {Array.from({ length: 10 }, (_, i) => {
                  const value = i + 1;
                  return (
                    <button
                      type="button"
                      key={value}
                      className={value <= license.stars ? 'filled' : ''}
                      disabled={disabled || (license.badgeTier === 5 ? value !== 10 : value === 10)}
                      aria-label={value + ' wizard ' + (value === 1 ? 'star' : 'stars')}
                      aria-pressed={value === license.stars}
                      onClick={() =>
                        setLevel(
                          String(license.badgeTier === 5 ? 50 : 10 * license.badgeTier + value),
                        )
                      }
                    >
                      <Sprite kind="star" id={1} size={17} />
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
          <div className="desk-form-row">
            <label>
              Wizard level
              <input
                type="number"
                min={1}
                max={WIZARD_LEVEL_MAX}
                required
                disabled={disabled}
                value={level}
                onChange={(e) => setLevel(e.target.value)}
              />
            </label>
            <label>
              Wizard rank
              <select value={rank} disabled={disabled} onChange={(e) => setRank(e.target.value)}>
                {WIZARD_RANK_NAMES.map((name, i) => (
                  <option key={i} value={i}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {changedLicense && (
            <button className="desk-apply" disabled={disabled}>
              Apply license
            </button>
          )}
        </form>
      )}
      {section === 'license' && (
        <section className="desk-sheet">
          <h3>License equipment</h3>
          <div className="desk-equipment">
            {(
              [
                ['title', progress.licenseTitleIndex, LICENSE_TITLE_NAMES, 3284],
                ['wand', progress.wandType, WAND_NAMES, 636],
              ] as const
            ).map(([kind, index, names, base]) => (
              <button
                key={kind}
                type="button"
                disabled={disabled || index === null}
                aria-expanded={choosingGear === kind}
                onClick={() => setGear(choosingGear === kind ? null : kind)}
              >
                <Sprite kind="preview" id={index === null ? null : base + index} size={48} />
                <span>
                  <small>{kind === 'title' ? 'Title' : 'Wand'}</small>
                  {index === null ? 'Unequipped' : names[index]}
                  {kind === 'wand' && progress.wandVisible === false && <small>Hidden</small>}
                </span>
              </button>
            ))}
          </div>
          {choosingGear && (
            <div className="desk-catalog-choices">
              {(choosingGear === 'title' ? LICENSE_TITLE_NAMES : WAND_NAMES).map((name, i) => (
                <button
                  className="desk-choice"
                  type="button"
                  key={name}
                  disabled={disabled}
                  aria-label={'Equip ' + name}
                  aria-pressed={
                    (choosingGear === 'title' ? progress.licenseTitleIndex : progress.wandType) ===
                    i
                  }
                  onClick={async () => {
                    const ok = await commit('Equip ' + name, [
                      {
                        kind: choosingGear === 'title' ? 'license_title' : 'license_wand',
                        playerIndex: player,
                        value: i,
                      },
                    ]);
                    if (ok) setGear(null);
                  }}
                >
                  <Sprite
                    kind="preview"
                    id={(choosingGear === 'title' ? 3284 : 636) + i}
                    size={36}
                  />
                  {name}
                </button>
              ))}
            </div>
          )}
        </section>
      )}
      {section === 'career' && (
        <form
          className="desk-sheet"
          onSubmit={(e) => {
            e.preventDefault();
            const changes: PendingEdit[] = [];
            if (Number(meister) !== progress.meisterLevel)
              changes.push({ kind: 'meister_level', value: Number(meister), playerIndex: player });
            if (Number(designer) !== progress.designerRank)
              changes.push({ kind: 'designer_rank', value: Number(designer), playerIndex: player });
            void commit('Edit shop and fashion progress', changes);
          }}
        >
          <h3>Shop &amp; fashion</h3>
          <p>
            {MEISTER_RANK_NAMES[progress.meisterRank]} · {progress.meisterStars}{' '}
            {progress.meisterStars === 1 ? 'star' : 'stars'}
          </p>
          <div className="desk-form-row">
            <label>
              Meister level
              <input
                type="number"
                min={0}
                max={MEISTER_LEVEL_MAX}
                required
                value={meister}
                disabled={disabled}
                onChange={(e) => setMeister(e.target.value)}
              />
            </label>
            <label>
              Designer rank
              <select
                value={designer}
                disabled={disabled}
                onChange={(e) => setDesigner(e.target.value)}
              >
                {DESIGNER_RANK_NAMES.map((name, i) => (
                  <option key={i} value={i}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {changedCareer && (
            <button className="desk-apply" disabled={disabled}>
              Apply progress
            </button>
          )}
        </form>
      )}
    </>
  );
}
