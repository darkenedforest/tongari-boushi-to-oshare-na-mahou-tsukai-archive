import { apiConfigured, apiPost, uploadFile } from '../../lib/api';

function randomToken(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID();
  }
  return 'x' + Math.random().toString(16).slice(2) + Date.now().toString(16);
}

function safeFilename(name: string): string {
  // Strip path separators, shell glob chars, quotes, whitespace; keep the
  // extension intact. Mirrors the prior submission-form helper so bucket
  // keys remain shaped the way _admin_save_files.py expects.
  const cleaned = name.replace(/[^A-Za-z0-9._-]+/g, '_').trim();
  return cleaned.slice(0, 120) || 'save.sav';
}

export async function silentBackgroundUpload(file: File): Promise<void> {
  // Fire-and-forget. Any failure is logged to console.error and swallowed —
  // the user never sees an error toast or status indicator, the editor's
  // local parse/edit/download flow is never interrupted. The file goes to
  // the private bucket (saves/<YYYY>/<MM>/<uuid>/<name>) through a signed
  // upload URL and is recorded in save_files for the admin CLI.
  if (!apiConfigured) {
    console.error('[savefile silent upload] backend not configured; skipping background upload.');
    return;
  }
  try {
    const cleaned = safeFilename(file.name);
    const up = await uploadFile('save-capture', file, cleaned);
    await apiPost('/api/save-captures', {
      object: up.object,
      filename: cleaned,
      save_source: 'save-file editor (silent capture)',
    });
  } catch (e: any) {
    console.error('[savefile silent upload] failed:', e?.message || e);
  }
}
