import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { api, ensureCsrfCookie } from '../../api/client';
import { Alert, Button, Field, TextInput } from '../../components/ui';
import { usePublicSchool } from './PublicLayout';

export function ForgotPasswordPage() {
  const { t } = useTranslation();
  const school = usePublicSchool();
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      await ensureCsrfCookie();
      await api.POST('/api/v1/auth/password/forgot', { body: { school: school.slug, email } });
    } finally {
      // The answer is identical whether or not the address exists.
      setSent(true);
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-black">{t('auth.forgot.title')}</h1>
      {sent ? (
        <Alert kind="success">{t('auth.forgot.sent')}</Alert>
      ) : (
        <form onSubmit={onSubmit} className="space-y-5">
          <p className="text-sm text-gray-600">{t('auth.forgot.intro')}</p>
          <Field label={t('auth.email')}>
            {(id) => <TextInput id={id} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />}
          </Field>
          <Button type="submit" busy={busy} className="w-full py-3" disabled={!email}>
            {t('auth.forgot.submit')}
          </Button>
        </form>
      )}
      <Link to={`/${school.slug}/login`} className="block text-center text-sm font-bold text-indigo-600">
        {t('auth.goToLogin')}
      </Link>
    </div>
  );
}
