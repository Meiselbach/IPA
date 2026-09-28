import { Globe } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { changeLanguage, isLanguage, LANGUAGES } from '../i18n';

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  return (
    <label className="flex items-center gap-2 text-sm font-semibold text-gray-600">
      <Globe className="h-4 w-4" aria-hidden />
      <span className="sr-only">{t('account.language')}</span>
      <select
        value={i18n.language}
        onChange={(event) => isLanguage(event.target.value) && changeLanguage(event.target.value)}
        className="rounded-lg border border-gray-200 bg-white px-2 py-1"
      >
        {LANGUAGES.map((language) => (
          <option key={language.code} value={language.code}>
            {language.label}
          </option>
        ))}
      </select>
    </label>
  );
}
