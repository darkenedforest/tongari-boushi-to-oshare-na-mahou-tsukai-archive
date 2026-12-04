import {
  useEffect,
  useId,
  useRef,
  useState,
  type HTMLAttributes,
  type ReactNode,
  type RefAttributes,
} from 'react';
import { createPortal } from 'react-dom';
import './drag.css';

interface DragOptions<T> {
  disabled?: boolean;
  resetKey?: string | number;
  label: (source: T) => string;
  rejectReason?: (source: T, target: string) => string;
  onDrop: (source: T, target: string) => void | Promise<unknown>;
  canDrop?: (source: T, target: string) => boolean;
  onRotate?: (source: T, step: number) => T;
  preview?: (source: T) => ReactNode;
  onPickup?: (source: T, mode: 'mouse' | 'touch' | 'keyboard') => void;
}
type Point = { x: number; y: number };
type Mode = 'mouse' | 'touch' | 'keyboard';
type Session<T> = {
  source: T;
  mode: Mode;
  point: Point | null;
  over: string | null;
  valid: boolean;
};
type Pending<T> = {
  source: T;
  mode: 'mouse' | 'touch';
  point: Point;
  id: number;
  timer: number | null;
};
type SourceProps = HTMLAttributes<HTMLButtonElement> &
  RefAttributes<HTMLButtonElement> & { 'data-desk-source': string };

function nearestScroll(node: Element | null, dy: number): Element | null {
  for (let el = node; el && el !== document.body; el = el.parentElement) {
    if (!/auto|scroll/.test(getComputedStyle(el).overflowY)) continue;
    if (dy < 0 ? el.scrollTop > 0 : el.scrollTop + el.clientHeight < el.scrollHeight - 1) return el;
  }
  return document.scrollingElement;
}

export function useDeskDrag<T>(options: DragOptions<T>) {
  const helpId = useId();
  const [panel, setPanel] = useState<HTMLDivElement | null>(null);
  const sources = useRef(new WeakMap<Element, T>());
  const config = useRef(options);
  config.current = options;
  const live = useRef<Session<T> | null>(null);
  const [session, show] = useState<Session<T> | null>(null);
  const [message, announce] = useState('');
  const [rejected, setRejected] = useState('');
  const controls = useRef({ cancel: () => {}, rotate: (_step: number) => {} });

  useEffect(() => {
    if (!panel) return;
    show(null);
    let pending: Pending<T> | null = null;
    let pressed: number | null = null;
    let animation = 0;
    let suppressClick = false;
    function write(value: Session<T> | null) {
      live.current = value;
      show(value);
    }
    function clearPending() {
      if (pending?.timer != null) window.clearTimeout(pending.timer);
      pending = null;
    }
    function stop(text = '') {
      clearPending();
      pressed = null;
      cancelAnimationFrame(animation);
      animation = 0;
      write(null);
      if (text) announce(text);
    }
    function targetAt(node: Element | null): string | null {
      const el = node?.closest<HTMLElement>('[data-desk-target]');
      return el && panel!.contains(el) ? (el.dataset.deskTarget ?? null) : null;
    }
    function allowed(source: T, target: string | null) {
      return (
        target !== null &&
        !config.current.disabled &&
        (config.current.canDrop?.(source, target) ?? true)
      );
    }
    function placeOver(point: Point | null, target: string | null) {
      const s = live.current;
      if (!s) return;
      const valid = allowed(s.source, target);
      if (
        s.over === target &&
        s.valid === valid &&
        s.point?.x === point?.x &&
        s.point?.y === point?.y
      )
        return;
      write({ ...s, point, over: target, valid });
    }
    function track(point: Point) {
      placeOver(point, targetAt(document.elementFromPoint(point.x, point.y)));
    }
    function scrollStep() {
      const s = live.current;
      if (!s?.point || s.mode === 'keyboard') return;
      const { x, y } = s.point;
      if (x >= 0 && x <= innerWidth && y >= 0 && y <= innerHeight) {
        const under = document.elementFromPoint(x, y);
        let region: Element | null = under;
        while (
          region &&
          region !== document.body &&
          !(
            /auto|scroll/.test(getComputedStyle(region).overflowY) &&
            region.scrollHeight > region.clientHeight + 1
          )
        )
          region = region.parentElement;
        const rect = region && region !== document.body ? region.getBoundingClientRect() : null;
        const navBottom =
          document.querySelector('.site-header')?.getBoundingClientRect().bottom ?? 0;
        const top = Math.max(0, rect?.top ?? 0, navBottom),
          bottom = Math.min(innerHeight, rect?.bottom ?? innerHeight);
        const edge = Math.min(44, (bottom - top) / 4);
        const dy =
          y < top + edge
            ? -Math.ceil((top + edge - y) / 4)
            : y > bottom - edge
              ? Math.ceil((y - bottom + edge) / 4)
              : 0;
        if (dy) {
          const scroller = nearestScroll(under, dy);
          if (scroller) {
            const old = scroller.scrollTop;
            scroller.scrollTop += Math.max(-12, Math.min(12, dy));
            if (old !== scroller.scrollTop) track(s.point);
          }
        }
      }
      animation = requestAnimationFrame(scrollStep);
    }
    function start(source: T, mode: Mode, point: Point | null) {
      clearPending();
      setRejected('');
      suppressClick = mode !== 'keyboard';
      write({ source, mode, point, over: null, valid: false });
      announce(config.current.label(source) + ' picked up.');
      config.current.onPickup?.(source, mode);
      if (point) {
        track(point);
        animation = requestAnimationFrame(scrollStep);
      }
    }
    function sourceAt(node: EventTarget | null): T | undefined {
      if (!(node instanceof Element) || !panel!.contains(node)) return;
      const button = node.closest<HTMLButtonElement>('[data-desk-source]');
      if (!button || button.disabled) return;
      return sources.current.get(button);
    }
    function begin(source: T, mode: 'mouse' | 'touch', point: Point, id: number) {
      if (config.current.disabled || live.current) return;
      clearPending();
      pressed = id;
      pending = { source, mode, point, id, timer: null };
      if (mode === 'touch') {
        pending.timer = window.setTimeout(() => {
          if (pending?.id === id && !config.current.disabled) start(source, mode, point);
        }, 240);
      }
    }
    function move(mode: 'mouse' | 'touch', point: Point, id: number, event: Event) {
      if (pressed !== id) return;
      if (pending?.mode === mode) {
        const dx = point.x - pending.point.x,
          dy = point.y - pending.point.y;
        if (Math.hypot(dx, dy) < 6) return;
        // A quick vertical swipe stays native scrolling. A sideways pull or
        // a short hold initiates a drag on touch screens.
        if (mode === 'touch' && Math.abs(dy) > Math.abs(dx) * 0.85) {
          clearPending();
          pressed = null;
          return;
        }
        start(pending.source, mode, point);
      }
      if (live.current?.mode === mode) {
        if (event.cancelable) event.preventDefault();
        track(point);
      }
    }
    function drop(target: string | null) {
      const s = live.current;
      if (!s) return;
      if (!allowed(s.source, target)) {
        if (target === null) {
          stop('Canceled.');
          return;
        }
        const reason =
          config.current.rejectReason?.(s.source, target) ?? 'That item cannot be placed here.';
        stop();
        setRejected(reason);
        return;
      }
      // Clear ownership before calling application code; a drop commits once.
      stop();
      announce(config.current.label(s.source) + ' dropped.');
      void config.current.onDrop(s.source, target!);
    }
    function mouseDown(e: PointerEvent) {
      if (e.pointerType === 'touch' || !e.isPrimary || e.button !== 0) return;
      suppressClick = false;
      const source = sourceAt(e.target);
      if (source !== undefined) begin(source, 'mouse', { x: e.clientX, y: e.clientY }, e.pointerId);
    }
    function mouseMove(e: PointerEvent) {
      if (e.pointerType !== 'touch') move('mouse', { x: e.clientX, y: e.clientY }, e.pointerId, e);
    }
    function mouseUp(e: PointerEvent) {
      if (e.pointerType === 'touch' || pressed !== e.pointerId) return;
      if (live.current?.mode === 'mouse')
        drop(targetAt(document.elementFromPoint(e.clientX, e.clientY)));
      else {
        clearPending();
        pressed = null;
      }
    }
    function touchStart(e: TouchEvent) {
      suppressClick = false;
      if (e.touches.length !== 1) {
        if (live.current || pending) stop('Canceled.');
        return;
      }
      const source = sourceAt(e.target);
      const t = e.changedTouches[0];
      if (source !== undefined && t)
        begin(source, 'touch', { x: t.clientX, y: t.clientY }, t.identifier);
    }
    function touchMove(e: TouchEvent) {
      const t = Array.from(e.changedTouches).find((t) => t.identifier === pressed);
      if (t) move('touch', { x: t.clientX, y: t.clientY }, t.identifier, e);
    }
    function touchEnd(e: TouchEvent) {
      const t = Array.from(e.changedTouches).find((t) => t.identifier === pressed);
      if (!t) return;
      if (live.current?.mode === 'touch') {
        if (e.cancelable) e.preventDefault();
        drop(targetAt(document.elementFromPoint(t.clientX, t.clientY)));
      } else {
        clearPending();
        pressed = null;
      }
    }
    function abort() {
      if (live.current || pending) stop('Canceled.');
    }
    function rotate(step: number) {
      const s = live.current;
      if (!s || !config.current.onRotate) return;
      const source = config.current.onRotate(s.source, step);
      write({ ...s, source, valid: allowed(source, s.over) });
      announce(config.current.label(source) + ' turned.');
    }
    function key(e: KeyboardEvent) {
      const s = live.current;
      if (e.key === 'Escape' && (s || pending)) {
        e.preventDefault();
        abort();
        return;
      }
      if (
        s &&
        e.key.toLowerCase() === 'r' &&
        config.current.onRotate &&
        !e.ctrlKey &&
        !e.metaKey &&
        !e.altKey
      ) {
        e.preventDefault();
        e.stopPropagation();
        rotate(e.shiftKey ? -1 : 1);
        return;
      }
      if (config.current.disabled || !(e.target instanceof Element) || !panel!.contains(e.target))
        return;
      if (s?.mode === 'keyboard' && (e.key === ' ' || e.key === 'Enter')) {
        const target = targetAt(e.target);
        if (target === null) {
          if (sourceAt(e.target) !== undefined) {
            e.preventDefault();
            e.stopPropagation();
          }
          return;
        }
        e.preventDefault();
        e.stopPropagation();
        if (!e.repeat) drop(target);
        return;
      }
      if (!s && e.key === ' ' && !e.repeat) {
        const source = sourceAt(e.target);
        if (source !== undefined) {
          e.preventDefault();
          e.stopPropagation();
          start(source, 'keyboard', null);
        }
      }
    }
    function focus(e: FocusEvent) {
      if (live.current?.mode === 'keyboard') {
        if (e.target instanceof Element && panel!.contains(e.target))
          placeOver(null, targetAt(e.target));
        else abort();
      }
    }
    function click(e: MouseEvent) {
      if (suppressClick && e.detail !== 0) {
        suppressClick = false;
        e.preventDefault();
        e.stopImmediatePropagation();
      }
    }
    function nextPress(e: PointerEvent) {
      if (!live.current && !pending) suppressClick = false;
    }
    function nativeDrag(e: DragEvent) {
      if (sourceAt(e.target) !== undefined) e.preventDefault();
    }
    function pointerCancel(e: PointerEvent) {
      if (e.pointerType !== 'touch' && pressed === e.pointerId) abort();
    }
    function hidden() {
      if (document.hidden) abort();
    }
    panel.addEventListener('pointerdown', mouseDown);
    panel.addEventListener('touchstart', touchStart, { passive: true });
    panel.addEventListener('dragstart', nativeDrag);
    document.addEventListener('pointerdown', nextPress, true);
    document.addEventListener('pointermove', mouseMove, { passive: false });
    document.addEventListener('pointerup', mouseUp);
    document.addEventListener('pointercancel', pointerCancel);
    document.addEventListener('touchmove', touchMove, { passive: false, capture: true });
    document.addEventListener('touchend', touchEnd, { passive: false, capture: true });
    document.addEventListener('touchcancel', abort, true);
    document.addEventListener('keydown', key, true);
    document.addEventListener('focusin', focus);
    document.addEventListener('click', click, true);
    window.addEventListener('blur', abort);
    document.addEventListener('visibilitychange', hidden);
    controls.current = { cancel: abort, rotate };
    return () => {
      panel.removeEventListener('pointerdown', mouseDown);
      panel.removeEventListener('touchstart', touchStart);
      panel.removeEventListener('dragstart', nativeDrag);
      document.removeEventListener('pointerdown', nextPress, true);
      document.removeEventListener('pointermove', mouseMove);
      document.removeEventListener('pointerup', mouseUp);
      document.removeEventListener('pointercancel', pointerCancel);
      document.removeEventListener('touchmove', touchMove, true);
      document.removeEventListener('touchend', touchEnd, true);
      document.removeEventListener('touchcancel', abort, true);
      document.removeEventListener('keydown', key, true);
      document.removeEventListener('focusin', focus);
      document.removeEventListener('click', click, true);
      window.removeEventListener('blur', abort);
      document.removeEventListener('visibilitychange', hidden);
      cancelAnimationFrame(animation);
      clearPending();
      live.current = null;
    };
  }, [panel]);
  useEffect(() => {
    controls.current.cancel();
    setRejected('');
  }, [options.resetKey, options.disabled]);

  return {
    rootProps: { ref: setPanel, 'data-desk-drag-scope': helpId },
    sourceProps(source: T): SourceProps {
      return {
        'data-desk-source': options.label(source),
        'aria-describedby': helpId,
        ref: (node) => {
          if (node) sources.current.set(node, source);
        },
      };
    },
    targetProps(key: string) {
      return {
        'data-desk-target': key,
        'data-desk-over': session?.over === key ? (session.valid ? 'valid' : 'invalid') : undefined,
      };
    },
    active: session?.source ?? null,
    over: session?.over ?? null,
    valid: session?.valid ?? false,
    cancel: () => controls.current.cancel(),
    rotate: (step = 1) => controls.current.rotate(step),
    feedback: (
      <>
        {rejected && (
          <p className="desk-drop-rejected" role="status">
            {rejected}
          </p>
        )}
        <span id={helpId} className="desk-drag-sr">
          Drag, or press Space to pick up. Focus a destination and press Space or Enter to drop.
          Escape cancels.
        </span>
        <span role="status" aria-live="polite" className="desk-drag-sr">
          {message}
        </span>
        {session?.point &&
          typeof document !== 'undefined' &&
          createPortal(
            <div
              className="desk-drag-ghost"
              aria-hidden="true"
              style={{
                left: Math.max(3, Math.min(window.innerWidth - 126, session.point.x + 12)),
                top: Math.max(3, Math.min(window.innerHeight - 55, session.point.y + 12)),
              }}
            >
              {options.preview?.(session.source)}
              <span>{options.label(session.source)}</span>
            </div>,
            document.body,
          )}
      </>
    ),
  };
}
