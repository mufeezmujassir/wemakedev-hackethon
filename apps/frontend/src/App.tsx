import { useEffect, useMemo, useState, type ReactNode } from 'react'
import type React from 'react'
import { Activity, Bell, ChevronRight, CircleAlert, FolderKanban, GitPullRequest, LayoutDashboard, Moon, Network, Settings2, ShieldCheck, Sun, Ticket, Users, Workflow } from 'lucide-react'
import './App.css'

type ApiState<T> = { data: T | null; loading: boolean; error: string | null }
type Organization = { id: string; name: string; slug: string }
type Project = { id: string; name: string; slug: string; status?: string }
type Run = { id: string; status: string; current_stage?: string; created_at?: string; result?: Record<string, unknown> }
type Gate = { id: string; gate_type?: string; decision?: string; blocking_reasons?: string[]; created_at?: string }
type Repair = { id: string; status: string; final_outcome?: string; candidate_revision?: string; workspace_reference?: string; candidate_source_tree_hash?: string }
const workflowNodes = ['Customer ticket', 'Triage', 'Investigation', 'Verification', 'PRE_REPAIR Gate', 'Tirion', 'Candidate tests', 'SonarQube', 'POST_REPAIR Gate', 'GitHub PR']

const API = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

async function getJson<T>(path: string): Promise<T> {
  const token = localStorage.getItem('promisegate_token')
  const response = await fetch(`${API}${path}`, { credentials: 'include', headers: { Accept: 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) } })
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`)
  const body = await response.json()
  return body.data ?? body.items ?? body
}

function useApi<T>(path: string) {
  const [state, setState] = useState<ApiState<T>>({ data: null, loading: true, error: null })
  useEffect(() => {
    let active = true
    getJson<T>(path).then(data => active && setState({ data, loading: false, error: null })).catch(error => active && setState({ data: null, loading: false, error: error instanceof Error ? error.message : 'Request failed' }))
    return () => { active = false }
  }, [path])
  return state
}

function DataState({ state, empty }: { state: ApiState<unknown>; empty: string }) {
  if (state.loading) return <div className="state"><span className="pulse" />Loading persisted records…</div>
  if (state.error) return <div className="state error"><CircleAlert size={18} />{state.error}</div>
  if (!state.data || (Array.isArray(state.data) && state.data.length === 0)) return <div className="state"><Activity size={18} />{empty}</div>
  return null
}

function Status({ value }: { value?: string }) {
  const normalized = value?.toLowerCase() ?? 'unknown'
  return <span className={`status ${normalized}`}><span />{value ?? 'UNKNOWN'}</span>
}

async function postJson<T>(path: string, payload: unknown): Promise<T> {
  const token = localStorage.getItem('promisegate_token')
  const response = await fetch(`${API}${path}`, { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: JSON.stringify(payload) })
  if (!response.ok) throw new Error(`${response.status} ${await response.text()}`)
  const body = await response.json()
  return body.data ?? body
}

function Login({ onLogin }: { onLogin: (token: string) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const submit = async (event: React.FormEvent) => { event.preventDefault(); setError(''); try { const result = await postJson<{ access_token: string }>('/auth/login', { email, password }); localStorage.setItem('promisegate_token', result.access_token); onLogin(result.access_token) } catch (reason) { setError(reason instanceof Error ? reason.message : 'Login failed') } }
  return <div className="login-screen"><form className="login-card" onSubmit={submit}><div className="brand-mark">P</div><h1>Sign in to PromiseGate</h1><p>Secure organization operations and customer-aware quality engineering.</p><label>Email<input type="email" value={email} onChange={event => setEmail(event.target.value)} required /></label><label>Password<input type="password" value={password} onChange={event => setPassword(event.target.value)} required /></label>{error && <div className="form-error">{error}</div>}<button className="primary" type="submit">Sign in</button></form></div>
}

function App() {
  const [token, setToken] = useState(() => localStorage.getItem('promisegate_token'))
  const [section, setSection] = useState('Overview')
  const [dark, setDark] = useState(true)
  const organizations = useApi<Organization[]>('/organizations?limit=20')
  const organizationId = organizations.data?.[0]?.id
  const projects = useApi<Project[]>(organizationId ? `/organizations/${organizationId}/projects?limit=20` : '/organizations/__none__/projects?limit=0')
  const runs = useApi<Run[]>('/agent-runs?limit=20')
  const gates = useApi<Gate[]>('/promise-gates?limit=20')
  const repairs = useApi<Repair[]>('/repair-runs?limit=20')
  const counts = useMemo(() => ({ orgs: organizations.data?.length ?? 0, projects: projects.data?.length ?? 0, runs: runs.data?.length ?? 0, repairs: repairs.data?.length ?? 0 }), [organizations.data, projects.data, runs.data, repairs.data])

  const nav = [
    ['Overview', LayoutDashboard], ['Organizations', Network], ['Projects & repositories', FolderKanban], ['Customers & members', Users], ['Requirements', ShieldCheck], ['Support tickets', Ticket], ['Agent workflows', Workflow], ['Repairs & PRs', GitPullRequest], ['Settings', Settings2],
  ] as const
  const recentRuns = runs.data?.slice(0, 5) ?? []
  if (!token) return <Login onLogin={setToken} />
  return <div className={dark ? 'app dark' : 'app'}>
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark">P</div><div><strong>PromiseGate</strong><small>Autonomous quality operations</small></div></div>
      <div className="workspace"><span className="workspace-dot" />{organizations.data?.[0]?.name ?? 'Workspace'}<ChevronRight size={15} /></div>
      <nav>{nav.map(([label, Icon]) => <button key={label} className={section === label ? 'active' : ''} onClick={() => setSection(label)}><Icon size={17} />{label}</button>)}</nav>
      <div className="sidebar-bottom"><button onClick={() => { localStorage.removeItem('promisegate_token'); setToken(null) }}>Logout</button><button onClick={() => setDark(value => !value)}>{dark ? <Sun size={17} /> : <Moon size={17} />} {dark ? 'Light mode' : 'Dark mode'}</button><div className="user-chip"><div className="avatar">AD</div><div><strong>Workspace admin</strong><small>Role-based access</small></div></div></div>
    </aside>
    <main className="main">
      <header><div><p className="eyebrow">OPERATIONS / {section.toUpperCase()}</p><h1>{section}</h1><p className="subtitle">Live persisted records only. No synthetic workflow activity is displayed.</p></div><div className="header-actions"><button className="icon-button" aria-label="Notifications"><Bell size={18} /></button><button className="icon-button" aria-label="Theme" onClick={() => setDark(value => !value)}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button></div></header>
      {section === 'Overview' ? <>
        <section className="metric-grid"><Metric icon={<Network />} label="Organizations" value={counts.orgs} note="authorized memberships" /><Metric icon={<FolderKanban />} label="Projects" value={counts.projects} note="registered projects" /><Metric icon={<Workflow />} label="Agent runs" value={counts.runs} note="persisted executions" /><Metric icon={<GitPullRequest />} label="Repairs" value={counts.repairs} note="durable repair runs" /></section>
        <div className="content-grid"><section className="panel wide"><PanelTitle title="Agent workflow activity" action="View all" onClick={() => setSection('Agent workflows')} /><DataState state={runs as ApiState<unknown>} empty="No persisted agent runs are available yet." />{recentRuns.length > 0 && <div className="run-list">{recentRuns.map(run => <div className="run-row" key={run.id}><div className="run-icon"><Workflow size={17} /></div><div className="run-main"><strong>{run.current_stage ?? 'Workflow run'}</strong><small>{run.id}</small></div><Status value={run.status} /><time>{run.created_at ? new Date(run.created_at).toLocaleString() : '—'}</time></div>)}</div>}</section><section className="panel"><PanelTitle title="Promise Gates" action="Inspect" onClick={() => setSection('Agent workflows')} /><DataState state={gates as ApiState<unknown>} empty="No gate evaluations are available yet." />{gates.data && <div className="gate-list">{gates.data.slice(0, 4).map(gate => <div className="gate-row" key={gate.id}><div className={`gate-mark ${gate.decision?.toLowerCase()}`}><ShieldCheck size={15} /></div><div><strong>{gate.gate_type ?? 'Promise Gate'}</strong><small>{gate.id}</small></div><Status value={gate.decision} /></div>)}</div>}</section></div>
        <div className="content-grid"><section className="panel"><PanelTitle title="Repairs & pull requests" action="Open repairs" onClick={() => setSection('Repairs & PRs')} /><DataState state={repairs as ApiState<unknown>} empty="No repair runs or pull requests are recorded." />{repairs.data && repairs.data.slice(0, 4).map(repair => <div className="repair-row" key={repair.id}><GitPullRequest size={16} /><div><strong>{repair.final_outcome ?? repair.status}</strong><small>{repair.candidate_revision ?? repair.id}</small></div><Status value={repair.status} /></div>)}</section><section className="panel health"><PanelTitle title="System health" /><Health label="Persisted workflow API" value={runs.error ? 'Unavailable' : 'Connected'} ok={!runs.error} /><Health label="Provider recovery" value="Displayed from run records" ok /><Health label="PR automation" value="Disabled by default" ok /></section></div>
      </> : section === 'Agent workflows' ? <WorkflowMonitor runs={runs} /> : section === 'Repairs & PRs' ? <RepairReview repairs={repairs} gates={gates} /> : <ManagementPage section={section} organizationId={organizationId} onCreated={() => window.location.reload()} /> }
    </main>
  </div>
}

function WorkflowMonitor({ runs }: { runs: ApiState<Run[]> }) {
  const [selected, setSelected] = useState<Run | null>(null)
  const active = runs.data?.filter(run => !['COMPLETED', 'FAILED', 'REJECTED'].includes(run.status)) ?? []
  return <section className="workflow-layout"><div className="panel workflow-panel"><PanelTitle title="Persisted workflow graph" /><DataState state={runs as ApiState<unknown>} empty="No persisted workflow runs are available." />{runs.data && <>{active.length > 0 && <div className="monitor-note"><span className="health-dot" />{active.length} active run{active.length === 1 ? '' : 's'} · polling is available while records remain active</div>}<div className="workflow-nodes">{workflowNodes.map((node, index) => <button key={node} className={selected?.current_stage?.toLowerCase().includes(node.toLowerCase().split(' ')[0]) ? 'selected' : ''} onClick={() => setSelected(runs.data?.[0] ?? null)}><span>{index + 1}</span><strong>{node}</strong><small>{selected?.status ?? 'NO RECORDED RUN'}</small></button>)}</div></>}</div><div className="panel detail-panel"><PanelTitle title="Execution detail" />{selected ? <div className="detail-body"><Status value={selected.status} /><dl><dt>Run ID</dt><dd>{selected.id}</dd><dt>Current stage</dt><dd>{selected.current_stage ?? '—'}</dd><dt>Created</dt><dd>{selected.created_at ? new Date(selected.created_at).toLocaleString() : '—'}</dd><dt>Result</dt><dd><pre>{JSON.stringify(selected.result ?? {}, null, 2)}</pre></dd></dl></div> : <div className="empty-detail compact"><Activity size={24} /><p>Select a persisted run node to inspect its recorded details. No activity is synthesized.</p></div>}</div></section>
}
function RepairReview({ repairs, gates }: { repairs: ApiState<Repair[]>; gates: ApiState<Gate[]> }) {
  const [selected, setSelected] = useState<Repair | null>(null)
  return <section className="review-layout"><div className="panel"><PanelTitle title="Repair attempts and candidate review" /><DataState state={repairs as ApiState<unknown>} empty="No persisted repair attempts are available." />{repairs.data?.map(repair => <button className="review-row" key={repair.id} onClick={() => setSelected(repair)}><GitPullRequest size={16} /><span><strong>{repair.final_outcome ?? repair.status}</strong><small>{repair.id}</small></span><Status value={repair.status} /></button>)}</div><div className="panel detail-panel"><PanelTitle title="Candidate evidence" />{selected ? <div className="detail-body"><Status value={selected.status} /><dl><dt>Candidate revision</dt><dd>{selected.candidate_revision ?? 'Not recorded'}</dd><dt>Source tree hash</dt><dd>{selected.candidate_source_tree_hash ?? 'Not recorded'}</dd><dt>PR reference</dt><dd>{selected.workspace_reference ?? 'No PR recorded'}</dd><dt>Related gates</dt><dd>{gates.data?.filter(gate => gate.id === selected.id).length ? 'Recorded' : 'No matching gate record returned'}</dd></dl></div> : <div className="empty-detail compact"><ShieldCheck size={24} /><p>Select a repair to inspect only its persisted candidate references.</p></div>}</div></section>
}

function ManagementPage({ section, organizationId, onCreated }: { section: string; organizationId?: string; onCreated: () => void }) {
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [values, setValues] = useState<Record<string, string>>({})
  const set = (key: string) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setValues(current => ({ ...current, [key]: event.target.value }))
  const submit = async (event: React.FormEvent) => { event.preventDefault(); setError(''); setMessage(''); try {
    if (section === 'Organizations') await postJson('/organizations', { name: values.name, slug: values.slug })
    else if (section === 'Projects & repositories' && values.mode === 'repository') await postJson(`/organizations/projects/${values.project_id}/repositories`, { repository_name: values.repository_name, provider: values.provider || 'LOCAL_WORKSPACE', repository_url: values.repository_url || undefined, workspace_reference: values.workspace_reference, default_branch: values.default_branch || 'main', technology_stack: (values.technology_stack || '').split(',').map(item => item.trim()).filter(Boolean) })
    else if (section === 'Projects & repositories') await postJson(`/organizations/${organizationId}/projects`, { organization_id: organizationId, project_code: values.project_code, name: values.name, description: values.description, default_branch: values.default_branch || 'main', execution_policy: 'BUG_FIX_ONLY' })
    else if (section === 'Support tickets') await postJson('/tickets', { title: values.title, description: values.description, project_id: values.project_id || undefined, expected_behavior: values.expected_behavior, actual_behavior: values.actual_behavior, classification: values.classification || 'UNCLASSIFIED' })
    else if (section === 'Requirements') await postJson('/requirements', { requirement_key: values.requirement_key, scope: values.scope || 'PROJECT', project_id: values.project_id, title: values.title, description: values.description, module: values.module, business_rule: values.business_rule, expected_behavior: values.expected_behavior, acceptance_criteria: [values.acceptance_criteria], source_type: 'APPROVED_SPECIFICATION', priority: values.priority || 'MEDIUM' })
    else throw new Error('This management action is not available yet')
    setMessage('Saved to the backend. Refreshing persisted records.'); setValues({}); onCreated()
  } catch (reason) { setError(reason instanceof Error ? reason.message : 'Request failed') } }
  const formTitle = section === 'Organizations' ? 'Create organization' : section === 'Projects & repositories' ? 'Register project' : section === 'Support tickets' ? 'Submit support ticket' : section === 'Requirements' ? 'Propose requirement version' : `${section} records`
  const form = section === 'Organizations' ? <><Field label="Organization name" name="name" value={values.name} onChange={set('name')} required /><Field label="Slug" name="slug" value={values.slug} onChange={set('slug')} required /></> : section === 'Projects & repositories' ? <><label>Onboarding action<select value={values.mode || 'project'} onChange={set('mode')}><option value="project">Create project</option><option value="repository">Register repository</option></select></label>{values.mode === 'repository' ? <><Field label="Project ID" name="project_id" value={values.project_id} onChange={set('project_id')} required /><Field label="Repository name" name="repository_name" value={values.repository_name} onChange={set('repository_name')} required /><label>Provider<select value={values.provider || 'LOCAL_WORKSPACE'} onChange={set('provider')}><option>LOCAL_WORKSPACE</option><option>GITHUB</option><option>GIT</option></select></label><Field label="Managed workspace reference" name="workspace_reference" value={values.workspace_reference} onChange={set('workspace_reference')} required /><Field label="Remote URL (optional)" name="repository_url" value={values.repository_url} onChange={set('repository_url')} /><Field label="Technology stack (comma separated)" name="technology_stack" value={values.technology_stack} onChange={set('technology_stack')} /></> : <><Field label="Project code" name="project_code" value={values.project_code} onChange={set('project_code')} required /><Field label="Project name" name="name" value={values.name} onChange={set('name')} required /><Field label="Description" name="description" value={values.description} onChange={set('description')} /><Field label="Default branch" name="default_branch" value={values.default_branch} onChange={set('default_branch')} /></>} </> : section === 'Support tickets' ? <><Field label="Title" name="title" value={values.title} onChange={set('title')} required /><Field label="Description" name="description" value={values.description} onChange={set('description')} required multiline /><Field label="Expected behavior" name="expected_behavior" value={values.expected_behavior} onChange={set('expected_behavior')} /><Field label="Actual behavior" name="actual_behavior" value={values.actual_behavior} onChange={set('actual_behavior')} /><Field label="Project ID (optional)" name="project_id" value={values.project_id} onChange={set('project_id')} /></> : section === 'Requirements' ? <><Field label="Requirement key" name="requirement_key" value={values.requirement_key} onChange={set('requirement_key')} required /><Field label="Project ID" name="project_id" value={values.project_id} onChange={set('project_id')} required /><Field label="Title" name="title" value={values.title} onChange={set('title')} required /><Field label="Description" name="description" value={values.description} onChange={set('description')} required multiline /><Field label="Module" name="module" value={values.module} onChange={set('module')} required /><Field label="Business rule" name="business_rule" value={values.business_rule} onChange={set('business_rule')} required multiline /><Field label="Expected behavior" name="expected_behavior" value={values.expected_behavior} onChange={set('expected_behavior')} required multiline /><Field label="Acceptance criteria" name="acceptance_criteria" value={values.acceptance_criteria} onChange={set('acceptance_criteria')} required multiline /></> : null
  return <section className="management-grid"><div className="panel"><PanelTitle title={formTitle} /><form className="entity-form" onSubmit={submit}>{form || <div className="empty-detail compact"><Activity size={24} /><p>This module is read-only until its secured backend action is available.</p></div>}{form && <><button className="primary" type="submit">Save securely</button>{message && <div className="form-success">{message}</div>}{error && <div className="form-error">{error}</div>}</>}</form></div><div className="panel"><PanelTitle title="Authorization boundary" /><p className="form-help">All writes go through the existing backend authorization dependencies. Approved requirements remain human-controlled; feature requests do not invoke repair workflows.</p><Status value={form ? 'READY' : 'READ_ONLY'} /></div></section>
}
function Field({ label, name, value, onChange, required, multiline }: { label: string; name: string; value?: string; onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => void; required?: boolean; multiline?: boolean }) { return <label>{label}{multiline ? <textarea name={name} value={value ?? ''} onChange={onChange} required={required} /> : <input name={name} value={value ?? ''} onChange={onChange} required={required} />}</label> }

function Metric({ icon, label, value, note }: { icon: ReactNode; label: string; value: number; note: string }) { return <div className="metric"><div className="metric-icon">{icon}</div><div><small>{label}</small><strong>{value}</strong><span>{note}</span></div></div> }
function PanelTitle({ title, action, onClick }: { title: string; action?: string; onClick?: () => void }) { return <div className="panel-title"><h2>{title}</h2>{action && <button onClick={onClick}>{action}<ChevronRight size={15} /></button>}</div> }
function Health({ label, value, ok }: { label: string; value: string; ok: boolean }) { return <div className="health-row"><span className={ok ? 'health-dot' : 'health-dot bad'} /> <div><strong>{label}</strong><small>{value}</small></div></div> }

export default App
