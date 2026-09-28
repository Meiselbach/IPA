import { useTranslation } from 'react-i18next';
import { Field, TextInput } from '../../components/ui';

export const MIN_PASSWORD_LENGTH = 10;

/** New password + confirmation. Server-side validators remain authoritative. */
export function PasswordFields({
  password,
  confirm,
  onPassword,
  onConfirm,
}: {
  password: string;
  confirm: string;
  onPassword: (value: string) => void;
  onConfirm: (value: string) => void;
}) {
  const { t } = useTranslation();
  const mismatch = confirm.length > 0 && confirm !== password;
  return (
    <>
      <Field label={t('auth.newPassword')} hint={t('auth.passwordHint', { min: MIN_PASSWORD_LENGTH })}>
        {(id) => (
          <TextInput id={id} type="password" autoComplete="new-password" minLength={MIN_PASSWORD_LENGTH} required value={password} onChange={(e) => onPassword(e.target.value)} />
        )}
      </Field>
      <Field label={t('auth.confirmPassword')}>
        {(id) => (
          <TextInput
            id={id}
            type="password"
            autoComplete="new-password"
            required
            aria-invalid={mismatch}
            value={confirm}
            onChange={(e) => onConfirm(e.target.value)}
          />
        )}
      </Field>
      {mismatch && <p className="text-sm font-semibold text-red-600">{t('auth.passwordMismatch')}</p>}
    </>
  );
}

export function passwordsValid(password: string, confirm: string): boolean {
  return password.length >= MIN_PASSWORD_LENGTH && password === confirm;
}

let captured: { path: string; token: string } | null = null;

/**
 * Read `#token=…` from the URL fragment (never sent to servers), then remove it from the
 * address bar and history. Cached per path because React may call initialisers twice.
 */
export function takeTokenFromFragment(): string {
  const path = window.location.pathname;
  if (captured?.path === path) return captured.token;
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ''));
  const token = params.get('token') ?? '';
  captured = { path, token };
  if (token) {
    window.history.replaceState(null, '', path);
  }
  return token;
}
