import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen } from '@testing-library/react';
import { api } from '../api/client';
import { AuthProvider, useAuth, type Me } from './auth';

// openapi-fetch captures `fetch` when the client is created, so replace it before imports run.
// Node's Request (unlike a browser's) needs absolute URLs; resolve them against a test origin.
const fetchMock = vi.hoisted(() => {
  const NativeRequest = globalThis.Request;
  globalThis.Request = class extends NativeRequest {
    constructor(input: RequestInfo | URL, init?: RequestInit) {
      super(typeof input === 'string' && input.startsWith('/') ? `http://ipa.test${input}` : input, init);
    }
  };
  const mock = vi.fn(async (input: Request) => {
    const status = new URL(input.url).pathname === '/api/v1/auth/csrf' ? 200 : 401;
    return new Response(JSON.stringify({ error: { code: 'not_authenticated' } }), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  });
  globalThis.fetch = mock as unknown as typeof fetch;
  return mock;
});

const SYNTHETIC_ME: Me = {
  id: '00000000-0000-4000-8000-000000000001',
  email: 'docent@escola-demo.test',
  full_name: 'Docent Sintètic',
  permissions: ['schedule.view.taught'],
  preferred_language: 'ca',
  roles: ['TEACHER'],
  school: {
    id: '00000000-0000-4000-8000-000000000002',
    name: 'Escola Demo',
    slug: 'escola-demo',
    default_language: 'ca',
    primary_color: '#4f46e5',
  } as Me['school'],
};

function Probe() {
  const auth = useAuth();
  if (auth.loading) return <p>loading</p>;
  return (
    <>
      <p>{auth.me ? auth.me.full_name : 'anonymous'}</p>
      <p>{`can view schedule: ${auth.can('schedule.view.taught')}, can view users: ${auth.can('users.view.all')}`}</p>
      <button type="button" onClick={() => auth.setMe(SYNTHETIC_ME)}>sign in</button>
    </>
  );
}

function renderWithAuth() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe('AuthProvider', () => {
  beforeEach(() => {
    fetchMock.mockClear();
  });

  it('shows the signed-in user after an initial 401 and a later unauthorized API call', async () => {
    renderWithAuth();
    // Initial /auth/me answers 401: the app knows it is signed out (no endless loading).
    expect(await screen.findByText('anonymous')).toBeInTheDocument();

    // Any other endpoint answering 401 resets the session state...
    await act(async () => {
      await api.GET('/api/v1/notifications');
    });
    expect(screen.getByText('anonymous')).toBeInTheDocument();

    // ...and a later login must still reach the observers of the `me` query.
    act(() => screen.getByRole('button', { name: 'sign in' }).click());
    expect(await screen.findByText('Docent Sintètic')).toBeInTheDocument();
  });

  it('exposes permission checks from the current user', async () => {
    renderWithAuth();
    await screen.findByText('anonymous');
    act(() => screen.getByRole('button', { name: 'sign in' }).click());
    await screen.findByText('Docent Sintètic');
    expect(screen.getByText('can view schedule: true, can view users: false')).toBeInTheDocument();
  });
});
