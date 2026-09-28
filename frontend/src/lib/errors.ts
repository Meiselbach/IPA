import type { TFunction } from 'i18next';
import { ApiError } from '../api/client';

interface PasswordProblem {
  code: string;
  params?: Record<string, unknown>;
}

/** Turn any thrown value into a translated, user-facing message (never raw server text). */
export function errorMessage(t: TFunction, error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'password.invalid') {
      const problems = (error.params.problems as PasswordProblem[] | undefined) ?? [];
      const texts = problems.map((p) =>
        t(`errors.password.${p.code}`, { ...(p.params ?? {}), defaultValue: t('errors.password.invalid') }),
      );
      return texts.length ? texts.join(' ') : t('errors.password.invalid');
    }
    const key = `errors.${error.code}`;
    const translated = t(key, { ...error.params, defaultValue: '' });
    if (translated) return translated;
    if (error.status === 403) return t('errors.forbidden');
    if (error.status === 404) return t('errors.not_found');
    if (error.status === 409) return t('errors.conflict');
    if (error.status === 422) return t('errors.validation_error');
    if (error.status === 429) return t('errors.auth.too_many_attempts');
    return t('errors.generic');
  }
  return t('errors.network');
}
