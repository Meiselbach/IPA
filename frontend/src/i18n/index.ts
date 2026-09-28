import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import { prefs } from '../lib/prefs';
import ca from './locales/ca.json';
import en from './locales/en.json';
import es from './locales/es.json';

export const LANGUAGES = [
  { code: 'ca', label: 'Català' },
  { code: 'es', label: 'Español' },
  { code: 'en', label: 'English' },
] as const;
export type LanguageCode = (typeof LANGUAGES)[number]['code'];

export function isLanguage(value: string | null | undefined): value is LanguageCode {
  return LANGUAGES.some((l) => l.code === value);
}

const initial = prefs.language();

void i18n.use(initReactI18next).init({
  resources: { ca: { translation: ca }, es: { translation: es }, en: { translation: en } },
  lng: isLanguage(initial) ? initial : 'ca',
  fallbackLng: 'ca',
  interpolation: { escapeValue: false }, // React already escapes rendered text
  returnNull: false,
});

export function changeLanguage(code: LanguageCode): void {
  prefs.setLanguage(code);
  document.documentElement.lang = code;
  void i18n.changeLanguage(code);
}

document.documentElement.lang = i18n.language;

export default i18n;
