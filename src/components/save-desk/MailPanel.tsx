import { useEffect, useMemo, useState } from 'react';
import {
  assessBoard,
  buildBoardRecords,
  formatBoardDate,
  nameForId,
  splitPost,
  TEXT_PLAIN_MAX,
  validatePostText,
  type BoardAction,
  type BoardPostIndex,
} from '../../lib/savefile/board';
import type { PanelProps } from './shared';
import { SectionTitle } from './shared';

export default function MailPanel({
  slot,
  boardIndex,
  commit,
  disabled,
}: PanelProps & { boardIndex: BoardPostIndex | null }) {
  const [kind, setKind] = useState<'board' | 'letters'>('board');
  const [index, setIndex] = useState(0);
  const records = kind === 'board' ? slot.boardRecords : slot.letterRecords;
  const filled = records.filter((r) => !r.empty);
  const record = filled.find((r) => r.index === index) ?? filled[0];
  const assessments = useMemo(
    () => assessBoard(slot.boardRecords, boardIndex, slot.playerName),
    [slot, boardIndex],
  );
  const assessment = kind === 'board' && record ? assessments[record.index] : null;
  const [draft, setDraft] = useState(record?.text ?? '');
  useEffect(() => {
    setDraft(record?.text ?? '');
  }, [record?.text, record?.index, kind]);
  const error =
    !record || draft === record.text
      ? null
      : kind === 'board'
        ? validatePostText(draft)
        : draft.length > TEXT_PLAIN_MAX
          ? 'Letters hold up to ' + TEXT_PLAIN_MAX + ' characters.'
          : null;
  const actions = (label: string, changes: Record<number, BoardAction>) =>
    commit(label, [
      { kind: 'board', records: buildBoardRecords(slot.boardRecords, assessments, changes) },
    ]);
  const recommended = assessments.flatMap((a, i) => (a.recommendation === 'keep' ? [] : [i]));
  return (
    <>
      <SectionTitle>Mail &amp; notices</SectionTitle>
      <div className="desk-switchers">
        <button
          type="button"
          aria-pressed={kind === 'board'}
          onClick={() => {
            setKind('board');
            setIndex(0);
          }}
        >
          Bulletin board
        </button>
        <button
          type="button"
          aria-pressed={kind === 'letters'}
          onClick={() => {
            setKind('letters');
            setIndex(0);
          }}
        >
          Letters
        </button>
      </div>
      {kind === 'board' && recommended.length > 0 && boardIndex && (
        <div className="desk-message">
          <span>
            {recommended.length} {recommended.length === 1 ? 'notice needs' : 'notices need'}{' '}
            repair. Updated system posts use the text from patch v2.6.3 or later.
          </span>
          <button
            type="button"
            disabled={disabled}
            onClick={() =>
              void actions(
                'Repair bulletin board',
                Object.fromEntries(
                  recommended.map((i) => [
                    i,
                    { kind: assessments[i].recommendation === 'remove' ? 'remove' : 'update' },
                  ]),
                ),
              )
            }
          >
            Repair notices
          </button>
        </div>
      )}
      {!record ? (
        <p className="desk-empty">No {kind === 'board' ? 'notices' : 'letters'} in this save.</p>
      ) : (
        <div className="desk-mail">
          <div className="desk-mail-list" aria-label={kind === 'board' ? 'Notices' : 'Letters'}>
            {filled.map((r) => (
              <button
                key={r.index}
                type="button"
                aria-pressed={r.index === record.index}
                onClick={() => setIndex(r.index)}
              >
                {splitPost(r.text).title || r.author || 'Message ' + (r.index + 1)}
              </button>
            ))}
          </div>
          <section className="desk-mail-item">
            <h3>
              {kind === 'board' ? 'Notice' : 'Letter'} {record.index + 1}
            </h3>
            <p>
              {[
                record.author ||
                  (boardIndex && nameForId(boardIndex, record.authorId, slot.playerName)),
                formatBoardDate(record),
              ]
                .filter(Boolean)
                .join(' · ')}
            </p>
            {assessment && <p>{assessment.detail}</p>}
            <label>
              Message
              <textarea
                rows={5}
                value={draft}
                disabled={disabled}
                onChange={(e) => setDraft(e.target.value)}
              />
            </label>
            {error && <p role="status">{error}</p>}
            <div className="desk-row-actions">
              <button
                type="button"
                className="desk-apply"
                disabled={disabled || !!error || draft === record.text}
                onClick={() => {
                  if (kind === 'board')
                    void actions('Edit bulletin post', {
                      [record.index]: { kind: 'text', text: draft },
                    });
                  else
                    void commit('Edit letter', [
                      { kind: 'letter', recordOffset: record.bodyOffset, text: draft },
                    ]);
                }}
              >
                Apply text
              </button>
              {kind === 'board' && (
                <>
                  {assessment?.fix && (
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() =>
                        void actions('Update bulletin post', { [record.index]: { kind: 'update' } })
                      }
                    >
                      Update translation
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() =>
                      void actions('Remove bulletin post', { [record.index]: { kind: 'remove' } })
                    }
                  >
                    Remove post
                  </button>
                </>
              )}
            </div>
          </section>
        </div>
      )}
    </>
  );
}
