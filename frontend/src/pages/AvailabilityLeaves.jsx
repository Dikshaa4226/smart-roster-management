import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Plus, Check, X, Trash2, Calendar, AlertTriangle, ArrowRight } from 'lucide-react';
import { api } from '../api/client';
import StatusBadge from '../components/StatusBadge';
import Modal from '../components/Modal';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export default function AvailabilityLeaves() {
  const [tab, setTab] = useState('leaves');
  const [leaves, setLeaves] = useState([]);
  const [holidays, setHolidays] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [impactBanner, setImpactBanner] = useState(null);

  // Leave Modal
  const [leaveModal, setLeaveModal] = useState(false);
  const [leaveForm, setLeaveForm] = useState({
    employee_id: '',
    leave_type: 'Planned Leave',
    start_date: '2026-12-16',
    end_date: '2026-12-16',
    reason: '',
    status: 'Pending',
  });

  // Holiday Modal
  const [holModal, setHolModal] = useState(false);
  const [holForm, setHolForm] = useState({ date: '', name: '', type: 'Public Holiday', description: '' });

  const loadAll = async () => {
    const [lv, hol, emps] = await Promise.all([
      api.getLeaves({ status: statusFilter }),
      api.getHolidays(),
      api.getEmployees(),
    ]);
    setLeaves(lv);
    setHolidays(hol);
    setEmployees(emps);
  };

  useEffect(() => {
    loadAll();
  }, [statusFilter]);

  const handleLeaveAction = async (lv, newStatus) => {
    try {
      const res = await api.updateLeave(lv.id, { status: newStatus });
      if (res.roster_impacts && res.roster_impacts.length > 0) {
        const imp = res.roster_impacts[0];
        setImpactBanner({
          employee_name: lv.employee_name,
          status: newStatus,
          mandatory_conflicts: imp.mandatory_conflicts,
          coverage: imp.summary?.coverage_percentage,
        });
      }
      await loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const createLeave = async (e) => {
    e.preventDefault();
    try {
      const res = await api.createLeave(leaveForm);
      setLeaveModal(false);
      if (res.roster_impacts && res.roster_impacts.length > 0) {
        const imp = res.roster_impacts[0];
        setImpactBanner({
          employee_name: 'Selected employee',
          status: leaveForm.status,
          mandatory_conflicts: imp.mandatory_conflicts,
          coverage: imp.summary?.coverage_percentage,
        });
      }
      await loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const deleteLeave = async (id) => {
    if (!window.confirm('Delete this leave record?')) return;
    await api.deleteLeave(id);
    await loadAll();
  };

  const createHoliday = async (e) => {
    e.preventDefault();
    try {
      await api.createHoliday(holForm);
      setHolModal(false);
      setHolForm({ date: '', name: '', type: 'Public Holiday', description: '' });
      await loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const deleteHoliday = async (id) => {
    if (!window.confirm('Remove this public holiday?')) return;
    await api.deleteHoliday(id);
    await loadAll();
  };

  const updateEmpPref = async (emp, patch) => {
    await api.updateEmployeeAvailability(emp.id, patch);
    await loadAll();
  };

  return (
    <div className="space-y-5">
      {impactBanner && (
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-300 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
            <div className="text-sm text-amber-900">
              <span className="font-semibold">Roster Impact Detected:</span> Leave {impactBanner.status.toLowerCase()} for{' '}
              <span className="font-semibold">{impactBanner.employee_name}</span> automatically revalidated the active roster.
              Current coverage: <span className="font-bold">{impactBanner.coverage}%</span> • Mandatory conflicts:{' '}
              <span className="font-bold">{impactBanner.mandatory_conflicts}</span>.
            </div>
          </div>
          <Link
            to="/roster"
            className="inline-flex items-center gap-1 px-3 py-1.5 bg-amber-600 text-white rounded-lg text-xs font-semibold hover:bg-amber-700 shrink-0"
          >
            Inspect & Reassign Backups
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      )}

      {/* Header & Tabs */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setTab('leaves')}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition ${
              tab === 'leaves' ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            Leaves & Comp-Offs ({leaves.length})
          </button>
          <button
            onClick={() => setTab('holidays')}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition ${
              tab === 'holidays' ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            Public Holidays ({holidays.length})
          </button>
          <button
            onClick={() => setTab('preferences')}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition ${
              tab === 'preferences' ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            Employee Availability & Preferences
          </button>
        </div>

        <div className="flex items-center gap-2">
          {tab === 'leaves' && (
            <>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                <option value="">All Statuses</option>
                <option value="Pending">Pending</option>
                <option value="Approved">Approved</option>
                <option value="Rejected">Rejected</option>
              </select>
              <button
                onClick={() => {
                  setLeaveForm({ ...leaveForm, employee_id: employees[0]?.id || '' });
                  setLeaveModal(true);
                }}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700"
              >
                <Plus className="w-4 h-4" />
                Add Leave / Comp-Off
              </button>
            </>
          )}
          {tab === 'holidays' && (
            <button
              onClick={() => setHolModal(true)}
              className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700"
            >
              <Plus className="w-4 h-4" />
              Add Public Holiday
            </button>
          )}
        </div>
      </div>

      {/* Note explaining separation of Employee Availability vs Brand Calendar */}
      <div className="px-4 py-2.5 bg-sky-50 border border-sky-200 rounded-lg text-xs text-sky-900">
        <strong>Separation of Concerns:</strong> Employee leaves, comp-offs, and weekly-off preferences are managed here independently of brand operating calendars (configured under <em>Working Rules</em>). Approving a leave automatically updates any generated roster and flags coverage gaps.
      </div>

      {tab === 'leaves' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-600 uppercase">
                  <th className="py-3 px-4">Employee</th>
                  <th className="py-3 px-4">Brands</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Dates</th>
                  <th className="py-3 px-4">Reason</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {leaves.map((lv) => (
                  <tr key={lv.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-900">{lv.employee_name}</div>
                      <div className="text-xs text-slate-500">{lv.emp_code}</div>
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-600">
                      {lv.brand_names?.length ? lv.brand_names.join(', ') : 'Backup Pool'}
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-800">{lv.leave_type}</td>
                    <td className="py-3 px-4 text-xs text-slate-700 whitespace-nowrap">
                      {lv.start_date} {lv.end_date !== lv.start_date ? `→ ${lv.end_date}` : ''}
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-600 max-w-xs">{lv.reason || '-'}</td>
                    <td className="py-3 px-4">
                      <StatusBadge status={lv.status} />
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap">
                      {lv.status !== 'Approved' && (
                        <button
                          onClick={() => handleLeaveAction(lv, 'Approved')}
                          className="inline-flex items-center gap-1 px-2.5 py-1 mr-1 text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200 rounded-lg hover:bg-emerald-100"
                        >
                          <Check className="w-3.5 h-3.5" />
                          Approve
                        </button>
                      )}
                      {lv.status !== 'Rejected' && (
                        <button
                          onClick={() => handleLeaveAction(lv, 'Rejected')}
                          className="inline-flex items-center gap-1 px-2.5 py-1 mr-1 text-xs font-medium bg-rose-50 text-rose-700 border border-rose-200 rounded-lg hover:bg-rose-100"
                        >
                          <X className="w-3.5 h-3.5" />
                          Reject
                        </button>
                      )}
                      <button
                        onClick={() => deleteLeave(lv.id)}
                        className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'holidays' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-600 uppercase">
                <th className="py-3 px-4">Date</th>
                <th className="py-3 px-4">Holiday Name</th>
                <th className="py-3 px-4">Type</th>
                <th className="py-3 px-4">Description</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {holidays.map((h) => (
                <tr key={h.id}>
                  <td className="py-3 px-4 font-medium text-slate-900 flex items-center gap-2">
                    <Calendar className="w-4 h-4 text-sky-600" />
                    {h.date}
                  </td>
                  <td className="py-3 px-4 font-semibold text-slate-800">{h.name}</td>
                  <td className="py-3 px-4">
                    <StatusBadge status="Holiday" label={h.type} />
                  </td>
                  <td className="py-3 px-4 text-xs text-slate-500">{h.description}</td>
                  <td className="py-3 px-4 text-right">
                    <button onClick={() => deleteHoliday(h.id)} className="p-1.5 text-slate-400 hover:text-rose-600">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'preferences' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-600 uppercase">
                  <th className="py-3 px-4">Employee</th>
                  <th className="py-3 px-4">Availability</th>
                  <th className="py-3 px-4">Shift Preference</th>
                  <th className="py-3 px-4">Preferred Weekly Off</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {employees.map((emp) => (
                  <tr key={emp.id}>
                    <td className="py-2.5 px-4">
                      <div className="font-medium text-slate-900">{emp.full_name}</div>
                      <div className="text-xs text-slate-500">{emp.employee_id} • {emp.pod_name}</div>
                    </td>
                    <td className="py-2.5 px-4">
                      <select
                        value={emp.availability_status}
                        onChange={(e) => updateEmpPref(emp, { availability_status: e.target.value })}
                        className="px-2.5 py-1 text-xs border border-slate-300 rounded-lg bg-white"
                      >
                        <option value="Available">Available</option>
                        <option value="On Leave">On Leave</option>
                        <option value="Limited">Limited</option>
                        <option value="Inactive">Inactive</option>
                      </select>
                    </td>
                    <td className="py-2.5 px-4">
                      <select
                        value={emp.shift_preference || 'General'}
                        onChange={(e) => updateEmpPref(emp, { shift_preference: e.target.value })}
                        className="px-2.5 py-1 text-xs border border-slate-300 rounded-lg bg-white"
                      >
                        <option value="General">General</option>
                        <option value="Morning">Morning</option>
                        <option value="Evening">Evening</option>
                      </select>
                    </td>
                    <td className="py-2.5 px-4">
                      <div className="flex flex-wrap gap-1">
                        {WEEKDAYS.map((day, idx) => {
                          const active = (emp.weekly_off_preferences || []).includes(idx);
                          return (
                            <button
                              key={day}
                              onClick={() => {
                                const curr = emp.weekly_off_preferences || [];
                                const next = active ? curr.filter((x) => x !== idx) : [idx];
                                updateEmpPref(emp, { weekly_off_preferences: next.length ? next : [6] });
                              }}
                              className={`px-2 py-0.5 text-xs rounded border ${
                                active
                                  ? 'bg-indigo-600 text-white border-indigo-600'
                                  : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                              }`}
                            >
                              {day}
                            </button>
                          );
                        })}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Leave Modal */}
      <Modal isOpen={leaveModal} onClose={() => setLeaveModal(false)} title="Create Leave / Comp-Off Request">
        <form onSubmit={createLeave} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Employee *</label>
            <select
              required
              value={leaveForm.employee_id}
              onChange={(e) => setLeaveForm({ ...leaveForm, employee_id: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
            >
              {employees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.full_name} ({e.employee_id}) — {(e.brand_names || []).join(', ') || 'Pool'}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Leave Type</label>
              <select
                value={leaveForm.leave_type}
                onChange={(e) => setLeaveForm({ ...leaveForm, leave_type: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                <option value="Planned Leave">Planned Leave</option>
                <option value="Casual Leave">Casual Leave</option>
                <option value="Sick Leave">Sick Leave</option>
                <option value="Emergency Leave">Emergency Leave</option>
                <option value="Comp-Off">Comp-Off</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Initial Status</label>
              <select
                value={leaveForm.status}
                onChange={(e) => setLeaveForm({ ...leaveForm, status: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                <option value="Pending">Pending</option>
                <option value="Approved">Approved (Immediately Sync Roster)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Start Date</label>
              <input
                type="date"
                required
                value={leaveForm.start_date}
                onChange={(e) => setLeaveForm({ ...leaveForm, start_date: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">End Date</label>
              <input
                type="date"
                required
                value={leaveForm.end_date}
                onChange={(e) => setLeaveForm({ ...leaveForm, end_date: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Reason</label>
            <input
              value={leaveForm.reason}
              onChange={(e) => setLeaveForm({ ...leaveForm, reason: e.target.value })}
              placeholder="e.g., Personal leave / Planned vacation"
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
            <button type="button" onClick={() => setLeaveModal(false)} className="px-4 py-2 text-sm bg-slate-100 rounded-lg">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 text-sm bg-indigo-600 text-white rounded-lg">
              Submit Request
            </button>
          </div>
        </form>
      </Modal>

      {/* Holiday Modal */}
      <Modal isOpen={holModal} onClose={() => setHolModal(false)} title="Add Public Holiday">
        <form onSubmit={createHoliday} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Date *</label>
              <input
                type="date"
                required
                value={holForm.date}
                onChange={(e) => setHolForm({ ...holForm, date: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Holiday Name *</label>
              <input
                required
                value={holForm.name}
                onChange={(e) => setHolForm({ ...holForm, name: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Description</label>
            <input
              value={holForm.description}
              onChange={(e) => setHolForm({ ...holForm, description: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
            <button type="button" onClick={() => setHolModal(false)} className="px-4 py-2 text-sm bg-slate-100 rounded-lg">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 text-sm bg-indigo-600 text-white rounded-lg">
              Add Holiday
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
