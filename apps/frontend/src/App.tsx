import { useEffect, useMemo, useState, type ReactNode } from 'react'
import type React from 'react'
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import {
  Activity,
  BookOpen,
  ChevronRight,
  CircleAlert,
  FolderKanban,
  GitPullRequest,
  LayoutDashboard,
  Moon,
  Network,
  Settings2,
  ShieldCheck,
  Sun,
  Ticket,
  Users,
  Workflow,
  Plus,
  Search,
  LogOut,
  ArrowLeft,
  GitBranch,
  Menu,
  X,
} from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogTrigger,
  DialogDescription,
} from './components/ui/dialog'
import {
  WorkflowGraph,
  type Run,
  type Repair,
  type Gate,
  type Issue,
  type Step,
} from './WorkflowGraph'
import './App.css'

type ApiState<T> = { data: T | null; loading: boolean; error: string | null }
type Organization = { id: string; name: string; slug: string }
type Project = { id: string; name: string; slug: string; status?: string }
const configuredApi = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'
const API = configuredApi.replace(/\/api\/?$/, '/api/v1')

let session: { access_token: string; refresh_token?: string } | null = null

function clearSession() {
  session = null
  refreshInFlight = null
  localStorage.removeItem('promisegate_token')
  localStorage.removeItem('promisegate_refresh_token')
}

let refreshInFlight: Promise<string | null> | null = null

async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight
  const refreshToken = session?.refresh_token
  if (!refreshToken) return null
  refreshInFlight = (async () => {
    const response = await fetch(`${API}/auth/refresh`, { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify({ refresh_token: refreshToken }) })
    if (!response.ok) return null
    const body = await response.json()
    const data = body.data ?? body
    if (!data.access_token || session?.refresh_token !== refreshToken) return null
    session = { access_token: data.access_token, refresh_token: data.refresh_token ?? refreshToken }
    return data.access_token
  })()
  try { return await refreshInFlight } finally { refreshInFlight = null }
}

async function authenticatedFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const makeRequest = (token: string | null) => fetch(`${API}${path}`, { ...init, credentials: 'include', headers: { Accept: 'application/json', ...(init.headers ?? {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) } })
  let response = await makeRequest(session?.access_token ?? null)
  if (response.status === 401 && path !== '/auth/refresh') {
    const token = await refreshAccessToken()
    if (token) response = await makeRequest(token)
    else { clearSession(); window.dispatchEvent(new Event('promisegate-session-expired')) }
  }
  return response
}

async function getJson<T>(path: string): Promise<T> {
  const response = await authenticatedFetch(path)
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`)
  const body = await response.json()
  return body.data ?? body.items ?? body
}

function useApi<T>(
  path: string,
  token: string | null,
  watch = false,
): ApiState<T> {
  const query = useQuery<T>({
    queryKey: [path],
    queryFn: () => getJson<T>(path),
    enabled: Boolean(token && path),
    retry: false,
    refetchInterval: watch ? 3000 : false,
  })
  return {
    data: query.error ? null : (query.data ?? null),
    loading: query.isLoading,
    error: query.error?.message ?? null,
  }
}

function DataState({
  state,
  empty,
}: {
  state: ApiState<unknown>
  empty: string
}) {
  if (state.loading)
    return (
      <div className="state">
        <span className="pulse" />
        Loading persisted records…
      </div>
    )
  if (state.error)
    return (
      <div className="state error">
        <CircleAlert size={18} />
        {state.error}
      </div>
    )
  if (!state.data || (Array.isArray(state.data) && state.data.length === 0))
    return (
      <div className="state">
        <Activity size={18} />
        {empty}
      </div>
    )
  return null
}

function Status({ value }: { value?: string }) {
  const normalized = value?.toLowerCase() ?? 'unknown'
  return (
    <span className={`status ${normalized}`}>
      <span />
      {value ?? 'UNKNOWN'}
    </span>
  )
}

async function patchJson<T>(path: string, payload: unknown): Promise<T> {
  const response = await authenticatedFetch(path, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
  if (!response.ok) throw new Error(`Request failed (${response.status})`)
  const body = await response.json()
  return body.data ?? body
}

async function postJson<T>(path: string, payload: unknown): Promise<T> {
  const response = await authenticatedFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!response.ok)
    throw new Error(
      `Request failed (${response.status}). Check your details and permissions.`,
    )
  const body = await response.json()
  return body.data ?? body
}

function Login({ onLogin, expired = false }: { onLogin: (token: string) => void; expired?: boolean }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setError('')
    try {
      const result = await postJson<{ access_token: string; refresh_token: string }>('/auth/login', {
        email,
        password,
      })
      session = result
      onLogin(result.access_token)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Login failed')
    }
  }
  return (
    <div className="login-screen">
      <form className="login-card" onSubmit={submit}>
        <div className="brand-mark">
          <img src="/promisegate-logo.png" alt="PromiseGate AI" />
        </div>
        <h1>Sign in to PromiseGate</h1>
        <p>
          Secure organization operations and customer-aware quality engineering.
        </p>
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </label>
        {expired && <div className="form-error">Your session expired. Sign in again to continue.</div>}
        {error && <div className="form-error">{error}</div>}
        <button className="primary" type="submit">
          Sign in
        </button>
      </form>
    </div>
  )
}

function App() {
  const [token, setToken] = useState<string | null>(null)
  const [client] = useState(() => new QueryClient())
  const [sessionExpired, setSessionExpired] = useState(false)
  useEffect(() => {
    clearSession()
    const expire = () => { client.clear(); setSessionExpired(true); setToken(null) }
    window.addEventListener('promisegate-session-expired', expire)
    return () => window.removeEventListener('promisegate-session-expired', expire)
  }, [client])
  if (!token) return <Login onLogin={value => { setSessionExpired(false); setToken(value) }} expired={sessionExpired} />
  return (
    <QueryClientProvider client={client}>
      <Workspace
        token={token}
        logout={() => {
          clearSession()
          client.clear()
          setToken(null)
        }}
      />
    </QueryClientProvider>
  )
}

function Workspace({ token, logout }: { token: string; logout: () => void }) {
  const client = useQueryClient()
  const [section, changeSection] = useState('Overview')
  const [mobile, setMobile] = useState(false)
  const [dark, setDark] = useState(
    () => localStorage.getItem('pg-theme') !== 'light',
  )
  const [org, setOrg] = useState('')
  const me = useApi<{ id: string; role: 'ADMIN' | 'QA_ENGINEER' | 'CUSTOMER'; full_name: string; email: string }>('/auth/me', token)
  const role = me.data?.role ?? 'CUSTOMER'
  const [ticketId, setTicketId] = useState('')
  function setSection(name: string) {
    changeSection(name)
    setMobile(false)
    setTicketId('')
    window.scrollTo(0, 0)
  }
  const organizations = useApi<Organization[]>(
    '/organizations?page_size=100',
    token,
  )
  const organizationId =
    organizations.data?.find((o) => o.id === org)?.id ??
    organizations.data?.[0]?.id
  const projects = useApi<Project[]>(
    organizationId
      ? `/organizations/${organizationId}/projects?page_size=100`
      : '',
    token,
  )
  const canViewInternalWorkflow = role !== 'CUSTOMER'
  const watching = section === 'Agent workflows' || Boolean(ticketId)
  const runs = useApi<Run[]>(
    canViewInternalWorkflow
      ? ticketId
        ? `/tickets/${ticketId}/agent-runs?page_size=100`
        : '/agent-runs?page_size=100'
      : '',
    token,
    watching || (section === 'Overview' && canViewInternalWorkflow),
  )
  const gates = useApi<Gate[]>(
    canViewInternalWorkflow ? '/promise-gates' : '',
    token,
    canViewInternalWorkflow && (watching || section === 'Repairs & PRs'),
  )
  const repairs = useApi<Repair[]>(
    canViewInternalWorkflow ? '/repair-runs' : '',
    token,
    canViewInternalWorkflow && (watching || section === 'Repairs & PRs'),
  )
  const ticket = useApi<Issue>(
    ticketId ? `/tickets/${ticketId}` : '',
    token,
    Boolean(ticketId),
  )
  const counts = useMemo(
    () => ({
      orgs: organizations.data?.length ?? 0,
      projects: projects.data?.length ?? 0,
      runs: runs.data?.length ?? 0,
      repairs: repairs.data?.length ?? 0,
    }),
    [organizations.data, projects.data, runs.data, repairs.data],
  )

  const navLabels = ['Overview', 'Organizations', 'Projects & repositories', 'Customers & members', 'Requirements', 'Support tickets', 'Agent workflows', 'Repairs & PRs', 'Settings']
  const nav = [
    ['Overview', LayoutDashboard],
    ['Organizations', Network],
    ['Projects & repositories', FolderKanban],
    ['Customers & members', Users],
    ['Requirements', ShieldCheck],
    ['Support tickets', Ticket],
    ['Agent workflows', Workflow],
    ['Repairs & PRs', GitPullRequest],
    ['Settings', Settings2],
  ] as const
  const recentRuns = runs.data?.slice(0, 5) ?? []
  const roleTabs: Record<string, string[]> = {
    ADMIN: navLabels,
    QA_ENGINEER: ['Overview', 'Requirements', 'Support tickets', 'Agent workflows', 'Repairs & PRs', 'Settings'],
    CUSTOMER: ['Overview', 'Support tickets', 'Settings'],
  }
  const visibleNav = nav.filter(([label]) => roleTabs[role].includes(label))
  if (!roleTabs[role].includes(section)) changeSection('Overview')
  const guide = tabGuides[section]
  return (
    <div className={dark ? 'app dark' : 'app'}>
      {mobile && (
        <button
          className="scrim"
          aria-label="Close menu"
          onClick={() => setMobile(false)}
        />
      )}
      <aside className={mobile ? 'sidebar open' : 'sidebar'}>
        <div className="brand">
          <div className="brand-mark">
            <img src="/promisegate-logo.png" alt="" />
          </div>
          PromiseGate <small>AI</small>
          <button
            className="mobile"
            onClick={() => setMobile(false)}
            aria-label="Close navigation"
          >
            <X />
          </button>
        </div>
        <label className="workspace">
          <Network size={17} />
          <select
            aria-label="Organization for projects"
            value={organizationId ?? ''}
            onChange={(e) => setOrg(e.target.value)}
          >
            {organizations.data?.length ? (
              organizations.data.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))
            ) : (
              <option>Workspace</option>
            )}
          </select>
        </label>
        <nav>
          {visibleNav.map(([label, Icon], i) => (
            <div key={label}>
              {[0, 1, 5, 8].includes(i) && (
                <small>
                  {i === 0
                    ? 'Dashboard'
                    : i === 1
                      ? 'Workspace'
                      : i === 5
                        ? 'Operations'
                        : 'Preferences'}
                </small>
              )}
              <button
                aria-current={section === label ? 'page' : undefined}
                className={section === label ? 'active' : ''}
                onClick={() => setSection(label)}
              >
                <Icon size={17} />
                {label}
              </button>
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button onClick={logout}>
            <LogOut size={17} />
            Logout
          </button>
        </div>
      </aside>
      <main className="main">
        <header>
          <div className="heading">
            <button
              aria-label="Open navigation"
              className="mobile"
              onClick={() => setMobile(true)}
            >
              <Menu />
            </button>
            <h1>{section}</h1>
          </div>
          <div className="header-actions">
            <Dialog key={section}>
              <DialogTrigger className="secondary">
                <BookOpen size={16} />
                How to use
              </DialogTrigger>
              <DialogContent className={dark ? 'modal dark' : 'modal'}>
                <DialogTitle>How to use · {section}</DialogTitle>
                <DialogDescription>{guide.description}</DialogDescription>
                <ol>
                  {guide.steps.map((step) => (
                    <li key={step}>{step}</li>
                  ))}
                </ol>
                <small>
                  Approved requirements stay under human control. Feature
                  requests do not trigger repairs.
                </small>
              </DialogContent>
            </Dialog>
            <button
              className="secondary"
              aria-label="Theme"
              onClick={() => {
                localStorage.setItem('pg-theme', dark ? 'light' : 'dark')
                setDark(!dark)
              }}
            >
              {dark ? <Sun size={17} /> : <Moon size={17} />}
            </button>
          </div>
        </header>
        {section === 'Overview' ? (
          <>
            <section className="metric-grid">
              <Metric
                icon={<Network />}
                label="Organizations"
                value={counts.orgs}
                note="authorized memberships"
              />
              <Metric
                icon={<FolderKanban />}
                label="Projects"
                value={counts.projects}
                note="registered projects"
              />
              <Metric
                icon={<Workflow />}
                label="Agent runs"
                value={counts.runs}
                note="persisted executions"
              />
              <Metric
                icon={<GitPullRequest />}
                label="Repairs"
                value={counts.repairs}
                note="durable repair runs"
              />
            </section>
            <div className="content-grid">
              <section className="panel wide">
                <PanelTitle
                  title="Agent workflow activity"
                  action="View all"
                  onClick={() => setSection('Agent workflows')}
                />
                <DataState
                  state={runs as ApiState<unknown>}
                  empty="No persisted agent runs are available yet."
                />
                {recentRuns.length > 0 && (
                  <div className="run-list">
                    {recentRuns.map((run) => (
                      <div className="run-row" key={run.id}>
                        <div className="run-icon">
                          <Workflow size={17} />
                        </div>
                        <div className="run-main">
                          <strong>{run.current_stage ?? 'Workflow run'}</strong>
                          <small>{run.id}</small>
                        </div>
                        <Status value={run.status} />
                        <time>
                          {run.created_at
                            ? new Date(run.created_at).toLocaleString()
                            : '—'}
                        </time>
                      </div>
                    ))}
                  </div>
                )}
              </section>
              <section className="panel">
                <PanelTitle title="Promise Gates" />
                <DataState
                  state={gates as ApiState<unknown>}
                  empty="No gate evaluations are available yet."
                />
                {gates.data && (
                  <div className="gate-list">
                    {gates.data.slice(0, 4).map((gate) => (
                      <div className="gate-row" key={gate.id}>
                        <div
                          className={`gate-mark ${gate.decision?.toLowerCase()}`}
                        >
                          <ShieldCheck size={15} />
                        </div>
                        <div>
                          <strong>
                            {gate.evaluation_type ?? 'Promise Gate'}
                          </strong>
                          <small>{gate.id}</small>
                        </div>
                        <Status value={gate.decision} />
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
            <div className="content-grid">
              <section className="panel">
                <PanelTitle
                  title="Repairs & pull requests"
                  action="Open repairs"
                  onClick={() => setSection('Repairs & PRs')}
                />
                <DataState
                  state={repairs as ApiState<unknown>}
                  empty="No repair runs or pull requests are recorded."
                />
                {repairs.data &&
                  repairs.data.slice(0, 4).map((repair) => (
                    <div className="repair-row" key={repair.id}>
                      <GitPullRequest size={16} />
                      <div>
                        <strong>{repair.final_outcome ?? repair.status}</strong>
                        <small>{repair.candidate_revision ?? repair.id}</small>
                      </div>
                      <Status value={repair.status} />
                    </div>
                  ))}
              </section>
              <section className="panel health">
                <PanelTitle title="System health" />
                <Health
                  label="Persisted workflow API"
                  value={
                    runs.loading
                      ? 'Checking'
                      : runs.error
                        ? 'Unavailable'
                        : 'Connected'
                  }
                  ok={!runs.loading && !runs.error}
                />
                <Health
                  label="Promise Gates API"
                  value={
                    gates.loading
                      ? 'Checking'
                      : gates.error
                        ? 'Unavailable'
                        : 'Connected'
                  }
                  ok={!gates.error && !gates.loading}
                />
                <Health
                  label="Repair API"
                  value={
                    repairs.loading
                      ? 'Checking'
                      : repairs.error
                        ? 'Unavailable'
                        : 'Connected'
                  }
                  ok={!repairs.error && !repairs.loading}
                />
              </section>
            </div>
          </>
        ) : watching ? (
          <>
            {ticketId && (
              <>
                <button className="back" onClick={() => setTicketId('')}>
                  <ArrowLeft size={16} />
                  All tickets
                </button>
                <DataState state={ticket} empty="Ticket unavailable" />
              </>
            )}
            {ticketId && role === 'CUSTOMER' ? <CustomerTicketStatus ticket={ticket.data} /> : <WorkflowMonitor
              key={ticketId}
              token={token}
              ticket={ticket.data}
              runs={runs}
              repairs={repairs}
              gates={gates}
            />}
          </>
        ) : section === 'Repairs & PRs' ? (
          <RepairReview repairs={repairs} gates={gates} />
        ) : section === 'Settings' ? (
          <section className="panel">
            <SettingsPanel />
          </section>
        ) : (
          <ManagementPage
            key={section + organizationId}
            role={role}
            section={section}
            organizationId={organizationId}
            token={token}
            onTicket={setTicketId}
            onCreated={() => void client.invalidateQueries()}
          />
        )}
      </main>
    </div>
  )
}
function CustomerTicketStatus({ ticket }: { ticket: Issue | null }) {
  const lifecycle = ['RECEIVED', 'TRIAGING', 'INVESTIGATING', 'AWAITING_INFORMATION', 'REPRODUCED', 'VERIFYING', 'AWAITING_REVIEW', 'RESOLVED', 'CLOSED']
  const currentIndex = ticket ? Math.max(lifecycle.indexOf(ticket.status), 0) : -1
  return <section className="customer-ticket-flow"><div className="panel customer-ticket-status"><PanelTitle title="Your ticket workflow" /><p className="form-help">This is the customer-visible flow for this specific ticket. Internal agent execution and staff-only evidence remain protected.</p>{ticket ? <><div className="ticket-identity"><Status value={ticket.status} /><strong>{ticket.ticket_number ?? ticket.id}</strong><span>{ticket.title}</span></div><dl><dt>Created</dt><dd>{ticket.created_at ? new Date(ticket.created_at).toLocaleString() : '—'}</dd><dt>Current status</dt><dd>{ticket.status}</dd></dl></> : <div className="state">Loading ticket details…</div>}</div><div className="panel ticket-flow-panel"><PanelTitle title="Lifecycle progress" /><div className="customer-flow-nodes">{lifecycle.map((stage, index) => <div className={`customer-flow-node ${index < currentIndex ? 'complete' : ''} ${index === currentIndex ? 'current' : ''}`} key={stage}><span>{index < currentIndex ? '✓' : index + 1}</span><div><strong>{stage.replaceAll('_', ' ')}</strong><small>{index < currentIndex ? 'Completed' : index === currentIndex ? 'Current stage' : 'Pending'}</small></div></div>)}</div></div></section>
}

function WorkflowMonitor({
  runs,
  ticket,
  repairs,
  gates,
  token,
}: {
  runs: ApiState<Run[]>
  ticket: Issue | null
  repairs: ApiState<Repair[]>
  gates: ApiState<Gate[]>
  token: string
}) {
  const [picked, pick] = useState('')
  const run = picked ? runs.data?.find((r) => r.id === picked) : runs.data?.[0]
  const evidence = useApi<Array<{ id: string; evidence_type: string; source_reference?: string; exit_code?: number; stdout?: string }>>(
    run ? '/agent-runs/' + run.id + '/evidence?page_size=100' : '', token, true,
  )
  const steps = useApi<Step[]>(
    run ? `/agent-runs/${run.id}/steps?page_size=100` : '',
    token,
    true,
  )
  return (
    <section className="panel monitor">
      <div className="tools">
        <div>
          <h2>{ticket?.title ?? 'Ticket workflow'}</h2>
          <small>
            {ticket?.status}{' '}
            {runs.error ? 'Refresh failed' : <span className="live-indicator"><span aria-hidden="true" />Live · refreshes every 3 seconds</span>}
          </small>
        </div>
        {Boolean(runs.data?.length) && (
          <select
            aria-label="Workflow run"
            value={picked}
            onChange={(e) => pick(e.target.value)}
          >
            <option value="">Follow newest run</option>
            {runs.data?.map((r) => (
              <option key={r.id} value={r.id}>
                {r.id.slice(0, 8)} · {r.current_stage} · {r.status}
              </option>
            ))}
          </select>
        )}
      </div>
      {!runs.loading && !runs.error && ticket?.status === 'RECEIVED' && !runs.data?.length && (
        <div className="workflow-warning" role="alert">
          <CircleAlert size={17} />
          <div>
            <strong>WORKFLOW_NOT_STARTED</strong>
            <span>No agent run is attached to this ticket. Check that the ticket is assigned to an active project and that its project worker is running.</span>
          </div>
        </div>
      )}
      {picked && !run && !runs.error && (
        <p>Selected run unavailable. Choose another run.</p>
      )}
      {[runs, steps, gates, repairs].map(
        (state, i) =>
          state.error && (
            <p key={i} className="form-error">
              {['Runs', 'Steps', 'Gates', 'Repairs'][i]} unavailable ·{' '}
              {state.error}
            </p>
          ),
      )}
      {evidence.error && <p role="alert">Evidence unavailable · {evidence.error}</p>}
      {evidence.data?.map(item => (
        <details key={item.id}>
          <summary>{item.evidence_type.replaceAll('_', ' ')} · {item.source_reference}</summary>
          <p>Evidence {item.id}{typeof item.exit_code === 'number' && ' · Exit ' + item.exit_code}</p>
          {item.stdout && <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{item.stdout}</pre>}
        </details>
      ))}
      <WorkflowGraph
        key={run?.id}
        run={run}
        ticket={ticket}
        steps={steps.data ?? []}
        gates={gates.data ?? []}
        repairs={repairs.data ?? []}
      />
    </section>
  )
}
function RepairReview({
  repairs,
  gates,
}: {
  repairs: ApiState<Repair[]>
  gates: ApiState<Gate[]>
}) {
  const [id, setId] = useState('')
  const selected = repairs.data?.find((r) => r.id === id) ?? repairs.data?.[0]
  const pullRequest = /^pr:\d+:(https:\/\/github\.com\/[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+\/pull\/\d+)$/.exec(
    selected?.workspace_reference ?? '',
  )?.[1]
  return (
    <section className="review-layout">
      <div className="panel">
        <PanelTitle title="Repair attempts and candidate review" />
        <DataState
          state={repairs as ApiState<unknown>}
          empty="No persisted repair attempts are available."
        />
        {repairs.data?.map((repair) => (
          <button
            className={
              selected?.id === repair.id ? 'review-row active' : 'review-row'
            }
            key={repair.id}
            onClick={() => setId(repair.id)}
          >
            <GitPullRequest size={16} />
            <span>
              <strong>{repair.final_outcome ?? repair.status}</strong>
              <small>{repair.id}</small>
            </span>
            <Status value={repair.status} />
          </button>
        ))}
      </div>
      <div className="panel detail-panel">
        <PanelTitle title="Candidate evidence" />
        {selected ? (
          <div className="detail-body">
            <Status value={selected.status} />
            <dl>
              <dt>Candidate revision</dt>
              <dd>{selected.candidate_revision ?? 'Not recorded'}</dd>
              <dt>Source tree hash</dt>
              <dd>{selected.candidate_source_tree_hash ?? 'Not recorded'}</dd>
              <dt>{pullRequest ? 'GitHub review' : 'Workspace'}</dt>
              <dd>
                {pullRequest ? (
                  <a href={pullRequest} target="_blank" rel="noopener noreferrer">
                    Open pull request
                  </a>
                ) : selected.workspace_reference ?? 'Not recorded'}
              </dd>
              <dt>Related gates</dt>
              <dd>
                {gates.data?.filter(
                  (gate) =>
                    gate.id === selected.pre_repair_gate_id ||
                    gate.id === selected.post_repair_gate_id,
                ).length
                  ? 'Recorded'
                  : 'No matching gate record returned'}
              </dd>
            </dl>
          </div>
        ) : (
          <div className="empty-detail compact">
            <ShieldCheck size={24} />
            <p>
              Select a repair to inspect only its persisted candidate
              references.
            </p>
          </div>
        )}
      </div>
    </section>
  )
}

function ManagementPage({
  role,
  section,
  organizationId,
  token,
  onCreated,
  onTicket,
}: {
  onTicket: (id: string) => void
  section: string
  organizationId?: string
  role: 'ADMIN' | 'QA_ENGINEER' | 'CUSTOMER'
  token: string
  onCreated: () => void
}) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [values, setValues] = useState<Record<string, string>>({})
  const [filter, setFilter] = useState('')
  const [project, setProject] = useState('')
  const requirements = useApi<
    Array<{
      id: string
      title: string
      requirement_key: string
      status: string
      version: number
    }>
  >(section === 'Requirements' ? '/requirements?page_size=100' : '', token)
  const organizations = useApi<
    Array<{ id: string; name: string; slug: string; status: string }>
  >('/organizations?page_size=100', token)
  const customersPage = section === 'Customers & members'
  const users = useApi<
    Array<{ id: string; full_name: string; email: string; role: string }>
  >(customersPage ? '/users?page_size=100' : '', token)
  const tenants = useApi<
    Array<{ id: string; name: string; slug: string; status: string }>
  >(customersPage ? '/tenants?page_size=100' : '', token)
  const projects = useApi<
    Array<{ id: string; name: string; project_code: string; status: string; organization_id?: string }>
  >(
    organizationId
      ? `/organizations/${organizationId}/projects?page_size=100`
      : '',
    token,
  )
  const ticketCustomers = useApi<Array<{ customer_tenant_id: string; customer_name: string; status: string }>>(
    section === 'Support tickets' && role !== 'CUSTOMER' && values.project_id
      ? `/organizations/projects/${values.project_id}/customers?page_size=100` : '', token,
  )
  const selectedProjectId = (values.mode === 'profile' && values.project_id) || project || projects.data?.[0]?.id
  const repositories = useApi<
    Array<{
      id: string
      repository_name: string
      provider: string
      workspace_reference: string
      status: string
    }>
  >(
    section === 'Projects & repositories' && selectedProjectId
      ? `/organizations/projects/${selectedProjectId}/repositories?page_size=100`
      : '',
    token,
  )
  const tickets = useApi<
    Array<{
      id: string
      ticket_number?: string
      title: string
      status: string
      priority?: string
      created_at?: string
      updated_at?: string
    }>
  >(section === 'Support tickets' ? '/tickets?page_size=100' : '', token)
  const set =
    (key: string) =>
    (
      event: React.ChangeEvent<
        HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
      >,
    ) =>
      setValues((current) => ({ ...current, [key]: event.target.value }))
  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setError('')
    setMessage('')
    setSaving(true)
    try {
      if (section === 'Organizations')
        await postJson('/organizations', {
          name: values.name,
          slug: values.slug,
        })
      else if (section === 'Customers & members') {
        const tenant = await postJson<{ id: string }>('/tenants', {
          name: values.customer_name,
          slug: values.customer_slug,
          contact_email: values.email,
          description: values.description,
        })
        await postJson('/users', {
          full_name: values.full_name,
          email: values.email,
          password: values.password,
          role: 'CUSTOMER',
          tenant_id: tenant.id,
        })
        if (values.project_id)
          await postJson(`/organizations/projects/${values.project_id}/customers`, {
            customer_tenant_id: tenant.id,
          })
      } else if (
        section === 'Projects & repositories' &&
        values.mode === 'repository'
      )
        await postJson(
          `/organizations/projects/${values.project_id}/repositories`,
          {
            repository_name: values.repository_name,
            provider: values.provider || 'LOCAL_WORKSPACE',
            repository_url: values.repository_url || undefined,
            workspace_reference: values.workspace_reference,
            default_branch: values.default_branch || 'main',
            technology_stack: (values.technology_stack || '')
              .split(',')
              .map((item) => item.trim())
              .filter(Boolean),
          },
        )
      else if (section === 'Projects & repositories' && values.mode === 'profile') {
        const repo = repositories.data?.find(r => r.id === values.repository_id)
        if (!repo || !values.project_id) throw new Error('Choose a registered repository.')
        const node = values.runner === 'NPM_TEST'
        await postJson(`/organizations/projects/${values.project_id}/execution-profiles`, {
          repository_id: repo.id,
          runner_type: node ? 'NPM_TEST' : 'PYTEST',
          executable_reference: node ? 'node' : '.venv/Scripts/python.exe',
          working_directory: repo.workspace_reference,
          approved_command_templates: [node ? 'node --test {selector}' : 'pytest {selector} -q --maxfail=1'],
          approved_test_roots: [values.test_root],
          allowed_source_roots: [values.source_root],
          protected_paths: [values.test_root, '.env', '.git', '.github', 'node_modules', 'data'],
        })
      }
      else if (section === 'Projects & repositories')
        await postJson(`/organizations/${organizationId}/projects`, {
          organization_id: organizationId,
          project_code: values.project_code,
          name: values.name,
          description: values.description,
          default_branch: values.default_branch || 'main',
          execution_policy: 'BUG_FIX_ONLY',
        })
      else if (section === 'Support tickets')
        await postJson('/tickets', {
          title: values.title,
          description: values.description,
          project_id: values.project_id || undefined,
          tenant_id: role === 'CUSTOMER' ? undefined : values.tenant_id,
          expected_behavior: values.expected_behavior,
          actual_behavior: values.actual_behavior,
          classification: values.classification || 'UNCLASSIFIED',
        })
      else if (section === 'Requirements')
        await postJson('/requirements', {
          requirement_key: values.requirement_key,
          scope: values.scope || 'PROJECT',
          project_id: values.project_id,
          title: values.title,
          description: values.description,
          module: values.module,
          business_rule: values.business_rule,
          expected_behavior: values.expected_behavior,
          acceptance_criteria: [values.acceptance_criteria],
          source_type: 'APPROVED_SPECIFICATION',
          priority: values.priority || 'MEDIUM',
        })
      else throw new Error('This management action is not available yet')
      if (values.mode === 'repository') setProject(values.project_id)
      setFilter('')
      setMessage('Record saved.')
      setValues({})
      setFormOpen(false)
      onCreated()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Request failed')
    } finally {
      setSaving(false)
    }
  }
  const formTitle =
    section === 'Organizations'
      ? 'Create organization'
      : section === 'Customers & members'
        ? 'Register customer and member'
        : section === 'Projects & repositories'
          ? 'Register project'
          : section === 'Support tickets'
            ? 'Submit support ticket'
            : section === 'Requirements'
              ? 'Propose requirement version'
              : `${section} records`
  function projectField(required = true) {
    return (
      <label>
        {section === 'Support tickets' ? 'Assigned project' : 'Project'}{required ? '' : ' (optional)'}
        <select
          required={required}
          value={values.project_id ?? ''}
          onChange={set('project_id')}
        >
          <option value="">Select a project</option>
          {projects.data?.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} · {p.project_code}
            </option>
          ))}
        </select>
      </label>
    )
  }
  const form =
    section === 'Organizations' ? (
      <>
        <Field
          label="Organization name"
          name="name"
          value={values.name}
          onChange={set('name')}
          required
        />
        <Field
          label="Slug"
          name="slug"
          value={values.slug}
          onChange={set('slug')}
          required
        />
      </>
    ) : section === 'Customers & members' ? (
      <>
        <Field
          label="Customer organization name"
          name="customer_name"
          value={values.customer_name}
          onChange={set('customer_name')}
          required
        />
        <label>
          Organization
          <select value={values.organization_id ?? organizationId ?? ''} onChange={set('organization_id')} required>
            <option value="">Select an organization</option>
            {organizations.data?.map((organization) => <option key={organization.id} value={organization.id}>{organization.name}</option>)}
          </select>
        </label>
        <Field
          label="Customer slug"
          name="customer_slug"
          value={values.customer_slug}
          onChange={set('customer_slug')}
          required
        />
        <label>
          Assign customer to project
          <select value={values.project_id ?? ''} onChange={set('project_id')} required>
            <option value="">Select a project</option>
            {projects.data?.filter((project) => !values.organization_id || project.organization_id === values.organization_id).map((project) => (
              <option key={project.id} value={project.id}>
                {project.name} · {project.project_code}
              </option>
            ))}
          </select>
          <small className="form-help">The customer will only see and submit tickets for this assigned project.</small>
        </label>
        <Field
          label="Member full name"
          name="full_name"
          value={values.full_name}
          onChange={set('full_name')}
          required
        />
        <Field
          label="Member email"
          name="email"
          value={values.email}
          onChange={set('email')}
          required
        />
        <Field
          label="Temporary password (minimum 12 characters)"
          name="password"
          value={values.password}
          onChange={set('password')}
          required
        />
        <Field
          label="Description"
          name="description"
          value={values.description}
          onChange={set('description')}
          multiline
        />
      </>
    ) : section === 'Projects & repositories' ? (
      <>
        <label>
          Onboarding action
          <select value={values.mode || 'project'} onChange={set('mode')}>
            <option value="project">Create project</option>
            <option value="repository">Register repository</option>
            <option value="profile">Approve execution profile</option>
          </select>
        </label>
        {values.mode === 'profile' ? (
          <>
            {projectField()}
            <label>Registered repository
              <select required disabled={!values.project_id} value={values.repository_id ?? ''} onChange={set('repository_id')}>
                <option value="">Choose a repository</option>
                {values.project_id && repositories.data?.filter(r => r.status === 'ACTIVE').map(r =>
                  <option key={r.id} value={r.id}>{r.repository_name} ({r.workspace_reference})</option>)}
              </select>
            </label>
            {repositories.error && <span role="alert">{repositories.error}</span>}
            <label>Test runner
              <select value={values.runner || 'PYTEST'} onChange={set('runner')}>
                <option value="PYTEST">Python / pytest</option>
                <option value="NPM_TEST">Node / node --test</option>
              </select>
            </label>
            <Field label="Allowed source directory" name="source_root" value={values.source_root} onChange={set('source_root')} required />
            <Field label="Protected test directory" name="test_root" value={values.test_root} onChange={set('test_root')} required />
            <p>Saving approves a new profile version. Only approve reviewed code in a restricted worker environment.</p>
          </>
        ) : values.mode === 'repository' ? (
          <>
            {projectField()}
            <Field
              label="Repository name"
              name="repository_name"
              value={values.repository_name}
              onChange={set('repository_name')}
              required
            />
            <label>
              Provider
              <select
                value={values.provider || 'LOCAL_WORKSPACE'}
                onChange={set('provider')}
              >
                <option>LOCAL_WORKSPACE</option>
                <option>GITHUB</option>
                <option>GIT</option>
              </select>
            </label>
            <Field
              label="Default branch"
              name="default_branch"
              value={values.default_branch}
              onChange={set('default_branch')}
            />
            <Field
              label="Managed workspace reference"
              name="workspace_reference"
              value={values.workspace_reference}
              onChange={set('workspace_reference')}
              required
            />
            <Field
              label={values.provider === "GITHUB" ? "GitHub URL (https://github.com/owner/repo)" : "Remote URL (optional)"}
              required={values.provider === "GITHUB"}
              name="repository_url"
              value={values.repository_url}
              onChange={set('repository_url')}
            />
            <Field
              label="Technology stack (comma separated)"
              name="technology_stack"
              value={values.technology_stack}
              onChange={set('technology_stack')}
            />
          </>
        ) : (
          <>
            <Field
              label="Project code"
              name="project_code"
              value={values.project_code}
              onChange={set('project_code')}
              required
            />
            <Field
              label="Project name"
              name="name"
              value={values.name}
              onChange={set('name')}
              required
            />
            <Field
              label="Description"
              name="description"
              value={values.description}
              onChange={set('description')}
            />
            <Field
              label="Default branch"
              name="default_branch"
              value={values.default_branch}
              onChange={set('default_branch')}
            />
          </>
        )}{' '}
      </>
    ) : section === 'Support tickets' ? (
      <>
        <Field
          label="Title"
          name="title"
          value={values.title}
          onChange={set('title')}
          required
        />
        <Field
          label="Description"
          name="description"
          value={values.description}
          onChange={set('description')}
          required
          multiline
        />
        <Field
          label="Expected behavior"
          name="expected_behavior"
          value={values.expected_behavior}
          onChange={set('expected_behavior')}
        />
        <Field
          label="Actual behavior"
          name="actual_behavior"
          value={values.actual_behavior}
          onChange={set('actual_behavior')}
        />
        {projectField(role !== 'CUSTOMER')}
        {role !== 'CUSTOMER' && (
          <label>Customer
            <select required value={values.tenant_id ?? ''} onChange={set('tenant_id')}>
              <option value="">{ticketCustomers.loading ? 'Loading customers...' : 'Select a linked customer'}</option>
              {ticketCustomers.data?.filter(c => c.status === 'ACTIVE').map(c =>
                <option key={c.customer_tenant_id} value={c.customer_tenant_id}>{c.customer_name}</option>)}
            </select>
            {ticketCustomers.error && <span role="alert">{ticketCustomers.error}</span>}
          </label>
        )}
      </>
    ) : section === 'Requirements' ? (
      <>
        <Field
          label="Requirement key"
          name="requirement_key"
          value={values.requirement_key}
          onChange={set('requirement_key')}
          required
        />
        {projectField()}
        <Field
          label="Title"
          name="title"
          value={values.title}
          onChange={set('title')}
          required
        />
        <Field
          label="Description"
          name="description"
          value={values.description}
          onChange={set('description')}
          required
          multiline
        />
        <Field
          label="Module"
          name="module"
          value={values.module}
          onChange={set('module')}
          required
        />
        <Field
          label="Business rule"
          name="business_rule"
          value={values.business_rule}
          onChange={set('business_rule')}
          required
          multiline
        />
        <Field
          label="Expected behavior"
          name="expected_behavior"
          value={values.expected_behavior}
          onChange={set('expected_behavior')}
          required
          multiline
        />
        <Field
          label="Acceptance criteria"
          name="acceptance_criteria"
          value={values.acceptance_criteria}
          onChange={set('acceptance_criteria')}
          required
          multiline
        />
      </>
    ) : null
  const customers = customersPage
  const sources =
    section === 'Organizations'
      ? [organizations]
      : customers
        ? [tenants, users]
        : section === 'Requirements'
          ? [requirements]
          : section === 'Support tickets'
            ? [tickets]
            : [projects, repositories]
  const rows: Array<{
    id: string
    title: string
    kind: string
    detail: string
    status: string
  }> =
    section === 'Organizations'
      ? (organizations.data ?? []).map((o) => ({
          ...o,
          title: o.name,
          kind: 'Organization',
          detail: o.slug,
        }))
      : customers
        ? [
            ...(tenants.data ?? []).map((t) => ({
              ...t,
              title: t.name,
              kind: 'Customer',
              detail: t.slug,
            })),
            ...(users.data ?? []).map((u) => ({
              ...u,
              title: u.full_name,
              kind: 'Member',
              detail: u.email,
              status: u.role,
            })),
          ]
        : section === 'Requirements'
          ? (requirements.data ?? []).map((r) => ({
              ...r,
              kind: 'Requirement',
              detail: `${r.requirement_key} · v${r.version}`,
            }))
          : section === 'Support tickets'
            ? (tickets.data ?? []).map((t) => ({
                ...t,
                kind: t.priority ?? 'Ticket',
                detail: t.ticket_number ?? t.id.slice(0, 8),
              }))
            : [
                ...(projects.data ?? []).map((p) => ({
                  ...p,
                  title: p.name,
                  kind: 'Project',
                  detail: p.project_code,
                })),
                ...(repositories.data ?? []).map((r) => ({
                  ...r,
                  title: r.repository_name,
                  kind: 'Repository',
                  detail: r.provider + ' · ' + r.workspace_reference,
                })),
              ]
  const visible = rows.filter((r) =>
    [r.title, r.detail, r.kind, r.status, r.id]
      .join(' ')
      .toLowerCase()
      .includes(filter.trim().toLowerCase()),
  )
  const canCreate = role === 'ADMIN' || ((role === 'QA_ENGINEER' || role === 'CUSTOMER') && (section === 'Support tickets' || section === 'Requirements'))
  const customerAction = async (id: string, kind: string, action: 'activate' | 'deactivate' | 'delete') => {
    try {
      const status = action === 'activate' ? 'ACTIVE' : action === 'deactivate' ? 'INACTIVE' : kind === 'Customer' ? 'ARCHIVED' : 'INACTIVE'
      await patchJson(kind === 'Customer' ? `/tenants/${id}` : `/users/${id}/status`, { status })
      setMessage(`${kind} ${action}d.`)
      onCreated()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Customer action failed') }
  }
  const approveRequirement = async (id: string) => {
    try {
      await postJson(`/requirements/${id}/approve`, { notes: 'Approved by an administrator for the reviewed workflow.' })
      setMessage('Requirement approved and activated.')
      onCreated()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Requirement approval failed') }
  }
  return (
    <section className={`panel directory ${customers ? 'customer-directory' : ''}`}>
      <div className="tools">
        <label className="search">
          <Search size={16} />
          <input
            type="search"
            placeholder="Search records"
            aria-label="Search records"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </label>
        {section === 'Projects & repositories' && projects.data?.length ? (
          <select
            aria-label="Show repositories for project"
            value={selectedProjectId}
            onChange={(e) => setProject(e.target.value)}
          >
            {projects.data.map((p) => (
              <option key={p.id} value={p.id}>
                Repositories · {p.name}
              </option>
            ))}
          </select>
        ) : null}
        <Dialog
          open={formOpen}
          onOpenChange={(open) => {
            setError('')
            setMessage('')
            setFormOpen(open)
            if (!open) setValues({})
          }}
        >
          {canCreate && <DialogTrigger className="primary">
            <Plus size={16} />
            {section === 'Projects & repositories'
              ? 'New project or repository'
              : formTitle}
          </DialogTrigger>}
          <DialogContent
            className={
              localStorage.getItem('pg-theme') === 'light'
                ? 'modal'
                : 'modal dark'
            }
          >
            <DialogTitle>
              {values.mode === 'profile' ? 'Approve execution profile' : values.mode === 'repository' ? 'Register repository' : formTitle}
            </DialogTitle>
            <form className="entity-form" onSubmit={submit}>
              {form}
              <DropdownHint section={section} values={values} />
              {error && (
                <div role="alert" className="form-error">
                  {error}
                </div>
              )}
              <div className="modal-actions">
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    setValues({})
                    setFormOpen(false)
                  }}
                >
                  Cancel
                </button>
                <button className="primary" disabled={saving} type="submit">
                  {saving ? 'Saving…' : 'Save securely'}
                </button>
              </div>
            </form>
          </DialogContent>
        </Dialog>
      </div>
      {message && <p role="status">{message}</p>}
      {sources.map(
        (source, i) =>
          source.error && (
            <div key={i} className="form-error">
              {source.error}
            </div>
          ),
      )}
      <div className="record labels">
        <span>Name</span>
        <span>{section === 'Support tickets' ? 'Priority' : 'Type'}</span>
        <span>Reference</span>
        <span>{customers ? 'Status / role' : 'Status'}</span>
      </div>
      {visible.map((r) => {
        const content = (
          <>
            <div className="identity">
              <div className="tile">
                {r.kind === 'Repository' ? (
                  <GitBranch size={17} />
                ) : (
                  r.title.slice(0, 1).toUpperCase()
                )}
              </div>
              <div>
                <strong>{r.title}</strong>
                <small>{r.id}</small>
              </div>
            </div>
            <span>{r.kind}</span>
            <span>{r.detail}</span>
            <Status value={r.status} />
          </>
        )
        return section === 'Support tickets' ? (
          <button key={r.id} className="record" onClick={() => onTicket(r.id)}>
            {content}
            <ChevronRight size={17} />
          </button>
        ) : (
          <div key={r.id} className="record">
            {content}
            {customers && <div className="record-actions"><EditCustomerDialog id={r.id} kind={r.kind} title={r.title} detail={r.detail} onSaved={onCreated} /><button type="button" onClick={() => customerAction(r.id, r.kind, r.status === 'ACTIVE' ? 'deactivate' : 'activate')}>{r.status === 'ACTIVE' ? 'Deactivate' : 'Activate'}</button><button type="button" className="danger-action" onClick={() => customerAction(r.id, r.kind, 'delete')}>Archive</button></div>}
            {section === 'Requirements' && role === 'ADMIN' && r.status === 'PROPOSED' && <div className="record-actions"><button type="button" onClick={() => void approveRequirement(r.id)}>Approve requirement</button></div>}
          </div>
        )
      })}
      {!visible.length && (
        <div className="state">
          {sources.some((state) => state.loading)
            ? 'Loading records…'
            : filter
              ? 'No matching records'
              : sources.some((state) => state.error)
                ? 'Records unavailable'
                : 'No records yet'}
        </div>
      )}
    </section>
  )
}
function EditCustomerDialog({ id, kind, title, detail, onSaved }: { id: string; kind: string; title: string; detail: string; onSaved: () => void }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState(title)
  const [reference, setReference] = useState(detail)
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const save = async (event: React.FormEvent) => {
    event.preventDefault()
    setError('')
    try {
      await patchJson(kind === 'Customer' ? `/tenants/${(event.currentTarget as HTMLFormElement).dataset.id}` : `/users/${(event.currentTarget as HTMLFormElement).dataset.id}`, kind === 'Customer' ? { name, slug: reference } : { full_name: name, email: reference, ...(password ? { password } : {}) })
      setOpen(false)
      onSaved()
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to save changes') }
  }
  return <Dialog open={open} onOpenChange={setOpen}><button type="button" className="action-link" onClick={() => { setName(title); setReference(detail); setPassword(''); setOpen(true) }}>Edit</button><DialogContent className="modal dark"><DialogTitle>Edit {kind}</DialogTitle><form className="entity-form" data-id={id} onSubmit={save}><Field label={kind === 'Customer' ? 'Customer name' : 'Member name'} name="edit-name" value={name} onChange={event => setName(event.target.value)} required /><Field label={kind === 'Customer' ? 'Customer slug' : 'Member email'} name="edit-reference" value={reference} onChange={event => setReference(event.target.value)} required />{kind === 'Member' && <Field label="New password (optional, minimum 12 characters)" name="edit-password" value={password} onChange={event => setPassword(event.target.value)} />}{error && <div className="form-error">{error}</div>}<div className="modal-actions"><button type="button" className="secondary" onClick={() => setOpen(false)}>Cancel</button><button type="submit" className="primary">Save changes</button></div></form></DialogContent></Dialog>
}

const tabGuides: Record<string, { description: string; steps: string[] }> = {
  Overview: {
    description: 'Review workspace activity and quality checks.',
    steps: [
      'Choose an organization for the project count.',
      'Open Agent workflows to inspect a run.',
      'Review candidate evidence under Repairs & PRs.',
    ],
  },
  'Customers & members': {
    description: 'Register a customer and their first member.',
    steps: [
      'Provide the organization name and slug.',
      'Enter the member’s name and email.',
      'Set a temporary password and save.',
    ],
  },
  'Agent workflows': {
    description: 'Follow a ticket from intake through pull request review.',
    steps: [
      'Follow the newest run or select a specific execution.',
      'Open a node to inspect its recorded details. Moving lines indicate active processing.',
      'Open a support ticket to see only its own runs.',
    ],
  },
  'Repairs & PRs': {
    description: 'Review candidate changes before human approval.',
    steps: [
      'Choose a repair attempt.',
      'Check its revision, source hash and related gates.',
    ],
  },
  Organizations: {
    description:
      'Create the customer-facing organization that owns projects, members, and access boundaries.',
    steps: [
      'Enter a unique organization name and URL-safe slug.',
      'Save the organization before creating projects.',
      'Use the organization as the ownership boundary for every project.',
    ],
  },
  'Projects & repositories': {
    description:
      'Register a project first, then connect the repository and approved execution context.',
    steps: [
      'Choose Create project and save the project code.',
      'Choose Register repository and select the project and workspace reference.',
      'Verify the branch and technology stack before running any workflow.',
    ],
  },
  'Support tickets': {
    description:
      'Submit a concrete customer issue for investigation; this does not approve a requirement or authorize a repair.',
    steps: [
      'Describe the observed problem and expected behavior.',
      'Select the project when the issue is project-specific.',
      'Review the created ticket before any investigation is scheduled.',
    ],
  },
  Requirements: {
    description:
      'Propose a human-reviewable requirement version. A proposal does not change an approved requirement automatically.',
    steps: [
      'Enter the requirement key, project, and business rule.',
      'Write testable expected behavior and acceptance criteria.',
      'Submit for authorized review; do not use this form for feature requests that need autonomous code changes.',
    ],
  },
  Settings: {
    description:
      'Settings is read-only until a secured backend action is available.',
    steps: [
      'Review the authorization boundary.',
      'Do not enter credentials or API keys in dashboard forms.',
      'Use backend configuration for operational secrets.',
    ],
  },
}

function SettingsPanel() {
  return (
    <div className="settings-content">
      <h3>Dashboard operations</h3>
      <p className="form-help">
        This workspace displays persisted backend records only. It does not
        fabricate workflow activity, approve requirements, or deploy repairs.
      </p>
      <div className="settings-grid">
        <div>
          <strong>Authentication</strong>
          <small>Sign out to remove the token stored in this browser.</small>
        </div>
        <div>
          <strong>API contract</strong>
          <small>Requests use the versioned /api/v1 backend.</small>
        </div>
        <div>
          <strong>Agent safety</strong>
          <small>
            Autonomous source changes require approved workflow evidence.
          </small>
        </div>
        <div>
          <strong>Repair policy</strong>
          <small>
            Pull requests are review-ready only; automatic merge is disabled.
          </small>
        </div>
      </div>
      <div className="form-help">
        To recover access, log out and sign in again. Never enter API keys or
        credentials into dashboard forms.
      </div>
    </div>
  )
}

function DropdownHint({
  section,
  values,
}: {
  section: string
  values: Record<string, string>
}) {
  if (!['Projects & repositories', 'Requirements'].includes(section))
    return null
  const hint =
    section === 'Projects & repositories'
      ? values.mode === 'repository'
        ? 'Register repository: connect an existing project to its approved workspace and source provider.'
        : 'Create project: establish the project ownership record before registering a repository.'
      : section === 'Requirements'
        ? 'Project scope limits the requirement to the selected project; only authorized reviewers can approve it.'
        : 'Select an option to see what that choice controls.'
  return (
    <div className="select-hint">
      <strong>Selection guide</strong>
      <span>{hint}</span>
    </div>
  )
}

function Field({
  label,
  name,
  value,
  onChange,
  required,
  multiline,
}: {
  label: string
  name: string
  value?: string
  onChange: (
    event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>,
  ) => void
  required?: boolean
  multiline?: boolean
}) {
  return (
    <label>
      {label}
      {multiline ? (
        <textarea
          name={name}
          value={value ?? ''}
          onChange={onChange}
          required={required}
        />
      ) : (
        <input
          type={
            name === 'password'
              ? 'password'
              : name === 'email'
                ? 'email'
                : 'text'
          }
          name={name}
          value={value ?? ''}
          onChange={onChange}
          required={required}
        />
      )}
    </label>
  )
}

function Metric({
  icon,
  label,
  value,
  note,
}: {
  icon: ReactNode
  label: string
  value: number
  note: string
}) {
  return (
    <div className="metric">
      <div className="metric-icon">{icon}</div>
      <div>
        <small>{label}</small>
        <strong>{value}</strong>
        <span>{note}</span>
      </div>
    </div>
  )
}
function PanelTitle({
  title,
  action,
  onClick,
}: {
  title: string
  action?: string
  onClick?: () => void
}) {
  return (
    <div className="panel-title">
      <h2>{title}</h2>
      {action && (
        <button onClick={onClick}>
          {action}
          <ChevronRight size={15} />
        </button>
      )}
    </div>
  )
}
function Health({
  label,
  value,
  ok,
}: {
  label: string
  value: string
  ok: boolean
}) {
  return (
    <div className="health-row">
      <span className={ok ? 'health-dot' : 'health-dot bad'} />{' '}
      <div>
        <strong>{label}</strong>
        <small>{value}</small>
      </div>
    </div>
  )
}

export default App
