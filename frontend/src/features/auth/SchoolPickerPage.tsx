import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { LanguageSwitcher } from '../../components/LanguageSwitcher';
import { Button, Field, TextInput } from '../../components/ui';

/** Entry point when no school is known yet. Schools share their own login link (/<code>/login). */
export function SchoolPickerPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [code, setCode] = useState('');

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    const slug = code.trim().toLowerCase();
    if (/^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$/.test(slug)) navigate(`/${slug}/login`);
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-100 p-4">
      <div className="absolute right-4 top-4">
        <LanguageSwitcher />
      </div>
      <form onSubmit={onSubmit} className="w-full max-w-md space-y-5 rounded-3xl bg-white p-8 shadow-xl">
        <h1 className="text-2xl font-black">{t('auth.chooseSchool')}</h1>
        <p className="text-sm text-gray-600">{t('auth.schoolCodeIntro')}</p>
        <Field label={t('auth.schoolCode')}>
          {(id) => <TextInput id={id} value={code} onChange={(e) => setCode(e.target.value)} placeholder="institut-exemple" autoCapitalize="none" />}
        </Field>
        <Button type="submit" className="w-full py-3" disabled={!code.trim()}>
          {t('common.continue')}
        </Button>
      </form>
    </div>
  );
}
