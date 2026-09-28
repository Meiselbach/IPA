import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Pencil, Plus, Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { api, unwrap, type Schemas } from '../../api/client';
import { Alert, Badge, Button, Card, EmptyState, Field, Modal, PageHeader, Select, Spinner, TextInput } from '../../components/ui';
import { errorMessage } from '../../lib/errors';

type Space = Schemas['SpaceOut'];
const KIND_SUGGESTIONS = ['Aula', 'Laboratori', 'Taller', 'Sala', 'Biblioteca', 'Gimnàs', 'Exterior'];

export function SpacesPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<Space | 'new' | null>(null);
  const [error, setError] = useState('');
  const spaces = useQuery({ queryKey: ['spaces'], queryFn: async () => unwrap(await api.GET('/api/v1/spaces')) });
  const remove = useMutation({
    mutationFn: async (id: string) => unwrap(await api.DELETE('/api/v1/spaces/{space_id}', { params: { path: { space_id: id } } })),
    onSuccess: () => {
      setError('');
      void queryClient.invalidateQueries({ queryKey: ['spaces'] });
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  return (
    <div>
      <PageHeader title={t('spaces.title')} subtitle={t('spaces.subtitle')} actions={<Button onClick={() => setEditing('new')}><Plus className="h-4 w-4" aria-hidden />{t('spaces.new')}</Button>} />
      {error && <Alert>{error}</Alert>}
      <Card>
        {spaces.isPending ? <Spinner /> : (spaces.data ?? []).length === 0 ? <div className="p-6"><EmptyState>{t('spaces.empty')}</EmptyState></div> : (
          <ul className="divide-y divide-gray-100">
            {spaces.data?.map((s) => (
              <li key={s.id} className="flex flex-col gap-3 p-5 md:flex-row md:items-center md:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-black">{s.name}</p>
                    {!s.is_available && <Badge tone="red">{t('spaces.unavailable')}</Badge>}
                    {s.ambit && <Badge tone="indigo">{s.ambit.name}</Badge>}
                  </div>
                  <p className="text-xs text-gray-500">{[s.kind, s.location, t('spaces.capacity', { count: s.capacity })].filter(Boolean).join(' · ')}</p>
                  {s.teachers && s.teachers.length > 0 && <p className="text-xs text-gray-500">{t('spaces.teachers')}: {s.teachers.map((x) => x.full_name).join(', ')}</p>}
                </div>
                <div className="flex gap-2">
                  <Button variant="secondary" onClick={() => setEditing(s)}><Pencil className="h-4 w-4" aria-hidden />{t('common.edit')}</Button>
                  <Button variant="danger" busy={remove.isPending} onClick={() => window.confirm(t('spaces.confirmDelete', { name: s.name })) && remove.mutate(s.id)} aria-label={t('common.delete')}>
                    <Trash2 className="h-4 w-4" aria-hidden />
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {editing && <SpaceEditor space={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
    </div>
  );
}

function SpaceEditor({ space, onClose }: { space: Space | null; onClose: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const ambits = useQuery({ queryKey: ['ambits'], queryFn: async () => unwrap(await api.GET('/api/v1/school/ambits')) });
  const [form, setForm] = useState({
    name: space?.name ?? '',
    ambitId: space?.ambit?.id ?? '',
    kind: space?.kind ?? 'Aula',
    capacity: space?.capacity ?? 25,
    location: space?.location ?? '',
    isAvailable: space?.is_available ?? true,
    position: space?.position ?? 0,
  });
  const [error, setError] = useState('');
  const save = useMutation({
    mutationFn: async () => {
      const common = { name: form.name, kind: form.kind, capacity: form.capacity, location: form.location, is_available: form.isAvailable, position: form.position };
      if (space) {
        return unwrap(await api.PATCH('/api/v1/spaces/{space_id}', { params: { path: { space_id: space.id } }, body: { ...common, ambit_id: form.ambitId || null, clear_ambit: !form.ambitId } }));
      }
      return unwrap(await api.POST('/api/v1/spaces', { body: { ...common, ambit_id: form.ambitId || null } }));
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['spaces'] });
      onClose();
    },
    onError: (err) => setError(errorMessage(t, err)),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <Modal open title={space ? t('spaces.edit') : t('spaces.new')} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert>{error}</Alert>}
        <Field label={t('spaces.name')}>{(id) => <TextInput id={id} required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
        <Field label={t('activities.ambit')}>
          {(id) => (
            <Select id={id} value={form.ambitId} onChange={(e) => setForm({ ...form, ambitId: e.target.value })}>
              <option value="">—</option>
              {(ambits.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </Select>
          )}
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('spaces.kind')}>
            {(id) => (
              <>
                <TextInput id={id} list="space-kinds" maxLength={40} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })} />
                <datalist id="space-kinds">{KIND_SUGGESTIONS.map((k) => <option key={k} value={k} />)}</datalist>
              </>
            )}
          </Field>
          <Field label={t('spaces.capacityLabel')}>{(id) => <TextInput id={id} type="number" min={1} max={1000} value={form.capacity} onChange={(e) => setForm({ ...form, capacity: Number(e.target.value) })} />}</Field>
        </div>
        <Field label={t('spaces.location')}>{(id) => <TextInput id={id} maxLength={100} value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />}</Field>
        <Field label={t('spaces.position')} hint={t('spaces.positionHint')}>{(id) => <TextInput id={id} type="number" min={0} max={1000} value={form.position} onChange={(e) => setForm({ ...form, position: Number(e.target.value) })} />}</Field>
        <label className="flex items-center gap-2 text-sm font-bold"><input type="checkbox" checked={form.isAvailable} onChange={(e) => setForm({ ...form, isAvailable: e.target.checked })} />{t('spaces.available')}</label>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>{t('common.cancel')}</Button>
          <Button type="submit" busy={save.isPending} disabled={!form.name || form.capacity < 1}>{t('common.save')}</Button>
        </div>
      </form>
    </Modal>
  );
}
