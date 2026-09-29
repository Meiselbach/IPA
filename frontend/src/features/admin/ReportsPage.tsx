import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, FileSpreadsheet, Search, Upload } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api, readCsrfToken, unwrap, type Schemas } from '../../api/client';
import { StudentRecord } from '../../components/StudentRecord';
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Initials, Modal, PageHeader, Select, Spinner, TextInput } from '../../components/ui';
import { P, useAuth } from '../../lib/auth';
import { errorMessage } from '../../lib/errors';

type ImportResult = Schemas['RecordImportOut'];

export function ReportsPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const [groupId, setGroupId] = useState('');
  const [yearId, setYearId] = useState('');
  const groups = useQuery({ queryKey: ['groups'], queryFn: async () => unwrap(await api.GET('/api/v1/groups')) });
  const years = useQuery({ queryKey: ['academic-years'], queryFn: async () => unwrap(await api.GET('/api/v1/academic-years')) });
  const query = new URLSearchParams();
  if (yearId) query.set('academic_year_id', yearId);
  if (groupId) query.set('group_id', groupId);
  const link = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 text-sm font-bold text-white hover:bg-indigo-700 sm:min-h-10';

  return (
    <div className="space-y-6 sm:space-y-8">
      <PageHeader eyebrow={t('nav.section.admin')} title={t('reports.title')} subtitle={t('reports.subtitle')} />
      <RecordLookup />
      {can(P.reportsExport) && (
        <Card>
          <CardHeader title={t('reports.exportTitle')} subtitle={t('reports.exportSubtitle')} />
          <div className="space-y-4 p-4 sm:p-6">
            <div className="grid gap-2 sm:grid-cols-2 lg:max-w-2xl">
              <Select aria-label={t('history.academicYear')} value={yearId} onChange={(e) => setYearId(e.target.value)}>
                <option value="">{t('history.allYears')}</option>
                {(years.data ?? []).map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.name}
                  </option>
                ))}
              </Select>
              <Select aria-label={t('common.group')} value={groupId} onChange={(e) => setGroupId(e.target.value)}>
                <option value="">{t('common.allGroups')}</option>
                {(groups.data ?? []).map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name} · {g.academic_year.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="grid gap-2 sm:flex">
              <a className={link} href={`/api/v1/reports/assignments.csv?${query.toString()}`}>
                <Download className="h-4 w-4" aria-hidden />
                {t('reports.exportButton')}
              </a>
              <a className={link.replace('bg-indigo-600', 'bg-[var(--color-brand)]').replace('hover:bg-indigo-700', 'hover:brightness-95')} href={`/api/v1/records/export.csv${groupId ? `?group_id=${groupId}` : ''}`}>
                <FileSpreadsheet className="h-4 w-4" aria-hidden />
                {t('reports.exportRecords')}
              </a>
            </div>
            <p className="text-xs text-gray-500">{t('reports.exportPrivacy')}</p>
          </div>
        </Card>
      )}
      {can(P.recordsImport) && <ImportCard />}
    </div>
  );
}

function RecordLookup() {
  const { t } = useTranslation();
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<Schemas['StudentOut'] | null>(null);
  const students = useQuery({
    queryKey: ['students', 'lookup', search],
    enabled: search.trim().length >= 2,
    queryFn: async () => unwrap(await api.GET('/api/v1/students', { params: { query: { search, limit: 20 } } })),
  });
  return (
    <Card>
      <CardHeader title={t('reports.recordTitle')} subtitle={t('reports.recordSubtitle')} />
      <div className="p-4 sm:p-6">
        <label className="relative block max-w-xl">
          <span className="sr-only">{t('common.search')}</span>
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" aria-hidden />
          <TextInput className="pl-9" placeholder={t('reports.recordSearch')} value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
        {search.trim().length >= 2 && (
          <ul className="mt-3 divide-y divide-gray-100 rounded-2xl border border-gray-100">
            {(students.data?.items ?? []).map((s) => (
              <li key={s.id}>
                <button type="button" onClick={() => setSelected(s)} className="flex w-full items-center gap-3 p-3 text-left hover:bg-gray-50">
                  <Initials name={s.full_name} />
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-bold">{s.full_name}</span>
                    <span className="block truncate text-xs text-gray-500">{[s.groups[0]?.name, s.idalu && `IDALU ${s.idalu}`].filter(Boolean).join(' · ') || s.email}</span>
                  </span>
                </button>
              </li>
            ))}
            {students.data?.items.length === 0 && <li className="p-3 text-sm text-gray-500">{t('tutor.noStudents')}</li>}
          </ul>
        )}
      </div>
      <Modal open={selected !== null} onClose={() => setSelected(null)} wide title={selected?.full_name ?? ''} subtitle={t('record.title')}>
        {selected && <StudentRecord studentId={selected.id} />}
      </Modal>
    </Card>
  );
}

function ImportCard() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState('');

  // Multipart upload: openapi-fetch sends JSON, so the file goes through fetch with the CSRF header.
  const upload = useMutation({
    mutationFn: async (dryRun: boolean) => {
      if (!file) throw new Error('no file');
      const body = new FormData();
      body.set('file', file);
      body.set('dry_run', String(dryRun));
      const response = await fetch('/api/v1/records/import', {
        method: 'POST',
        body,
        credentials: 'same-origin',
        headers: { 'X-CSRFToken': readCsrfToken() },
      });
      const data = (await response.json()) as ImportResult & { error?: { code: string; message: string; params?: Record<string, unknown> } };
      if (!response.ok) throw new ApiError(response.status, data.error?.code ?? `http_${response.status}`, data.error?.message ?? '', data.error?.params ?? {});
      return data;
    },
    onSuccess: (data) => {
      setError('');
      setResult(data);
      if (!data.dry_run) void queryClient.invalidateQueries({ queryKey: ['students'] });
    },
    onError: (e) => setError(errorMessage(t, e)),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    upload.mutate(true);
  };
  const errors = result?.rows.filter((r) => r.errors.length) ?? [];
  return (
    <Card>
      <CardHeader title={t('reports.importTitle')} subtitle={t('reports.importSubtitle')} />
      <form onSubmit={submit} className="space-y-4 p-4 sm:p-6">
        {error && <Alert>{error}</Alert>}
        <Alert kind="info">{t('reports.importTemplate')}</Alert>
        <input
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setResult(null);
          }}
          className="block w-full text-sm file:mr-3 file:min-h-11 file:rounded-xl file:border-0 file:bg-indigo-50 file:px-4 file:font-bold file:text-indigo-700"
          aria-label={t('reports.importFile')}
        />
        <div className="grid gap-2 sm:flex">
          <Button type="submit" variant="secondary" busy={upload.isPending && upload.variables === true} disabled={!file}>
            {t('reports.importPreview')}
          </Button>
          <Button
            variant="brand"
            busy={upload.isPending && upload.variables === false}
            disabled={!file || !result || !result.dry_run || errors.length > 0}
            onClick={() => upload.mutate(false)}
          >
            <Upload className="h-4 w-4" aria-hidden />
            {t('reports.importApply')}
          </Button>
        </div>
        {result && (
          <div className="space-y-3">
            <Alert kind={errors.length ? 'error' : 'success'}>
              {result.dry_run
                ? errors.length
                  ? t('reports.importHasErrors', { count: errors.length })
                  : t('reports.importReady', { students: result.students, sessions: result.sessions })
                : t('reports.importDone', { students: result.students, sessions: result.sessions })}
            </Alert>
            <ul className="max-h-80 divide-y divide-gray-100 overflow-y-auto rounded-2xl border border-gray-100">
              {result.rows.map((row) => (
                <li key={`${row.sheet}-${row.line}`} className="flex items-start gap-3 p-3 text-sm">
                  <Badge tone={row.errors.length ? 'red' : 'green'}>
                    {row.sheet} {row.line}
                  </Badge>
                  <span className="min-w-0">
                    <span className="block truncate font-bold">{row.label}</span>
                    {row.errors.length > 0 && (
                      <span className="block text-xs text-red-700">{row.errors.map((e) => t(`import.${e}`, { defaultValue: e })).join(' · ')}</span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {!result && !file && <EmptyState>{t('reports.importEmpty')}</EmptyState>}
        {upload.isPending && <Spinner />}
      </form>
    </Card>
  );
}
