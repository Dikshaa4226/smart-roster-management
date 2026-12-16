import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Plus, Edit2, Trash2, Shield, Users, ArrowRight } from 'lucide-react';
import { api } from '../api/client';
import Modal from '../components/Modal';

export default function Pods() {
  const [pods, setPods] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [loading, setLoading] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingPod, setEditingPod] = useState(null);
  const [form, setForm] = useState({ name: '', description: '', lead_employee_id: '', employee_ids: [] });

  const loadData = async () => {
    setLoading(true);
    try {
      const [p, e] = await Promise.all([api.getPods(), api.getEmployees()]);
      setPods(p);
      setEmployees(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const openCreate = () => {
    setEditingPod(null);
    setForm({ name: '', description: '', lead_employee_id: '', employee_ids: [] });
    setModalOpen(true);
  };

  const openEdit = (pod) => {
    setEditingPod(pod);
    setForm({
      name: pod.name,
      description: pod.description || '',
      lead_employee_id: pod.lead_employee_id || '',
      employee_ids: (pod.employees || []).map((e) => e.id),
    });
    setModalOpen(true);
  };

  const toggleEmp = (eid) => {
    setForm((prev) => ({
      ...prev,
      employee_ids: prev.employee_ids.includes(eid)
        ? prev.employee_ids.filter((x) => x !== eid)
        : [...prev.employee_ids, eid],
    }));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      if (editingPod) {
        await api.updatePod(editingPod.id, form);
      } else {
        await api.createPod(form);
      }
      setModalOpen(false);
      await loadData();
    } catch (err) {
      alert(err.message);
    }
  };

  const handleDelete = async (pod) => {
    if (!window.confirm(`Delete pod "${pod.name}"?`)) return;
    await api.deletePod(pod.id);
    await loadData();
  };

  return (
    <div className="space-y-5">
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Operational Pods ({pods.length})</h2>
          <p className="text-xs text-slate-500">Organize pod leads, specialists, brands, and processes into accountable operational units</p>
        </div>
        <button
          onClick={openCreate}
          className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg"
        >
          <Plus className="w-4 h-4" />
          Create Pod
        </button>
      </div>

      {loading ? (
        <div className="p-8 text-center text-slate-500 bg-white rounded-xl border border-slate-200">Loading pods...</div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {pods.map((pod) => (
            <div key={pod.id} className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs flex flex-col justify-between">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-slate-900">{pod.name}</h3>
                    <p className="text-xs text-slate-500 mt-0.5">{pod.description}</p>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => openEdit(pod)}
                      className="p-1.5 text-slate-500 hover:text-blue-600 hover:bg-blue-50 rounded-lg"
                      title="Edit pod"
                    >
                      <Edit2 className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => handleDelete(pod)}
                      className="p-1.5 text-slate-500 hover:text-rose-600 hover:bg-rose-50 rounded-lg"
                      title="Delete pod"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                <div className="mt-4 p-3 rounded-lg bg-indigo-50/70 border border-indigo-100 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm">
                    <Shield className="w-4 h-4 text-indigo-600" />
                    <span className="text-slate-600">Pod Lead:</span>
                    <span className="font-semibold text-slate-900">{pod.lead_name}</span>
                  </div>
                  <span className="text-xs font-medium text-indigo-700">{pod.employee_count} Members</span>
                </div>

                <div className="mt-4">
                  <div className="text-xs font-medium text-slate-500 mb-1.5">Associated Brands ({pod.brands?.length || 0})</div>
                  <div className="flex flex-wrap gap-1.5">
                    {pod.brands?.map((b) => (
                      <span key={b.id} className="px-2 py-0.5 text-xs bg-blue-50 text-blue-700 rounded border border-blue-100">
                        {b.name}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="mt-4">
                  <div className="text-xs font-medium text-slate-500 mb-1.5">Team Members</div>
                  <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto">
                    {pod.employees?.map((e) => (
                      <span
                        key={e.id}
                        className={`px-2 py-0.5 text-xs rounded-full border ${
                          e.is_pod_lead
                            ? 'bg-indigo-100 text-indigo-800 border-indigo-200 font-semibold'
                            : e.is_backup_pool
                            ? 'bg-slate-100 text-slate-700 border-slate-200'
                            : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        }`}
                      >
                        {e.full_name} {e.is_backup_pool ? '(Pool)' : ''}
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              <div className="mt-5 pt-3 border-t border-slate-100 flex items-center justify-between">
                <div className="flex gap-1">
                  {pod.processes?.map((pr) => (
                    <span key={pr.id} className="px-1.5 py-0.5 text-[11px] font-medium bg-slate-100 text-slate-700 rounded">
                      {pr.code}
                    </span>
                  ))}
                </div>
                <Link
                  to={`/roster?view=pod&podId=${pod.id}`}
                  className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"
                >
                  <Users className="w-3.5 h-3.5" />
                  View Pod Roster
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingPod ? `Edit Pod: ${editingPod.name}` : 'Create Operational Pod'}
      >
        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Pod Name *</label>
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Description</label>
            <input
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Pod Lead</label>
            <select
              value={form.lead_employee_id}
              onChange={(e) => setForm({ ...form, lead_employee_id: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
            >
              <option value="">Select Pod Lead</option>
              {employees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.full_name} ({e.employee_id})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">Assigned Employees ({form.employee_ids.length})</label>
            <div className="max-h-48 overflow-y-auto border border-slate-200 rounded-lg p-2 grid grid-cols-1 sm:grid-cols-2 gap-1.5">
              {employees.map((e) => (
                <label key={e.id} className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer p-1 hover:bg-slate-50 rounded">
                  <input
                    type="checkbox"
                    checked={form.employee_ids.includes(e.id)}
                    onChange={() => toggleEmp(e.id)}
                  />
                  {e.full_name} ({e.employee_id})
                </label>
              ))}
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
            <button type="button" onClick={() => setModalOpen(false)} className="px-4 py-2 text-sm bg-slate-100 rounded-lg">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 text-sm bg-indigo-600 text-white rounded-lg hover:bg-indigo-700">
              Save Pod
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
