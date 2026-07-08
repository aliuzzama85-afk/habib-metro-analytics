import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Edit2, UserX, CheckCircle, XCircle, Database, Server, Activity } from 'lucide-react'
import axiosInstance from '../api/axiosInstance'
import { branchApi } from '../api/branchApi'
import { forecastApi } from '../api/forecastApi'
import LoadingSpinner from '../components/ui/LoadingSpinner'
import toast from 'react-hot-toast'
import clsx from 'clsx'

const ROLES = ['ADMIN', 'EXECUTIVE', 'REGIONAL_SUPERVISOR', 'BRANCH_MANAGER', 'ANALYST']

const ROLE_COLORS = {
  ADMIN: 'bg-red-100 text-red-700',
  EXECUTIVE: 'bg-purple-100 text-purple-700',
  REGIONAL_SUPERVISOR: 'bg-blue-100 text-blue-700',
  BRANCH_MANAGER: 'bg-primary-100 text-primary-700',
  ANALYST: 'bg-accent-100 text-accent-700',
}

function UserFormModal({ user, branches, onClose, onSave }) {
  const [form, setForm] = useState(
    user
      ? { email: user.email, full_name: user.full_name, role: user.role, branch_id: user.branch_id || '', region: user.region || '', is_active: user.is_active }
      : { email: '', full_name: '', password: '', role: 'ANALYST', branch_id: '', region: '', is_active: true },
  )
  const [saving, setSaving] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const payload = { ...form, branch_id: form.branch_id || null, region: form.region || null }
      if (!user) payload.password = form.password
      if (user) {
        await axiosInstance.put(`/admin/users/${user.id}`, payload)
        toast.success('User updated')
      } else {
        await axiosInstance.post('/admin/users', payload)
        toast.success('User created')
      }
      onSave()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to save user')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-xl shadow-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between p-6 border-b border-neutral-100 sticky top-0 bg-white">
          <h2 className="font-semibold text-neutral-800">{user ? 'Edit User' : 'Add User'}</h2>
          <button onClick={onClose} className="text-neutral-400 hover:text-neutral-600 text-xl">×</button>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div>
            <label className="label">Full Name</label>
            <input className="input" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
          </div>
          <div>
            <label className="label">Email</label>
            <input type="email" className="input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required disabled={!!user} />
          </div>
          {!user && (
            <div>
              <label className="label">Password</label>
              <input type="password" className="input" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required minLength={8} />
            </div>
          )}
          <div>
            <label className="label">Role</label>
            <select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              {ROLES.map((r) => <option key={r} value={r}>{r.replace(/_/g, ' ')}</option>)}
            </select>
          </div>
          {form.role === 'BRANCH_MANAGER' && (
            <div>
              <label className="label">Assigned Branch</label>
              <select className="input" value={form.branch_id} onChange={(e) => setForm({ ...form, branch_id: e.target.value })}>
                <option value="">— Select branch —</option>
                {branches.map((b) => <option key={b.id} value={b.id}>{b.code} — {b.name}</option>)}
              </select>
            </div>
          )}
          {form.role === 'REGIONAL_SUPERVISOR' && (
            <div>
              <label className="label">Region</label>
              <input className="input" value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value })} placeholder="e.g. Karachi" />
            </div>
          )}
          <div className="flex items-center gap-2">
            <input type="checkbox" id="is_active" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} className="accent-primary-700" />
            <label htmlFor="is_active" className="text-sm text-neutral-700">Account active</label>
          </div>
          <div className="flex gap-3 pt-2">
            <button type="submit" disabled={saving} className="btn-primary flex-1 flex items-center justify-center gap-2">
              {saving ? <LoadingSpinner size="sm" /> : null}
              {saving ? 'Saving…' : 'Save User'}
            </button>
            <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
          </div>
        </form>
      </div>
    </div>
  )
}

function UsersTab() {
  const qc = useQueryClient()
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState('')
  const [showModal, setShowModal] = useState(false)
  const [editingUser, setEditingUser] = useState(null)

  const { data: usersData, isLoading } = useQuery({
    queryKey: ['admin-users', page, search, roleFilter],
    queryFn: () =>
      axiosInstance.get('/admin/users', { params: { page, page_size: 20, search: search || undefined, role: roleFilter || undefined } }).then((r) => r.data),
    keepPreviousData: true,
  })

  const { data: branches = [] } = useQuery({ queryKey: ['branches'], queryFn: branchApi.listBranches })

  const deactivateMutation = useMutation({
    mutationFn: (id) => axiosInstance.delete(`/admin/users/${id}`),
    onSuccess: () => { toast.success('User deactivated'); qc.invalidateQueries({ queryKey: ['admin-users'] }) },
    onError: (err) => toast.error(err.response?.data?.detail || 'Failed'),
  })

  const users = usersData?.items || []
  const total = usersData?.total || 0
  const totalPages = usersData?.total_pages || 1

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <input className="input flex-1 min-w-48" placeholder="Search name or email…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} />
        <select className="input w-44" value={roleFilter} onChange={(e) => { setRoleFilter(e.target.value); setPage(1) }}>
          <option value="">All Roles</option>
          {ROLES.map((r) => <option key={r} value={r}>{r.replace(/_/g, ' ')}</option>)}
        </select>
        <button onClick={() => { setEditingUser(null); setShowModal(true) }} className="btn-primary flex items-center gap-2">
          <Plus size={15} /> Add User
        </button>
      </div>

      {isLoading ? (
        <LoadingSpinner className="h-48" />
      ) : (
        <div className="card p-0 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-neutral-50 border-b border-neutral-200">
              <tr>
                <th className="table-header">User</th>
                <th className="table-header">Role</th>
                <th className="table-header">Branch / Region</th>
                <th className="table-header">Status</th>
                <th className="table-header">Last Login</th>
                <th className="table-header text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-neutral-50">
                  <td className="table-cell">
                    <div className="font-medium text-neutral-900">{u.full_name}</div>
                    <div className="text-xs text-neutral-400">{u.email}</div>
                  </td>
                  <td className="table-cell">
                    <span className={clsx('badge', ROLE_COLORS[u.role])}>
                      {u.role.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="table-cell text-neutral-500 text-xs">
                    {u.region || (u.branch_id ? branches.find((b) => b.id === u.branch_id)?.code : '—')}
                  </td>
                  <td className="table-cell">
                    {u.is_active ? (
                      <span className="flex items-center gap-1 text-green-600 text-xs"><CheckCircle size={12} /> Active</span>
                    ) : (
                      <span className="flex items-center gap-1 text-neutral-400 text-xs"><XCircle size={12} /> Inactive</span>
                    )}
                  </td>
                  <td className="table-cell text-xs text-neutral-400">
                    {u.last_login ? new Date(u.last_login).toLocaleDateString() : 'Never'}
                  </td>
                  <td className="table-cell text-right">
                    <div className="flex items-center justify-end gap-2">
                      <button onClick={() => { setEditingUser(u); setShowModal(true) }} className="p-1.5 rounded hover:bg-neutral-100 text-neutral-500"><Edit2 size={14} /></button>
                      {u.is_active && (
                        <button onClick={() => { if (confirm(`Deactivate ${u.email}?`)) deactivateMutation.mutate(u.id) }} className="p-1.5 rounded hover:bg-red-50 text-red-400"><UserX size={14} /></button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {users.length === 0 && <div className="text-center py-10 text-neutral-400">No users found.</div>}

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between px-4 py-3 border-t border-neutral-100 text-sm">
              <span className="text-neutral-500">Showing {users.length} of {total}</span>
              <div className="flex gap-2">
                <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="btn-secondary px-3 py-1.5 text-xs disabled:opacity-40">Prev</button>
                <span className="px-3 py-1.5 text-neutral-600">{page} / {totalPages}</span>
                <button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="btn-secondary px-3 py-1.5 text-xs disabled:opacity-40">Next</button>
              </div>
            </div>
          )}
        </div>
      )}

      {showModal && (
        <UserFormModal
          user={editingUser}
          branches={branches}
          onClose={() => { setShowModal(false); setEditingUser(null) }}
          onSave={() => { setShowModal(false); setEditingUser(null); qc.invalidateQueries({ queryKey: ['admin-users'] }) }}
        />
      )}
    </div>
  )
}

function SystemHealthTab() {
  const { data: health, isLoading: healthLoading } = useQuery({
    queryKey: ['system-health'],
    queryFn: () => axiosInstance.get('/admin/system/health').then((r) => r.data),
    refetchInterval: 30_000,
  })
  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ['system-stats'],
    queryFn: () => axiosInstance.get('/admin/system/stats').then((r) => r.data),
    refetchInterval: 60_000,
  })

  const statusColor = (s) => (s === 'healthy' ? 'text-green-600 bg-green-50' : 'text-red-600 bg-red-50')

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {healthLoading ? (
          <LoadingSpinner className="col-span-4 h-32" />
        ) : (
          [
            { label: 'Database', value: health?.database, icon: Database },
            { label: 'Redis', value: health?.redis, icon: Server },
            { label: 'Simulator', value: health?.simulator_last_run ? 'running' : 'unknown', icon: Activity },
            { label: 'API', value: health?.api_status, icon: CheckCircle },
          ].map(({ label, value, icon: Icon }) => (
            <div key={label} className="card">
              <div className="flex items-center gap-2 mb-2">
                <Icon size={16} className="text-neutral-500" />
                <span className="text-sm font-medium text-neutral-700">{label}</span>
              </div>
              <span className={clsx('badge', statusColor(value))}>{value || 'unknown'}</span>
              {label === 'Simulator' && health?.simulator_last_run && (
                <p className="text-xs text-neutral-400 mt-1">{new Date(health.simulator_last_run).toLocaleTimeString()}</p>
              )}
            </div>
          ))
        )}
      </div>

      {!statsLoading && stats && (
        <div className="card">
          <h3 className="font-semibold text-neutral-800 mb-4">Database Statistics</h3>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-4 text-sm">
            <div><span className="text-neutral-500">Active Branches</span><p className="font-semibold text-lg">{stats.active_branches}</p></div>
            <div><span className="text-neutral-500">Total Branches</span><p className="font-semibold text-lg">{stats.total_branches}</p></div>
            <div><span className="text-neutral-500">Footfall Records</span><p className="font-semibold text-lg">{stats.total_footfall_records?.toLocaleString()}</p></div>
            <div><span className="text-neutral-500">Transactions</span><p className="font-semibold text-lg">{stats.total_transactions?.toLocaleString()}</p></div>
            <div><span className="text-neutral-500">Audit Logs</span><p className="font-semibold text-lg">{stats.total_audit_logs?.toLocaleString()}</p></div>
            {stats.users_by_role && Object.entries(stats.users_by_role).map(([role, count]) => (
              <div key={role}><span className="text-neutral-500">{role.replace(/_/g, ' ')}</span><p className="font-semibold text-lg">{count}</p></div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

const MODEL_COLORS = {
  ARIMA: 'text-amber-700',
  PROPHET: 'text-purple-600',
  LSTM: 'text-blue-600',
  ENSEMBLE: 'text-primary-700',
}

function ModelAccuracyTab() {
  const { data: accuracy = [], isLoading } = useQuery({
    queryKey: ['accuracy-all'],
    queryFn: () => forecastApi.getAccuracy(),
    staleTime: 60_000,
  })

  // Aggregate by model: average MAE/RMSE/MAPE across branches
  const byModel = {}
  for (const rec of accuracy) {
    if (!byModel[rec.model_type]) byModel[rec.model_type] = { mae: [], rmse: [], mape: [], branches: 0 }
    const m = byModel[rec.model_type]
    if (rec.mae > 0)  m.mae.push(rec.mae)
    if (rec.rmse > 0) m.rmse.push(rec.rmse)
    if (rec.mape > 0) m.mape.push(rec.mape)
    m.branches += 1
  }

  const avg = (arr) => arr.length ? (arr.reduce((s, v) => s + v, 0) / arr.length) : null

  const rows = ['ARIMA', 'PROPHET', 'LSTM', 'ENSEMBLE'].map((model) => {
    const m = byModel[model] || {}
    return {
      model,
      mae:      avg(m.mae  || []),
      rmse:     avg(m.rmse || []),
      mape:     avg(m.mape || []),
      branches: m.branches || 0,
    }
  })

  return (
    <div className="space-y-4">
      <p className="text-sm text-neutral-500">
        Network-wide average cross-validation metrics. MAE and RMSE are in daily visitor counts; MAPE is a percentage.
      </p>

      {isLoading ? (
        <LoadingSpinner className="h-48" />
      ) : (
        <div className="card p-0 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-neutral-50 border-b border-neutral-200">
              <tr>
                <th className="table-header">Model</th>
                <th className="table-header text-right">Avg MAE</th>
                <th className="table-header text-right">Avg RMSE</th>
                <th className="table-header text-right">Avg MAPE (%)</th>
                <th className="table-header text-right">Branches</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100">
              {rows.map(({ model, mae, rmse, mape, branches }) => (
                <tr key={model} className="hover:bg-neutral-50">
                  <td className="table-cell">
                    <span className={clsx('font-semibold', MODEL_COLORS[model])}>{model}</span>
                  </td>
                  <td className="table-cell text-right font-mono">{mae != null ? mae.toFixed(1) : '—'}</td>
                  <td className="table-cell text-right font-mono">{rmse != null ? rmse.toFixed(1) : '—'}</td>
                  <td className="table-cell text-right font-mono">{mape != null ? mape.toFixed(1) + '%' : '—'}</td>
                  <td className="table-cell text-right text-neutral-500">{branches || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {accuracy.length === 0 && (
            <div className="text-center py-10 text-neutral-400 text-sm">
              No accuracy data yet — run forecast generation first.
            </div>
          )}
        </div>
      )}

      <p className="text-xs text-neutral-400">
        Lower MAE/RMSE/MAPE = better accuracy. ENSEMBLE combines ARIMA (30%), Prophet (40%), LSTM (30%) with adaptive weighting.
        MAPE can appear high (&gt;100%) on days with near-zero footfall (holidays, Fridays) — MAE and RMSE are the more reliable indicators.
      </p>
    </div>
  )
}

export default function AdminPage() {
  const [activeTab, setActiveTab] = useState('users')
  const tabs = [
    { id: 'users', label: 'User Management' },
    { id: 'health', label: 'System Health' },
    { id: 'accuracy', label: 'Model Accuracy' },
  ]

  return (
    <div className="space-y-4">
      <div className="flex gap-1 bg-neutral-100 rounded-lg p-1 w-fit">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={clsx(
              'px-4 py-2 rounded-md text-sm font-medium transition-colors',
              activeTab === tab.id
                ? 'bg-white text-primary-700 shadow-sm'
                : 'text-neutral-600 hover:text-neutral-800',
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === 'users'    && <UsersTab />}
      {activeTab === 'health'   && <SystemHealthTab />}
      {activeTab === 'accuracy' && <ModelAccuracyTab />}
    </div>
  )
}
