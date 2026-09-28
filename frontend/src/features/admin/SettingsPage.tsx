import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { Alert, Badge, Button, Card, CardHeader, Field, Modal, PageHeader, Select, Spinner, Tabs, TextInput } from '../../components/ui';
import { LANGUAGES } from '../../i18n';
import { P, useAuth } from '../../lib/auth';
import { formatTime, weekdayName } from '../../lib/dates';
import { errorMessage } from '../../lib/errors';

type Tab = 'school' | 'slots' | 'ambits' | 'roles';

function useRun(keys: string[][]) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<{ kind: 'error' | 'success'; text: string } | null>(null);
  const mutation = useMutation({
    mutationFn: async (action: () => Promise<unknown>) => action(),
    onSuccess: () => {
      setMessage({ kind: 'success', text: t('common.saved') });
      keys.forEach((queryKey) => void queryClient.invalidateQueries({ queryKey }));
    },
    onError: (err) => setMessage({ kind: 'error', text: errorMessage(t, err) }),
  });
  return { run: mutation.mutate, busy: mutation.isPending, message };
}

export function SettingsPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const tabs: { id: Tab; label: string }[] = [];
  if (can(P.schoolManage)) {
    tabs.push({ id: 'school', label: t('settings.school') }, { id: 'slots', label: t('settings.timeSlots') }, { id: 'ambits', label: t('settings.ambits') });
  }
  if (can(P.rolesManage)) tabs.push({ id: 'roles', label: t('settings.roles') });
  const [tab, setTab] = useState<Tab>(tabs[0]?.id ?? 'school');
  return (
    <div>
      <PageHeader title={t('settings.title')} subtitle={t('settings.subtitle')} />
      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {tab === 'school' && <SchoolSettings />}
      {tab === 'slots' && <TimeSlots />}
      {tab === 'ambits' && <Ambits />}
      {tab === 'roles' && <Roles />}
    </div>
  );
}

function SchoolSettings() {
  const { t, i18n } = useTranslation();
  const school = useQuery({ queryKey: ['school'], queryFn: async () => unwrap(await api.GET('/api/v1/school')) });
  const { run, busy, message } = useRun([['school'], ['me']]);
  const [draft, setDraft] = useState<Partial<Schemas['SchoolPatch']>>({});
  if (school.isPending) return <Spinner />;
  if (!school.data) return null;
  const s = { ...school.data, ...draft };
  const weekdays = s.teaching_weekdays ?? [];
  const submit = (event: FormEvent) => {
    event.preventDefault();
    run(async () => {
      unwrap(await api.PATCH('/api/v1/school', { body: draft }));
      setDraft({});
    });
  };
  return (
    <Card className="max-w-3xl">
      <form onSubmit={submit} className="space-y-5 p-6">
        {message && <Alert kind={message.kind}>{message.text}</Alert>}
        <Field label={t('settings.schoolName')}>{(id) => <TextInput id={id} value={s.name ?? ''} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />}</Field>
        <div className="grid gap-4 md:grid-cols-2">
          <Field label={t('settings.defaultLanguage')}>
            {(id) => <Select id={id} value={s.default_language ?? 'ca'} onChange={(e) => setDraft({ ...draft, default_language: e.target.value })}>{LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}</Select>}
          </Field>
          <Field label={t('settings.timezone')}>{(id) => <TextInput id={id} value={s.timezone ?? ''} onChange={(e) => setDraft({ ...draft, timezone: e.target.value })} />}</Field>
        </div>
        <fieldset>
          <legend className="mb-2 text-xs font-bold uppercase tracking-wide text-gray-500">{t('settings.teachingWeekdays')}</legend>
          <div className="flex flex-wrap gap-2">
            {[0, 1, 2, 3, 4, 5, 6].map((d) => (
              <label key={d} className="inline-flex items-center gap-2 rounded-xl bg-gray-50 px-3 py-2 text-sm font-bold">
                <input type="checkbox" checked={weekdays.includes(d)} onChange={(e) => setDraft({ ...draft, teaching_weekdays: e.target.checked ? [...weekdays, d].sort() : weekdays.filter((x) => x !== d) })} />
                {weekdayName(d, i18n.language)}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="flex items-center gap-2 text-sm font-bold">
          <input type="checkbox" checked={s.enforce_capacity ?? false} onChange={(e) => setDraft({ ...draft, enforce_capacity: e.target.checked })} />
          {t('settings.enforceCapacity')}
        </label>
        <Field label={t('settings.primaryColor')}>{(id) => <input id={id} type="color" value={s.primary_color ?? '#3EA18C'} onChange={(e) => setDraft({ ...draft, primary_color: e.target.value.toUpperCase() })} className="h-10 w-20 rounded" />}</Field>
        <Button type="submit" busy={busy} disabled={Object.keys(draft).length === 0 || weekdays.length === 0}>{t('common.save')}</Button>
      </form>
    </Card>
  );
}

function TimeSlots() {
  const { t } = useTranslation();
  const slots = useQuery({ queryKey: ['time-slots'], queryFn: async () => unwrap(await api.GET('/api/v1/school/time-slots')) });
  const { run, busy, message } = useRun([['time-slots'], ['school']]);
  const [form, setForm] = useState({ name: '', start: '', end: '' });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    run(async () => {
      unwrap(await api.POST('/api/v1/school/time-slots', { body: { name: form.name, start_time: form.start, end_time: form.end, is_active: true } }));
      setForm({ name: '', start: '', end: '' });
    });
  };
  return (
    <Card className="max-w-3xl">
      <CardHeader title={t('settings.timeSlots')} subtitle={t('settings.timeSlotsHint')} />
      <div className="space-y-4 p-6">
        {message && <Alert kind={message.kind}>{message.text}</Alert>}
        <ul className="divide-y divide-gray-100">
          {(slots.data ?? []).map((slot) => (
            <li key={slot.id} className="flex items-center justify-between py-3">
              <span className="font-bold">{slot.name} · {formatTime(slot.start_time)}–{formatTime(slot.end_time)} {!slot.is_active && <Badge tone="gray">{t('settings.inactive')}</Badge>}</span>
              <span className="flex gap-2">
                <Button variant="secondary" busy={busy} onClick={() => run(async () => unwrap(await api.PATCH('/api/v1/school/time-slots/{slot_id}', { params: { path: { slot_id: slot.id } }, body: { is_active: !slot.is_active } })))}>
                  {slot.is_active ? t('settings.deactivate') : t('settings.activate')}
                </Button>
                <Button variant="danger" aria-label={t('common.delete')} busy={busy} onClick={() => run(async () => unwrap(await api.DELETE('/api/v1/school/time-slots/{slot_id}', { params: { path: { slot_id: slot.id } } })))}>
                  <Trash2 className="h-4 w-4" aria-hidden />
                </Button>
              </span>
            </li>
          ))}
        </ul>
        <form onSubmit={submit} className="grid gap-2 md:grid-cols-4">
          <TextInput aria-label={t('settings.slotName')} placeholder={t('settings.slotName')} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <TextInput aria-label={t('settings.start')} type="time" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} />
          <TextInput aria-label={t('settings.end')} type="time" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} />
          <Button type="submit" disabled={!form.name || !form.start || !form.end}>{t('common.add')}</Button>
        </form>
      </div>
    </Card>
  );
}

function Ambits() {
  const { t } = useTranslation();
  const ambits = useQuery({ queryKey: ['ambits'], queryFn: async () => unwrap(await api.GET('/api/v1/school/ambits')) });
  const { run, busy, message } = useRun([['ambits']]);
  const [name, setName] = useState('');
  const [color, setColor] = useState('#6366F1');
  return (
    <Card className="max-w-3xl">
      <CardHeader title={t('settings.ambits')} subtitle={t('settings.ambitsHint')} />
      <div className="space-y-4 p-6">
        {message && <Alert kind={message.kind}>{message.text}</Alert>}
        <ul className="divide-y divide-gray-100">
          {(ambits.data ?? []).map((a) => (
            <li key={a.id} className="flex items-center justify-between gap-3 py-3">
              <span className="flex items-center gap-3">
                <input type="color" aria-label={t('settings.color')} value={a.color} onChange={(e) => run(async () => unwrap(await api.PATCH('/api/v1/school/ambits/{ambit_id}', { params: { path: { ambit_id: a.id } }, body: { color: e.target.value.toUpperCase() } })))} className="h-8 w-10 rounded" />
                <span className="font-bold">{a.name}</span>
                {!a.is_active && <Badge>{t('settings.inactive')}</Badge>}
              </span>
              <span className="flex gap-2">
                <Button variant="secondary" busy={busy} onClick={() => run(async () => unwrap(await api.PATCH('/api/v1/school/ambits/{ambit_id}', { params: { path: { ambit_id: a.id } }, body: { is_active: !a.is_active } })))}>
                  {a.is_active ? t('settings.deactivate') : t('settings.activate')}
                </Button>
                <Button variant="danger" aria-label={t('common.delete')} busy={busy} onClick={() => run(async () => unwrap(await api.DELETE('/api/v1/school/ambits/{ambit_id}', { params: { path: { ambit_id: a.id } } })))}>
                  <Trash2 className="h-4 w-4" aria-hidden />
                </Button>
              </span>
            </li>
          ))}
        </ul>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); run(async () => { unwrap(await api.POST('/api/v1/school/ambits', { body: { name, color, is_active: true, position: (ambits.data?.length ?? 0) } })); setName(''); }); }}>
          <TextInput aria-label={t('settings.ambitName')} placeholder={t('settings.ambitName')} value={name} onChange={(e) => setName(e.target.value)} />
          <input type="color" aria-label={t('settings.color')} value={color} onChange={(e) => setColor(e.target.value.toUpperCase())} className="h-10 w-14 rounded" />
          <Button type="submit" disabled={!name.trim()}>{t('common.add')}</Button>
        </form>
      </div>
    </Card>
  );
}

function Roles() {
  const { t } = useTranslation();
  const roles = useQuery({ queryKey: ['roles'], queryFn: async () => unwrap(await api.GET('/api/v1/roles')) });
  const permissions = useQuery({ queryKey: ['permissions'], queryFn: async () => unwrap(await api.GET('/api/v1/roles/permissions')) });
  const { run, busy, message } = useRun([['roles']]);
  const [editing, setEditing] = useState<Schemas['RoleOut'] | 'new' | null>(null);
  return (
    <Card>
      <CardHeader title={t('settings.roles')} subtitle={t('settings.rolesHint')} actions={<Button onClick={() => setEditing('new')}>{t('settings.newRole')}</Button>} />
      <div className="p-6">
        {message && <Alert kind={message.kind}>{message.text}</Alert>}
        <ul className="divide-y divide-gray-100">
          {(roles.data ?? []).map((r) => (
            <li key={r.id} className="py-4">
              <div className="flex items-center justify-between gap-3">
                <p className="font-black">{r.name} <span className="font-mono text-xs text-gray-400">{r.code}</span> {r.is_system && <Badge tone="indigo">{t('settings.systemRole')}</Badge>}</p>
                {!r.is_system && (
                  <span className="flex gap-2">
                    <Button variant="secondary" onClick={() => setEditing(r)}>{t('common.edit')}</Button>
                    <Button variant="danger" busy={busy} onClick={() => window.confirm(t('settings.confirmDeleteRole', { name: r.name })) && run(async () => unwrap(await api.DELETE('/api/v1/roles/{role_id}', { params: { path: { role_id: r.id } } })))}>{t('common.delete')}</Button>
                  </span>
                )}
              </div>
              <div className="mt-2 flex flex-wrap gap-1">{r.permissions.map((p) => <Badge key={p}>{t(`permissions.${p}`, { defaultValue: p })}</Badge>)}</div>
            </li>
          ))}
        </ul>
      </div>
      {editing && (
        <RoleEditor
          role={editing === 'new' ? null : editing}
          all={permissions.data ?? []}
          onClose={() => setEditing(null)}
          onSave={(body) =>
            run(async () => {
              if (editing === 'new') unwrap(await api.POST('/api/v1/roles', { body }));
              else unwrap(await api.PATCH('/api/v1/roles/{role_id}', { params: { path: { role_id: editing.id } }, body: { name: body.name, permissions: body.permissions } }));
              setEditing(null);
            })
          }
        />
      )}
    </Card>
  );
}

function RoleEditor({ role, all, onClose, onSave }: { role: Schemas['RoleOut'] | null; all: string[]; onClose: () => void; onSave: (body: Schemas['RoleIn']) => void }) {
  const { t } = useTranslation();
  const [code, setCode] = useState(role?.code ?? '');
  const [name, setName] = useState(role?.name ?? '');
  const [perms, setPerms] = useState<string[]>(role?.permissions ?? []);
  return (
    <Modal open wide title={role ? t('settings.editRole') : t('settings.newRole')} onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); onSave({ code, name, permissions: perms }); }}>
        <div className="grid gap-4 md:grid-cols-2">
          <Field label={t('settings.roleCode')} hint={t('settings.roleCodeHint')}>{(id) => <TextInput id={id} disabled={Boolean(role)} value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} pattern="[A-Z][A-Z0-9_]{1,39}" />}</Field>
          <Field label={t('settings.roleName')}>{(id) => <TextInput id={id} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        </div>
        <fieldset className="grid gap-2 md:grid-cols-2">
          <legend className="mb-2 text-xs font-bold uppercase tracking-wide text-gray-500">{t('settings.permissions')}</legend>
          {all.map((p) => (
            <label key={p} className="flex items-start gap-2 rounded-xl bg-gray-50 p-2 text-sm">
              <input type="checkbox" className="mt-1" checked={perms.includes(p)} onChange={(e) => setPerms(e.target.checked ? [...perms, p] : perms.filter((x) => x !== p))} />
              <span><span className="block font-bold">{t(`permissions.${p}`, { defaultValue: p })}</span><span className="font-mono text-[10px] text-gray-400">{p}</span></span>
            </label>
          ))}
        </fieldset>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>{t('common.cancel')}</Button>
          <Button type="submit" disabled={!/^[A-Z][A-Z0-9_]{1,39}$/.test(code) || !name}>{t('common.save')}</Button>
        </div>
      </form>
    </Modal>
  );
}
