import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Download, CheckCircle, XCircle, Search } from 'lucide-react'
import axiosInstance from '../api/axiosInstance'
import LoadingSpinner from '../components/ui/LoadingSpinner'
import clsx from 'clsx'

const ACTION_COLORS = {
  LOGIN: 'bg-green-100 text-green-700',
  LOGOUT: 'bg-neutral-100 text-neutral-600',
  FAILED_LOGIN: 'bg-red-100 text-red-700',
  CREATE_USER: 'bg-blue-100 text-blue-700',
  UPDATE_USER: 'bg-yellow-100 text-yellow-700',
  DEACTIVATE_USER: 'bg-red-100 text-red-600',
  CREATE_BRANCH: 'bg-primary-100 text-primary-700',
  UPDATE_BRANCH: 'bg-yellow-100 text-yellow-700',
  VIEW_DASHBOARD: 'bg-neutral-100 text-neutral-500',
  VIEW_FORECAST: 'bg-purple-100 text-purple-600',
  MFA_VERIFY: 'bg-accent-100 text-accent-700',
  EXPORT_REPORT: 'bg-blue-100 text-blue-600',
}

const ACTIONS = [
  'LOGIN', 'LOGOUT', 'FAILED_LOGIN', 'CREATE_USER', 'UPDATE_USER', 'DEACTIVATE_USER',
  'CREATE_BRANCH', 'UPDATE_BRANCH', 'VIEW_DASHBOARD', 'VIEW_FORECAST', 'MFA_VERIFY', 'EXPORT_REPORT',
]

export default function AuditLogPage() {
  const [page, setPage] = useState(1)
  const [userEmail, setUserEmail] = useState('')
  const [action, setAction] = useState('')
  const [success, setSuccess] = useState('')

  const { data, isLoading } = useQuery({
    queryKey: ['audit-logs', page, userEmail, action, success],
    queryFn: () =>
      axiosInstance
        .get('/admin/audit-logs', {
          params: {
            page,
            page_size: 50,
            user_email: userEmail || undefined,
            action: action || undefined,
            success: success === '' ? undefined : success === 'true',
          },
        })
        .then((r) => r.data),
    keepPreviousData: true,
  })

  const logs = data?.items || []
  const total = data?.total || 0
  const totalPages = data?.total_pages || 1

  const handleDownloadCSV = () => {
    const headers = ['timestamp', 'user_email', 'action', 'resource', 'resource_id', 'ip_address', 'success']
    const rows = logs.map((l) =>
      headers.map((h) => `"${l[h] ?? ''}"`).join(',')
    )
    const csv = [headers.join(','), ...rows].join('\n')
    const blob = new Blob([csv], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `audit_logs_page${page}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="card">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-48">
            <label className="label">User Email</label>
            <div className="relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-neutral-400" />
              <input
                className="input pl-8"
                placeholder="Search by email…"
                value={userEmail}
                onChange={(e) => { setUserEmail(e.target.value); setPage(1) }}
              />
            </div>
          </div>
          <div>
            <label className="label">Action</label>
            <select className="input w-48" value={action} onChange={(e) => { setAction(e.target.value); setPage(1) }}>
              <option value="">All Actions</option>
              {ACTIONS.map((a) => <option key={a} value={a}>{a.replace(/_/g, ' ')}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Result</label>
            <select className="input w-32" value={success} onChange={(e) => { setSuccess(e.target.value); setPage(1) }}>
              <option value="">All</option>
              <option value="true">Success</option>
              <option value="false">Failed</option>
            </select>
          </div>
          <button onClick={handleDownloadCSV} className="btn-secondary flex items-center gap-2">
            <Download size={14} /> Export CSV
          </button>
        </div>
      </div>

      {/* Log table */}
      <div className="card p-0 overflow-hidden">
        {isLoading ? (
          <LoadingSpinner className="h-64" label="Loading audit logs…" />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-neutral-50 border-b border-neutral-200">
                  <tr>
                    <th className="table-header">Timestamp</th>
                    <th className="table-header">User</th>
                    <th className="table-header">Action</th>
                    <th className="table-header">Resource</th>
                    <th className="table-header">IP Address</th>
                    <th className="table-header">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-100">
                  {logs.map((log) => (
                    <tr key={log.id} className="hover:bg-neutral-50 transition-colors">
                      <td className="table-cell text-xs text-neutral-500 whitespace-nowrap">
                        {new Date(log.timestamp).toLocaleString()}
                      </td>
                      <td className="table-cell">
                        <span className="text-neutral-800">{log.user_email || '—'}</span>
                      </td>
                      <td className="table-cell">
                        <span className={clsx('badge', ACTION_COLORS[log.action] || 'bg-neutral-100 text-neutral-600')}>
                          {log.action.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="table-cell text-neutral-500 text-xs">
                        {log.resource || '—'}
                        {log.resource_id && <span className="text-neutral-300"> · {log.resource_id.slice(0, 8)}…</span>}
                      </td>
                      <td className="table-cell text-xs text-neutral-400 font-mono">
                        {log.ip_address || '—'}
                      </td>
                      <td className="table-cell">
                        {log.success ? (
                          <span className="flex items-center gap-1 text-green-600 text-xs">
                            <CheckCircle size={12} /> OK
                          </span>
                        ) : (
                          <span className="flex items-center gap-1 text-red-500 text-xs">
                            <XCircle size={12} /> Fail
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {logs.length === 0 && (
                <div className="text-center py-12 text-neutral-400">No audit logs match your filters.</div>
              )}
            </div>

            {/* Pagination */}
            <div className="flex items-center justify-between px-4 py-3 border-t border-neutral-100 text-sm">
              <span className="text-neutral-500">{total.toLocaleString()} total records</span>
              <div className="flex items-center gap-2">
                <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="btn-secondary px-3 py-1.5 text-xs disabled:opacity-40">
                  Previous
                </button>
                <span className="text-neutral-600 text-xs">Page {page} of {totalPages}</span>
                <button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="btn-secondary px-3 py-1.5 text-xs disabled:opacity-40">
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
