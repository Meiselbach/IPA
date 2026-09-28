import { useEffect, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { api, ensureCsrfCookie, unwrap } from '../../api/client';
import { Alert, Button, Spinner } from '../../components/ui';
import { errorMessage } from '../../lib/errors';
import { PasswordFields, passwordsValid, takeTokenFromFragment } from './PasswordFields';
import { usePublicSchool } from './PublicLayout';

type State = 'checking' | 'invalid' | 'ready' | 'done';

export function ActivatePage() {
  const { t } = useTranslation();
  const school = usePublicSchool();
  const [token] = useState(takeTokenFromFragment);
  const [state, setState] = useState<State>(token ? 'checking' : 'invalid');
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    (async () => {
      try {
        await ensureCsrfCookie();
        const info = unwrap(await api.POST('/api/v1/auth/activation/check', { body: { school: school.slug, token } }));
        if (cancelled) return;
        setName(info.full_name ?? '');
        setState(info.valid ? 'ready' : 'invalid');
      } catch {
        if (!cancelled) setState('invalid');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token, school.slug]);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      unwrap(await api.POST('/api/v1/auth/activation', { body: { school: school.slug, token, new_password: password } }));
      setPassword('');
      setConfirm('');
      setState('done');
    } catch (err) {
      setError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  };

  if (state === 'checking') return <Spinner />;
  if (state === 'invalid')
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-black">{t('auth.activate.title')}</h1>
        <Alert>{t('errors.token.invalid')}</Alert>
        <p className="text-sm text-gray-600">{t('auth.activate.askAgain')}</p>
      </div>
    );
  if (state === 'done')
    return (
      <div className="space-y-4">
        <Alert kind="success">{t('auth.activate.done')}</Alert>
        <Link to={`/${school.slug}/login`} className="font-bold text-indigo-600">
          {t('auth.goToLogin')}
        </Link>
      </div>
    );
  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <h1 className="text-2xl font-black">{t('auth.activate.title')}</h1>
      <p className="text-sm text-gray-600">{t('auth.activate.intro', { name })}</p>
      {error && <Alert>{error}</Alert>}
      <PasswordFields password={password} confirm={confirm} onPassword={setPassword} onConfirm={setConfirm} />
      <Button type="submit" busy={busy} className="w-full py-3" disabled={!passwordsValid(password, confirm)}>
        {t('auth.activate.submit')}
      </Button>
    </form>
  );
}
