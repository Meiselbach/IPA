import { useQuery } from '@tanstack/react-query';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, Outlet, useOutletContext, useParams } from 'react-router';
import { api, ensureCsrfCookie, unwrap, type Schemas } from '../../api/client';
import { LanguageSwitcher } from '../../components/LanguageSwitcher';
import { Spinner } from '../../components/ui';

export type PublicSchool = Schemas['PublicSchoolOut'];

export function usePublicSchool(): PublicSchool {
  return useOutletContext<PublicSchool>();
}

export function PublicLayout() {
  const { t } = useTranslation();
  const { school: slug = '' } = useParams();
  const school = useQuery({
    queryKey: ['public-school', slug],
    queryFn: async () => unwrap(await api.GET('/api/v1/public/schools/{slug}', { params: { path: { slug } } })),
    retry: false,
  });

  useEffect(() => {
    void ensureCsrfCookie();
  }, []);

  useEffect(() => {
    if (school.data) {
      document.documentElement.style.setProperty('--color-brand', school.data.primary_color);
    }
  }, [school.data]);

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gray-100 p-4">
      <div className="absolute right-4 top-4">
        <LanguageSwitcher />
      </div>
      <div className="w-full max-w-md rounded-3xl bg-white p-8 shadow-xl">
        <div className="mb-6 flex items-center gap-3">
          <span className="flex h-12 w-12 items-center justify-center rounded-2xl text-lg font-black text-white" style={{ background: 'var(--color-brand)' }}>
            IPA
          </span>
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-gray-400">{t('app.name')}</p>
            <p className="font-black text-gray-900">{school.data?.name ?? '…'}</p>
          </div>
        </div>
        {school.isPending && <Spinner />}
        {school.isError && (
          <div className="space-y-4">
            <p className="text-sm font-semibold text-gray-700">{t('auth.unknownSchool')}</p>
            <Link to="/schools" className="text-sm font-bold text-indigo-600">
              {t('auth.chooseSchool')}
            </Link>
          </div>
        )}
        {school.data && <Outlet context={school.data} />}
      </div>
      <p className="mt-6 max-w-md text-center text-xs text-gray-500">{t('auth.privacyNotice')}</p>
    </div>
  );
}
