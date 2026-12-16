import React, { useEffect, useState } from 'react';
import { Plus, Search, Edit2, Trash2, Eye, Mail, Phone, Calendar } from 'lucide-react';
import { api } from '../api/client';
import StatusBadge from '../components/StatusBadge';
import Modal from '../components/Modal';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

const EMPTY_FORM = {
  employee_id: '',
  full_name: '',
  email: '',
  contact_number: '',
  pod_id: '',
  is_pod_lead: false,
  is_backup_pool: false,
  assigned_brands: [],
  assigned_processes: [],
  weekly_off_preferences: [6],
  availability_status: 'Available',
  joining_date: '2026-01-01',
  shift_preference: 'General',
};

export default function Employees() {
  const [employees, setEmployees] = useState([]);
  const [pods, setPods] = useState([]);
  const [brands, setBrands] = useState([]);
  const [processes, setProcesses] = useState([]);
  const [filters, setFilters] = useState({ search: '', pod_id: '', brand_id: '', process_id: '' });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  const [detailEmp, setDetailEmp] = useState(null);

  const loadMetadata = async () => {
    const [p, b, pr] = await Promise.all([api.getPods(), api.getBrands(), api.getProcesses()]);
    setPods(p);
    setBrands(b);
    setProcesses(pr);
  };

  const loadEmployees = async (f = filters) => {
    setLoading(true);
    try {
      const list = await api.getEmployees(f);
      setEmployees(list);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMetadata();
    loadEmployees();
  }, []);

  useEffect(() => {
    const t = setTimeout(() => loadEmployees(filters), 200);
    return () => clearTimeout(t);
  }, [filters]);

  const openCreate = () => {
    setEditingId(null);
    const nextNum = employees.length + 1;
    setForm({
      ...EMPTY_FORM,
      employee_id: `EMP-${String(nextNum).padStart(3, '0')}`,
      pod_id: pods[0]?.id || '',
    });
    setError('');
    setFormOpen(true);
  };

  const openEdit = (emp) => {
    setEditingId(emp.id);
    setForm({
      employee_id: emp.employee_id,
      full_name: emp.full_name,
      email: emp.email,
      contact_number: emp.contact_number || '',
      pod_id: emp.pod_id || '',
      is_pod_lead: !!emp.is_pod_lead,
      is_backup_pool: !!emp.is_backup_pool,
      assigned_brands: emp.assigned_brands || [],
      assigned_processes: emp.assigned_processes || [],
      weekly_off_preferences: emp.weekly_off_preferences || [6],
      availability_status: emp.availability_status || 'Available',
      joining_date: emp.joining_date || '2026-01-01',
      shift_preference: emp.shift_preference || 'General',
    });
    setError('');
    setFormOpen(true);
  };

  const toggleArrayField = (field, val) => {
    setForm((prev) => {
      const arr = prev[field] || [];
      return {
        ...prev,
        [field]: arr.includes(val) ? arr.filter((x) => x !== val) : [...arr, val],
      };
    });
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      if (editingId) {
        await api.updateEmployee(editingId, form);
      } else {
        await api.createEmployee(form);
      }
      setFormOpen(false);
      await loadEmployees();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (emp) => {
    if (!window.confirm(`Delete ${emp.full_name} (${emp.employee_id})?`)) return;
    try {
      await api.deleteEmployee(emp.id);
      await loadEmployees();
    } catch (err) {
      alert(err.message);
    }
  };

  const openDetails = async (emp) => {
    try {
      const full = await api.getEmployee(emp.id);
      setDetailEmp(full);
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <div className="space-y-5">
      {/* Header & Filters */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Employee Directory ({employees.length})</h2>
            <p className="text-xs text-slate-500">Manage team members, pod assignments, brands, processes, and weekly-off preferences</p>
          </div>
          <button
            onClick={openCreate}
            className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg transition"
          >
            <Plus className="w-4 h-4" />
            Add Employee
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search name, ID, email..."
              value={filters.search}
              onChange={(e) => setFilters({ ...filters, search: e.target.value })}
              className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <select
            value={filters.pod_id}
            onChange={(e) => setFilters({ ...filters, pod_id: e.target.value })}
            className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            <option value="">All Pods</option>
            {pods.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
          <select
            value={filters.brand_id}
            onChange={(e) => setFilters({ ...filters, brand_id: e.target.value })}
            className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            <option value="">All Brands</option>
            {brands.map((b) => (
              <option key={b.id} value={b.id}>{b.name}</option>
            ))}
          </select>
          <select
            value={filters.process_id}
            onChange={(e) => setFilters({ ...filters, process_id: e.target.value })}
            className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            <option value="">All Processes</option>
            {processes.map((pr) => (
              <option key={pr.id} value={pr.id}>{pr.name} ({pr.code})</option>
            ))}
          </select>
        </div>
      </div>

      {/* Employees Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-600 uppercase tracking-wider">
                <th className="py-3 px-4">Employee</th>
                <th className="py-3 px-4">Pod & Lead</th>
                <th className="py-3 px-4">Assigned Brands</th>
                <th className="py-3 px-4">Processes</th>
                <th className="py-3 px-4">Weekly Off Pref</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {loading && employees.length === 0 ? (
                <tr><td colSpan="7" className="py-8 text-center text-slate-500">Loading employees...</td></tr>
              ) : employees.length === 0 ? (
                <tr><td colSpan="7" className="py-8 text-center text-slate-500">No employees match your filters.</td></tr>
              ) : (
                employees.map((emp) => (
                  <tr key={emp.id} className="hover:bg-slate-50/70 transition">
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-900 flex items-center gap-2">
                        {emp.full_name}
                        {emp.is_pod_lead && (
                          <span className="px-1.5 py-0.5 text-[10px] font-semibold bg-indigo-100 text-indigo-700 rounded">
                            LEAD
                          </span>
                        )}
                        {emp.is_backup_pool && (
                          <span className="px-1.5 py-0.5 text-[10px] font-semibold bg-slate-200 text-slate-700 rounded">
                            POOL
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-slate-500">{emp.employee_id} • {emp.email}</div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-800">{emp.pod_name}</div>
                      <div className="text-xs text-slate-500">Lead: {emp.pod_lead_name}</div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex flex-wrap gap-1 max-w-[200px]">
                        {emp.brand_names?.length > 0 ? (
                          emp.brand_names.map((bn) => (
                            <span key={bn} className="px-2 py-0.5 text-xs bg-blue-50 text-blue-700 rounded border border-blue-100">
                              {bn}
                            </span>
                          ))
                        ) : (
                          <span className="text-xs text-slate-400 italic">Cross-Pod Pool</span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex flex-wrap gap-1">
                        {emp.process_details?.map((pd) => (
                          <span key={pd.id} className="px-1.5 py-0.5 text-xs font-medium bg-slate-100 text-slate-700 rounded">
                            {pd.code}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-600">
                      {(emp.weekly_off_preferences || []).map((d) => WEEKDAYS[d]).join(', ') || 'Sun'}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge status={emp.availability_status} />
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap">
                      <button
                        onClick={() => openDetails(emp)}
                        className="p-1.5 text-slate-500 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg transition"
                        title="View details"
                      >
                        <Eye className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => openEdit(emp)}
                        className="p-1.5 text-slate-500 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition"
                        title="Edit employee"
                      >
                        <Edit2 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => handleDelete(emp)}
                        className="p-1.5 text-slate-500 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition"
                        title="Delete employee"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add / Edit Modal */}
      <Modal
        isOpen={formOpen}
        onClose={() => setFormOpen(false)}
        title={editingId ? 'Edit Employee' : 'Add New Employee'}
        subtitle="Configure employee profile, pod, brand assignments, processes, and weekly-off preferences"
      >
        <form onSubmit={handleSave} className="space-y-4">
          {error && <div className="p-3 text-sm bg-rose-50 text-rose-700 rounded-lg border border-rose-200">{error}</div>}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Employee ID *</label>
              <input
                required
                value={form.employee_id}
                onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Full Name *</label>
              <input
                required
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Email *</label>
              <input
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Contact Number</label>
              <input
                value={form.contact_number}
                onChange={(e) => setForm({ ...form, contact_number: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Operational Pod</label>
              <select
                value={form.pod_id}
                onChange={(e) => setForm({ ...form, pod_id: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                <option value="">Select Pod</option>
                {pods.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Availability Status</label>
              <select
                value={form.availability_status}
                onChange={(e) => setForm({ ...form, availability_status: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                <option value="Available">Available</option>
                <option value="On Leave">On Leave</option>
                <option value="Limited">Limited</option>
                <option value="Inactive">Inactive</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Joining Date</label>
              <input
                type="date"
                value={form.joining_date}
                onChange={(e) => setForm({ ...form, joining_date: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Shift Preference</label>
              <select
                value={form.shift_preference}
                onChange={(e) => setForm({ ...form, shift_preference: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                <option value="General">General (9 AM - 6 PM)</option>
                <option value="Morning">Morning (7 AM - 4 PM)</option>
                <option value="Evening">Evening (1 PM - 10 PM)</option>
              </select>
            </div>
          </div>

          <div className="flex items-center gap-6 pt-1">
            <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={form.is_pod_lead}
                onChange={(e) => setForm({ ...form, is_pod_lead: e.target.checked })}
                className="rounded border-slate-300"
              />
              Pod Lead
            </label>
            <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={form.is_backup_pool}
                onChange={(e) => setForm({ ...form, is_backup_pool: e.target.checked })}
                className="rounded border-slate-300"
              />
              Cross-Pod Backup Pool Specialist
            </label>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">Weekly Off Preferences</label>
            <div className="flex flex-wrap gap-2">
              {WEEKDAYS.map((day, idx) => {
                const active = form.weekly_off_preferences.includes(idx);
                return (
                  <button
                    type="button"
                    key={day}
                    onClick={() => toggleArrayField('weekly_off_preferences', idx)}
                    className={`px-3 py-1 rounded-lg text-xs font-medium border transition ${
                      active
                        ? 'bg-indigo-600 text-white border-indigo-600'
                        : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
                    }`}
                  >
                    {day}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">Assigned Processes</label>
            <div className="flex flex-wrap gap-2">
              {processes.map((pr) => {
                const active = form.assigned_processes.includes(pr.id);
                return (
                  <button
                    type="button"
                    key={pr.id}
                    onClick={() => toggleArrayField('assigned_processes', pr.id)}
                    className={`px-3 py-1 rounded-lg text-xs font-medium border transition ${
                      active
                        ? 'bg-emerald-600 text-white border-emerald-600'
                        : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
                    }`}
                  >
                    {pr.name} ({pr.code})
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">Assigned Brands</label>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-36 overflow-y-auto p-2 border border-slate-200 rounded-lg">
              {brands.map((b) => {
                const active = form.assigned_brands.includes(b.id);
                return (
                  <label key={b.id} className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={active}
                      onChange={() => toggleArrayField('assigned_brands', b.id)}
                      className="rounded border-slate-300"
                    />
                    {b.name}
                  </label>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end gap-3 pt-3 border-t border-slate-200">
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="px-4 py-2 text-sm font-medium text-slate-700 bg-slate-100 rounded-lg hover:bg-slate-200"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 disabled:opacity-50"
            >
              {saving ? 'Saving...' : editingId ? 'Save Changes' : 'Create Employee'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Employee Detail Modal */}
      <Modal
        isOpen={!!detailEmp}
        onClose={() => setDetailEmp(null)}
        title={detailEmp ? `${detailEmp.full_name} (${detailEmp.employee_id})` : ''}
        subtitle={detailEmp ? `${detailEmp.pod_name} • Lead: ${detailEmp.pod_lead_name}` : ''}
      >
        {detailEmp && (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4 bg-slate-50 p-4 rounded-xl border border-slate-200">
              <div className="flex items-center gap-2 text-slate-700">
                <Mail className="w-4 h-4 text-slate-400" />
                {detailEmp.email}
              </div>
              <div className="flex items-center gap-2 text-slate-700">
                <Phone className="w-4 h-4 text-slate-400" />
                {detailEmp.contact_number || 'N/A'}
              </div>
              <div className="flex items-center gap-2 text-slate-700">
                <Calendar className="w-4 h-4 text-slate-400" />
                Joined: {detailEmp.joining_date}
              </div>
              <div>
                <StatusBadge status={detailEmp.availability_status} />
              </div>
            </div>

            <div>
              <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">Assigned Brands & Processes</h4>
              <div className="flex flex-wrap gap-2">
                {detailEmp.brand_names?.map((b) => (
                  <span key={b} className="px-2.5 py-1 bg-blue-50 text-blue-700 rounded-lg text-xs font-medium border border-blue-100">
                    {b}
                  </span>
                ))}
                {detailEmp.process_details?.map((p) => (
                  <span key={p.id} className="px-2.5 py-1 bg-emerald-50 text-emerald-700 rounded-lg text-xs font-medium border border-emerald-100">
                    {p.name} ({p.code})
                  </span>
                ))}
              </div>
            </div>

            <div>
              <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">Leave History</h4>
              {detailEmp.leaves?.length > 0 ? (
                <div className="space-y-2">
                  {detailEmp.leaves.map((lv) => (
                    <div key={lv.id} className="flex items-center justify-between p-2.5 bg-slate-50 rounded-lg border border-slate-200 text-xs">
                      <div>
                        <span className="font-semibold text-slate-800">{lv.leave_type}</span> • {lv.start_date} to {lv.end_date}
                        <div className="text-slate-500">{lv.reason}</div>
                      </div>
                      <StatusBadge status={lv.status} />
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500">No leave requests recorded.</p>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
