/**
 * Per-browser conveniences only (last school slug, language). Never store credentials,
 * tokens or personal data here: this may be a shared school computer.
 */
const KEY_SCHOOL = 'ipa.lastSchool';
const KEY_LANGUAGE = 'ipa.language';

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function read(key: string): string | null {
  try {
    return storage()?.getItem(key) ?? null;
  } catch {
    return null;
  }
}

function write(key: string, value: string): void {
  try {
    storage()?.setItem(key, value);
  } catch {
    /* storage unavailable (private mode): ignore */
  }
}

export const prefs = {
  lastSchool: () => read(KEY_SCHOOL),
  setLastSchool: (slug: string) => write(KEY_SCHOOL, slug),
  language: () => read(KEY_LANGUAGE),
  setLanguage: (lang: string) => write(KEY_LANGUAGE, lang),
};
