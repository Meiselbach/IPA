import { useMutation } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap } from '../../api/client';
import { Alert, Button, Card, CardHeader, Field, PageHeader, Select, TextInput } from '../../components/ui';
import { changeLanguage, isLanguage, LANGUAGES } from '../../i18n';
import { useAuth } from '../../lib/auth';
import { errorMessage } from '../../lib/errors';
import { PasswordFields, passwordsValid } from '../auth/PasswordFields';

export function AccountPage() {
  const { t } = useTranslation();
  const { me, setMe } = useAuth();
  const [current, setCurrent] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [message, setMessage] = useState<{ kind: 'success' | 'error'; text: string } | null>(null);

  const language = useMutation({
    mutationFn: async (code: string) =>
      unwrap(await api.PATCH('/api/v1/auth/me', { body: { preferred_language: code } })),
    onSuccess: (data) => {
      setMe(data);
      if (isLanguage(data.preferred_language)) changeLanguage(data.preferred_language);
    },
  });

  const changePassword = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST('/api/v1/auth/password/change', { body: { current_password: current, new_password: password } })),
    onSuccess: () => {
      setCurrent('');
      setPassword('');
      setConfirm('');
      setMessage({ kind: 'success', text: t('account.passwordChanged') });
    },
    onError: (error) => setMessage({ kind: 'error', text: errorMessage(t, error) }),
  });

  const revoke = useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/v1/auth/sessions/revoke-others')),
    onSuccess: () => setMessage({ kind: 'success', text: t('account.sessionsRevoked') }),
    onError: (error) => setMessage({ kind: 'error', text: errorMessage(t, error) }),
  });

  if (!me) return null;
  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    setMessage(null);
    changePassword.mutate();
  };

  return (
    <div className="max-w-3xl space-y-8">
      <PageHeader title={t('account.title')} subtitle={`${me.full_name} · ${me.email}`} />
      {message && <Alert kind={message.kind}>{message.text}</Alert>}
      <Card>
        <CardHeader title={t('account.preferences')} />
        <div className="p-6">
          <Field label={t('account.language')}>
            {(id) => (
              <Select id={id} value={me.preferred_language || me.school.default_language} onChange={(e) => language.mutate(e.target.value)}>
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </div>
      </Card>
      <Card>
        <CardHeader title={t('account.changePassword')} />
        <form onSubmit={onSubmit} className="space-y-4 p-6">
          <Field label={t('account.currentPassword')}>
            {(id) => <TextInput id={id} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />}
          </Field>
          <PasswordFields password={password} confirm={confirm} onPassword={setPassword} onConfirm={setConfirm} />
          <Button type="submit" busy={changePassword.isPending} disabled={!current || !passwordsValid(password, confirm)}>
            {t('account.changePassword')}
          </Button>
        </form>
      </Card>
      <Card>
        <CardHeader title={t('account.security')} subtitle={t('account.revokeHint')} />
        <div className="p-6">
          <Button variant="secondary" busy={revoke.isPending} onClick={() => revoke.mutate()}>
            {t('account.revokeOthers')}
          </Button>
        </div>
      </Card>
      <p className="text-xs text-gray-500">
        {t('account.roles')}: {me.roles.map((code) => t(`systemRoles.${code}`, { defaultValue: code })).join(', ')} · {me.school.name}
      </p>
    </div>
  );
}
