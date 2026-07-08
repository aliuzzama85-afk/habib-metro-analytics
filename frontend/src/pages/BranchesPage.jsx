import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Search, Edit2, PowerOff, MapPin, CheckCircle, XCircle } from 'lucide-react'
import { branchApi } from '../api/branchApi'
import { dashboardApi } from '../api/dashboardApi'
import useAuth from '../hooks/useAuth'
import LoadingSpinner from '../components/ui/LoadingSpinner'
import toast from 'react-hot-toast'

function BranchFormModal({ branch, onClose, onSave }) {
  const [form, setForm] = useState(
    branch || { name: '', code: '', city: '', region: '', address: '', latitude: '', longitude: '' },
  )
  const [saving, setSaving] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const payload = { ...form, latitude: form.latitude || null, longitude: form.longitude || null }
      if (branch) {
        await branchApi.updateBranch(branch.id, payload)
        toast.success('Branch updated')
      } else {
        await branchApi.createBranch(payload)
        toast.success('Branch created')
      }
      onSave()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to save branch')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-xl shadow-2xl w-full max-w-lg">
        <div className="flex items-center justify-between p-6 border-b border-neutral-100">
          <h2 className="font-semibold text-neutral-800">{branch ? 'Edit Branch' : 'Add Branch'}</h2>
          <button onClick={onClose} className="text-neutral-400 hover:text-neutral-600 text-xl">×</button>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Branch Name</label>
              <input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div>
              <label className="label">Branch Code</label>
              <input className="input" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required placeholder="KHI-001" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">City</label>
              <input className="input" value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} required />
            </div>
            <div>
              <label className="label">Region</label>
              <input className="input" value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value })} required />
            </div>
          </div>
          <div>
            <label className="label">Address</label>
            <input className="input" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} required />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Latitude</label>
              <input type="number" step="any" className="input" value={form.latitude} onChange={(e) => setForm({ ...form, latitude: e.target.value })} />
            </div>
            <div>
              <label className="label">Longitude</label>
              <input type="number" step="any" className="input" value={form.longitude} onChange={(e) => setForm({ ...form, longitude: e.target.value })} />
            </div>
          </div>
          <div className="flex gap-3 pt-2">
            <button type="submit" disabled={saving} className="btn-primary flex-1 flex items-center justify-center gap-2">
              {saving ? <LoadingSpinner size="sm" /> : null}
              {saving ? 'Saving…' : 'Save Branch'}
            </button>
            <button type="button" onClick={onClose} className="btn-secondary flex-1">Cancel</button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default function BranchesPage() {
  const { isAdmin } = useAuth()
  const qc = useQueryClient()
  const [search, setSearch] = useState('')
  const [regionFilter, setRegionFilter] = useState('')
  const [showModal, setShowModal] = useState(false)
  const [editingBranch, setEditingBranch] = useState(null)

  const { data: branches = [], isLoading } = useQuery({
    queryKey: ['branches'],
    queryFn: branchApi.listBranches,
  })

  const { data: benchmarks = [] } = useQuery({
    queryKey: ['benchmarks'],
    queryFn: dashboardApi.getBenchmarks,
    refetchInterval: 120_000,
  })

  const deactivateMutation = useMutation({
    mutationFn: (id) => branchApi.deactivateBranch(id),
    onSuccess: () => {
      toast.success('Branch deactivated')
      qc.invalidateQueries({ queryKey: ['branches'] })
    },
    onError: (err) => toast.error(err.response?.data?.detail || 'Failed'),
  })

  const regions = [...new Set(branches.map((b) => b.region))].sort()

  const filtered = branches.filter((b) => {
    const matchSearch =
      b.name.toLowerCase().includes(search.toLowerCase()) ||
      b.code.toLowerCase().includes(search.toLowerCase()) ||
      b.city.toLowerCase().includes(search.toLowerCase())
    const matchRegion = !regionFilter || b.region === regionFilter
    return matchSearch && matchRegion
  })

  const kpiByBranch = Object.fromEntries(benchmarks.map((b) => [b.branch_id, b]))

  const handleSaved = () => {
    setShowModal(false)
    setEditingBranch(null)
    qc.invalidateQueries({ queryKey: ['branches'] })
  }

  if (isLoading) return <LoadingSpinner className="h-64" label="Loading branches…" />

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-48">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-neutral-400" />
          <input
            className="input pl-9"
            placeholder="Search by name, code, or city…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          className="input w-44"
          value={regionFilter}
          onChange={(e) => setRegionFilter(e.target.value)}
        >
          <option value="">All Regions</option>
          {regions.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        {isAdmin && (
          <button
            onClick={() => { setEditingBranch(null); setShowModal(true) }}
            className="btn-primary flex items-center gap-2"
          >
            <Plus size={15} /> Add Branch
          </button>
        )}
      </div>

      {/* Table */}
      <div className="card p-0 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-neutral-50 border-b border-neutral-200">
              <tr>
                <th className="table-header">Branch</th>
                <th className="table-header">City / Region</th>
                <th className="table-header text-right">Today's Footfall</th>
                <th className="table-header text-right">Avg Wait</th>
                <th className="table-header text-right">Transactions</th>
                <th className="table-header">Status</th>
                {isAdmin && <th className="table-header text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-100">
              {filtered.map((b) => {
                const kpi = kpiByBranch[b.id]
                return (
                  <tr key={b.id} className="hover:bg-neutral-50 transition-colors">
                    <td className="table-cell">
                      <div className="font-medium text-neutral-900">{b.name}</div>
                      <div className="text-xs text-neutral-400 mt-0.5">{b.code}</div>
                    </td>
                    <td className="table-cell">
                      <div className="flex items-center gap-1">
                        <MapPin size={12} className="text-neutral-400" />
                        <span>{b.city}</span>
                      </div>
                      <div className="text-xs text-neutral-400">{b.region}</div>
                    </td>
                    <td className="table-cell text-right font-medium">
                      {kpi?.footfall_today?.toLocaleString() ?? '—'}
                    </td>
                    <td className="table-cell text-right">
                      {kpi?.avg_wait_time != null ? `${kpi.avg_wait_time.toFixed(1)} min` : '—'}
                    </td>
                    <td className="table-cell text-right">
                      {kpi?.transactions_today?.toLocaleString() ?? '—'}
                    </td>
                    <td className="table-cell">
                      {b.is_active ? (
                        <span className="flex items-center gap-1 text-green-600 text-xs font-medium">
                          <CheckCircle size={12} /> Active
                        </span>
                      ) : (
                        <span className="flex items-center gap-1 text-neutral-400 text-xs font-medium">
                          <XCircle size={12} /> Inactive
                        </span>
                      )}
                    </td>
                    {isAdmin && (
                      <td className="table-cell text-right">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            onClick={() => { setEditingBranch(b); setShowModal(true) }}
                            className="p-1.5 rounded hover:bg-neutral-100 text-neutral-500"
                          >
                            <Edit2 size={14} />
                          </button>
                          {b.is_active && (
                            <button
                              onClick={() => {
                                if (confirm(`Deactivate ${b.name}?`)) deactivateMutation.mutate(b.id)
                              }}
                              className="p-1.5 rounded hover:bg-red-50 text-red-400"
                            >
                              <PowerOff size={14} />
                            </button>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
          {filtered.length === 0 && (
            <div className="text-center py-12 text-neutral-400">No branches match your search.</div>
          )}
        </div>
      </div>

      {showModal && (
        <BranchFormModal
          branch={editingBranch}
          onClose={() => { setShowModal(false); setEditingBranch(null) }}
          onSave={handleSaved}
        />
      )}
    </div>
  )
}
