import ca from './locales/ca.json';
import en from './locales/en.json';
import es from './locales/es.json';

type Tree = { [key: string]: string | Tree };

function flatten(tree: Tree, prefix = ''): Map<string, string> {
  const out = new Map<string, string>();
  for (const [key, value] of Object.entries(tree)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === 'string') out.set(path, value);
    else flatten(value, path).forEach((v, k) => out.set(k, v));
  }
  return out;
}

const catalogs = { ca: flatten(ca as Tree), es: flatten(es as Tree), en: flatten(en as Tree) };

function placeholders(text: string): string[] {
  return [...text.matchAll(/\{\{\s*(\w+)\s*\}\}/g)].map((m) => m[1] ?? '').sort();
}

describe('translations', () => {
  it('Spanish and English have exactly the Catalan keys', () => {
    const reference = [...catalogs.ca.keys()].sort();
    expect([...catalogs.es.keys()].sort()).toEqual(reference);
    expect([...catalogs.en.keys()].sort()).toEqual(reference);
  });

  it('keeps the same interpolation placeholders in every language', () => {
    for (const [key, text] of catalogs.ca) {
      expect(placeholders(catalogs.es.get(key) ?? ''), `es:${key}`).toEqual(placeholders(text));
      expect(placeholders(catalogs.en.get(key) ?? ''), `en:${key}`).toEqual(placeholders(text));
    }
  });

  it('has no empty strings', () => {
    for (const [lang, catalog] of Object.entries(catalogs)) {
      for (const [key, text] of catalog) expect(text.trim(), `${lang}:${key}`).not.toBe('');
    }
  });

  it('defines every static key used in the source code (Catalan is the reference)', () => {
    const sources = import.meta.glob('../**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;
    expect(Object.keys(sources).length).toBeGreaterThan(30);
    let used = 0;
    const missing: string[] = [];
    for (const [file, source] of Object.entries(sources)) {
      if (file.endsWith('.test.ts') || file.endsWith('schema.d.ts')) continue;
      for (const match of source.matchAll(/\bt\(\s*'([^']+)'/g)) {
        const key = match[1] ?? '';
        used += 1;
        const exists = catalogs.ca.has(key) || catalogs.ca.has(`${key}_one`) || catalogs.ca.has(`${key}_other`);
        if (!exists) missing.push(`${key} (${file})`);
      }
    }
    expect(used).toBeGreaterThan(300);
    expect(missing).toEqual([]);
  });

  it('translates every status, role and notification type used by the API', () => {
    const statuses: Record<string, string[]> = {
      assignment: ['IN_PROGRESS', 'COMPLETED', 'INCOMPLETE'],
      activity: ['DRAFT', 'PROPOSED', 'IN_PROGRESS', 'COMPLETED'],
      user: ['INVITED', 'ACTIVE', 'DEACTIVATED'],
    };
    for (const [kind, values] of Object.entries(statuses)) {
      for (const status of values) {
        expect(catalogs.ca.has(`status.${kind}.${status}`), `${kind}.${status}`).toBe(true);
        if (kind !== 'user') expect(catalogs.ca.has(`statusPlural.${kind}.${status}`), `plural ${kind}.${status}`).toBe(true);
      }
    }
    for (const role of ['SCHOOL_ADMIN', 'TEACHER', 'TUTOR', 'STUDENT']) {
      expect(catalogs.ca.has(`systemRoles.${role}`), role).toBe(true);
    }
    for (const type of ['ASSIGNMENT_CREATED', 'ASSIGNMENT_COMPLETED', 'ASSIGNMENT_INCOMPLETE', 'SCHEDULE_CANCELLED', 'TEACHER_SUBSTITUTION']) {
      expect(catalogs.ca.has(`notifications.types.${type}`), type).toBe(true);
    }
  });
});
