import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Users,
  Briefcase,
  Layers,
  Workflow,
  UserCheck,
  UserMinus,
  CalendarOff,
  Clock,
  ShieldCheck,
  AlertTriangle,
  RefreshCw,
  ArrowRight,
  Activity,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  AreaChart,
  Area,
  Legend,
  Cell,
} from 'recharts';
import { api } from '../api/client';
import StatusBadge from '../components/StatusBadge';

export default function Dashboard({ onRefreshGlobal }) {
  const [data, setData] = useState(null);
  const [selectedDate, setSelectedDate] = useState('2026-12-15');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadDashboard = async (dt = selectedDate) => {
    setLoading(true);
    setError('');
    try {
      const res = await api.getDashboard(dt);
      setData(res);
      if (onRefreshGlobal) onRefreshGlobal(res.kpis?.scheduling_conflicts || 0);
    } catch (err) {
      setError(err.message || 'Failed to load dashboard data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard(selectedDate);
  }, [selectedDate]);

  if (loading && !data) {
    return (
      <div className="flex items-center justify-center h-64 text-slate-500 text-sm">
        Loading real-time operations telemetry...
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-700">
        <p className="font-semibold">Unable to load dashboard</p>
        <p className="text-sm mt-1">{error}</p>
        <button
          onClick={() => loadDashboard()}
          className="mt-3 px-4 py-2 bg-rose-600 text-white rounded-lg text-sm font-medium"
        >
          Retry
        </button>
      </div>
    );
  }

  const { kpis, charts, recent_activity, active_roster, reference_date } = data;

  const topKpis = [
    { label: 'Total Employees', value: kpis.total_employees, icon: Users, color: 'text-indigo-600 bg-indigo-50' },
    { label: 'Total Brands', value: kpis.total_brands, icon: Briefcase, color: 'text-violet-600 bg-violet-50' },
    { label: 'Operational Pods', value: kpis.total_pods, icon: Layers, color: 'text-sky-600 bg-sky-50' },
    { label: 'Active Processes', value: kpis.total_processes, icon: Workflow, color: 'text-teal-600 bg-teal-50' },
    { label: 'Working Today', value: kpis.employees_working_today, icon: UserCheck, color: 'text-emerald-600 bg-emerald-50' },
    { label: 'On Leave Today', value: kpis.employees_on_leave, icon: UserMinus, color: 'text-rose-600 bg-rose-50' },
    { label: 'Weekly Off Today', value: kpis.employees_on_weekly_off, icon: CalendarOff, color: 'text-slate-600 bg-slate-100' },
    { label: 'Pending Approvals', value: kpis.pending_approvals, icon: Clock, color: 'text-amber-600 bg-amber-50' },
    {
      label: 'Monthly Coverage',
      value: `${kpis.coverage_percentage}%`,
      icon: ShieldCheck,
      color: kpis.coverage_percentage >= 95 ? 'text-emerald-600 bg-emerald-50' : 'text-amber-600 bg-amber-50',
    },
    {
      label: 'Scheduling Conflicts',
      value: kpis.scheduling_conflicts,
      icon: AlertTriangle,
      color: kpis.scheduling_conflicts > 0 ? 'text-rose-600 bg-rose-50' : 'text-emerald-600 bg-emerald-50',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Top Toolbar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h2 className="text-base font-semibold text-slate-900">Operations Overview</h2>
            {active_roster?.month && (
              <StatusBadge
                status={active_roster.status || 'Draft'}
                label={`Roster ${active_roster.year}-${String(active_roster.month).padStart(2, '0')} (${active_roster.status})`}
              />
            )}
            {active_roster?.is_stale && (
              <StatusBadge status="Warning" label="Revalidation Recommended" />
            )}
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            Live database metrics for reference date <span className="font-medium text-slate-700">{reference_date}</span>
          </p>
        </div>

        <div className="flex items-center gap-2.5 flex-wrap">
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="px-3 py-1.5 text-sm border border-slate-300 rounded-lg bg-white text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
          <button
            onClick={() => loadDashboard(selectedDate)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg transition"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <Link
            to="/roster"
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-sm font-medium text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg transition"
          >
            Open Roster Engine
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </div>

      {/* 10 KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {topKpis.map((item) => {
          const Icon = item.icon;
          return (
            <div
              key={item.label}
              className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs hover:shadow-sm transition"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">{item.label}</span>
                <div className={`p-2 rounded-lg ${item.color}`}>
                  <Icon className="w-4 h-4" />
                </div>
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">{item.value}</div>
            </div>
          );
        })}
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Employee Distribution Across Pods</h3>
              <p className="text-xs text-slate-500">Headcount & managed brands per operational pod</p>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.pod_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="employees" name="Employees" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                <Bar dataKey="brands" name="Brands" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Daily Workforce Availability</h3>
              <p className="text-xs text-slate-500">Working vs Weekly Off vs Leave vs Holiday across the month</p>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={charts.daily_availability}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip labelFormatter={(val) => `Day ${val}`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area type="monotone" dataKey="working" stackId="1" stroke="#10b981" fill="#10b981" fillOpacity={0.6} name="Working" />
                <Area type="monotone" dataKey="weekly_off" stackId="1" stroke="#64748b" fill="#94a3b8" fillOpacity={0.5} name="Weekly Off" />
                <Area type="monotone" dataKey="leave" stackId="1" stroke="#f43f5e" fill="#f43f5e" fillOpacity={0.6} name="Leave / Comp-Off" />
                <Area type="monotone" dataKey="holiday" stackId="1" stroke="#0284c7" fill="#38bdf8" fillOpacity={0.6} name="Holiday" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Charts Row 2 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
          <div className="mb-4">
            <h3 className="text-sm font-semibold text-slate-900">Employee Allocation Across Brands</h3>
            <p className="text-xs text-slate-500">Single-resource (~80%) vs multi-resource (~20%) & backup pool</p>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.brand_allocation} margin={{ bottom: 40 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" angle={-35} textAnchor="end" interval={0} tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="employees" name="Assigned Staff" radius={[4, 4, 0, 0]}>
                  {charts.brand_allocation.map((entry, idx) => (
                    <Cell
                      key={idx}
                      fill={entry.tier === 'Multi' ? '#7c3aed' : entry.tier === 'Pool' ? '#0f172a' : '#2563eb'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
          <div className="mb-4">
            <h3 className="text-sm font-semibold text-slate-900">Brand-wise Coverage Status (%)</h3>
            <p className="text-xs text-slate-500">Monthly required vs covered process slots per brand</p>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.brand_coverage} margin={{ bottom: 40 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" angle={-35} textAnchor="end" interval={0} tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} />
                <Tooltip formatter={(v) => `${v}%`} />
                <Bar dataKey="coverage_pct" name="Coverage %" radius={[4, 4, 0, 0]}>
                  {charts.brand_coverage.map((entry, idx) => (
                    <Cell
                      key={idx}
                      fill={entry.coverage_pct >= 99 ? '#10b981' : entry.coverage_pct >= 85 ? '#f59e0b' : '#ef4444'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent Activity */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-indigo-600" />
            <h3 className="text-sm font-semibold text-slate-900">Recent Operational Activity</h3>
          </div>
          <span className="text-xs text-slate-400">Latest audit events from MongoDB</span>
        </div>
        {recent_activity.length === 0 ? (
          <p className="text-sm text-slate-500 py-4">No recent activity logged yet.</p>
        ) : (
          <div className="divide-y divide-slate-100">
            {recent_activity.map((item) => (
              <div key={item.id} className="py-2.5 flex items-start justify-between gap-4 text-sm">
                <div>
                  <span className="inline-block px-2 py-0.5 mr-2 text-[11px] font-semibold rounded bg-slate-100 text-slate-700">
                    {item.action}
                  </span>
                  <span className="text-slate-700">{item.description}</span>
                </div>
                <span className="text-xs text-slate-400 whitespace-nowrap">
                  {item.created_at ? new Date(item.created_at).toLocaleString() : ''}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
