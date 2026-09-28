import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { api, ensureCsrfCookie, unwrap } from '../../api/client';
import { Alert, Button } from '../../components/ui';
import { errorMessage } from '../../lib/errors';
import { PasswordFields, passwordsValid, takeTokenFromFragment } from './PasswordFields';
import { usePublicSchool } from './PublicLayout';

export function ResetPasswordPage() {
  const { t } = useTranslation();
  const school = usePublicSchool();
  const [token] = useState(takeTokenFromFragment);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await ensureCsrfCookie();
      unwrap(await api.POST('/api/v1/auth/password/reset', { body: { school: school.slug, token, new_password: password } }));
      setPassword('');
      setConfirm('');
      setDone(true);
    } catch (err) {
      setError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  };

  if (!token && !done) {
    return (
      <div className="space-y-4">
        <Alert>{t('errors.token.invalid')}</Alert>
        <Link to={`/${school.slug}/forgot-password`} className="font-bold text-indigo-600">
          {t('auth.forgot.title')}
        </Link>
      </div>
    );
  }
  if (done) {
    return (
      <div className="space-y-4">
        <Alert kind="success">{t('auth.reset.done')}</Alert>
        <Link to={`/${school.slug}/login`} className="font-bold text-indigo-600">
          {t('auth.goToLogin')}
        </Link>
      </div>
    );
  }
  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <h1 className="text-2xl font-black">{t('auth.reset.title')}</h1>
      {error && <Alert>{error}</Alert>}
      <PasswordFields password={password} confirm={confirm} onPassword={setPassword} onConfirm={setConfirm} />
      <Button type="submit" busy={busy} className="w-full py-3" disabled={!passwordsValid(password, confirm)}>
        {t('auth.reset.submit')}
      </Button>
    </form>
  );
}
