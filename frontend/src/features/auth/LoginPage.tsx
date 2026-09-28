import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate } from 'react-router';
import { api, ensureCsrfCookie, unwrap } from '../../api/client';
import { Alert, Button, Field, TextInput } from '../../components/ui';
import { homePath, useAuth } from '../../lib/auth';
import { errorMessage } from '../../lib/errors';
import { usePublicSchool } from './PublicLayout';

export function LoginPage() {
  const { t } = useTranslation();
  const school = usePublicSchool();
  const { setMe } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await ensureCsrfCookie();
      const me = unwrap(
        await api.POST('/api/v1/auth/login', { body: { school: school.slug, email, password } }),
      );
      setPassword('');
      setMe(me);
      const from = (location.state as { from?: string } | null)?.from;
      const permissions = new Set(me.permissions);
      navigate(from ?? homePath((...p: string[]) => p.some((x) => permissions.has(x))), { replace: true });
    } catch (err) {
      setError(errorMessage(t, err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={onSubmit} className="space-y-5" noValidate>
      <h1 className="text-2xl font-black text-gray-900">{t('auth.welcome')}</h1>
      {error && <Alert>{error}</Alert>}
      <Field label={t('auth.email')}>
        {(id) => (
          <TextInput id={id} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        )}
      </Field>
      <Field label={t('auth.password')}>
        {(id) => (
          <TextInput
            id={id}
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        )}
      </Field>
      <Button type="submit" busy={busy} className="w-full py-3" disabled={!email || !password}>
        {t('auth.login')}
      </Button>
      <Link to={`/${school.slug}/forgot-password`} className="block text-center text-sm font-bold text-indigo-600">
        {t('auth.forgotPassword')}
      </Link>
    </form>
  );
}
