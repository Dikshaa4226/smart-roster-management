import React, { useEffect, useState } from 'react';
import { Plus, Edit2, Trash2, Users, Briefcase, Workflow } from 'lucide-react';
import { api } from '../api/client';
import Modal from '../components/Modal';

export default function BrandsProcesses() {
  const [brands, setBrands] = useState([]);
  const [processes, setProcesses] = useState([]);
  const [pods, setPods] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [tab, setTab] = useState('brands');
  const [loading, setLoading] = useState(true);

  // Brand Modal
  const [brandModal, setBrandModal] = useState(false);
  const [editingBrand, setEditingBrand] = useState(null);
  const [brandForm, setBrandForm] = useState({ name: '', pod_id: '', processes: [] });

  // Brand Assignment Modal
  const [assignModal, setAssignModal] = useState(null);
  const [selectedEmpIds, setSelectedEmpIds] = useState([]);

  // Process Modal
  const [procModal, setProcModal] = useState(false);
  const [editingProc, setEditingProc] = useState(null);
  const [procForm, setProcForm] = useState({ name: '', code: '', description: '', default_min_coverage: 1, color: '#2563EB' });

  const loadAll = async () => {
    setLoading(true);
    try {
      const [b, pr, p, e] = await Promise.all([
        api.getBrands(),
        api.getProcesses(),
        api.getPods(),
        api.getEmployees(),
      ]);
      setBrands(b);
      setProcesses(pr);
      setPods(p);
      setEmployees(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const singleCount = brands.filter((b) => b.employee_count <= 1).length;
  const multiCount = brands.filter((b) => b.employee_count > 1).length;
  const singlePct = brands.length ? Math.round((singleCount / brands.length) * 100) : 0;

  const openBrandCreate = () => {
    setEditingBrand(null);
    setBrandForm({
      name: '',
      pod_id: pods[0]?.id || '',
      processes: processes.slice(0, 2).map((p) => ({ process_id: p.id, min_coverage: 1 })),
    });
    setBrandModal(true);
  };

  const openBrandEdit = (b) => {
    setEditingBrand(b);
    setBrandForm({
      name: b.name,
      pod_id: b.pod_id || '',
      processes: (b.processes || []).map((bp) => ({
        process_id: bp.process_id,
        min_coverage: bp.min_coverage || 1,
      })),
    });
    setBrandModal(true);
  };

  const toggleBrandProc = (procId) => {
    setBrandForm((prev) => {
      const exists = prev.processes.some((p) => p.process_id === procId);
      if (exists) {
        return { ...prev, processes: prev.processes.filter((p) => p.process_id !== procId) };
      }
      return { ...prev, processes: [...prev.processes, { process_id: procId, min_coverage: 1 }] };
    });
  };

  const setProcCoverage = (procId, cov) => {
    setBrandForm((prev) => ({
      ...prev,
      processes: prev.processes.map((p) =>
        p.process_id === procId ? { ...p, min_coverage: Math.max(1, Number(cov) || 1) } : p
      ),
    }));
  };

  const saveBrand = async (e) => {
    e.preventDefault();
    try {
      if (editingBrand) {
        await api.updateBrand(editingBrand.id, brandForm);
      } else {
        await api.createBrand(brandForm);
      }
      setBrandModal(false);
      await loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const deleteBrand = async (b) => {
    if (!window.confirm(`Delete brand "${b.name}"?`)) return;
    await api.deleteBrand(b.id);
    await loadAll();
  };

  const openAssignModal = (b) => {
    setAssignModal(b);
    setSelectedEmpIds((b.assigned_employees || []).map((e) => e.id));
  };

  const saveAssignments = async () => {
    await api.updateBrandAssignments(assignModal.id, selectedEmpIds);
    setAssignModal(null);
    await loadAll();
  };

  const openProcCreate = () => {
    setEditingProc(null);
    setProcForm({ name: '', code: '', description: '', default_min_coverage: 1, color: '#2563EB' });
    setProcModal(true);
  };

  const openProcEdit = (pr) => {
    setEditingProc(pr);
    setProcForm({
      name: pr.name,
      code: pr.code,
      description: pr.description || '',
      default_min_coverage: pr.default_min_coverage || 1,
      color: pr.color || '#2563EB',
    });
    setProcModal(true);
  };

  const saveProc = async (e) => {
    e.preventDefault();
    try {
      if (editingProc) {
        await api.updateProcess(editingProc.id, procForm);
      } else {
        await api.createProcess(procForm);
      }
      setProcModal(false);
      await loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const deleteProc = async (pr) => {
    if (!window.confirm(`Delete process "${pr.name}"?`)) return;
    await api.deleteProcess(pr.id);
    await loadAll();
  };

  return (
    <div className="space-y-5">
      {/* Summary Banner */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Total Brands</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{brands.length}</div>
          <div className="text-xs text-slate-500 mt-1">Active managed accounts</div>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Single-Resource Brands</div>
          <div className="text-2xl font-bold text-indigo-600 mt-1">
            {singleCount} <span className="text-sm font-medium text-slate-500">({singlePct}%)</span>
          </div>
          <div className="text-xs text-slate-500 mt-1">1 dedicated specialist handling all processes</div>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Multi-Resource Brands</div>
          <div className="text-2xl font-bold text-violet-600 mt-1">
            {multiCount} <span className="text-sm font-medium text-slate-500">({100 - singlePct}%)</span>
          </div>
          <div className="text-xs text-slate-500 mt-1">Shared across 2–3 specialists with staggered offs</div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-3 rounded-xl border border-slate-200">
        <div className="flex gap-2">
          <button
            onClick={() => setTab('brands')}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition ${
              tab === 'brands' ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Briefcase className="w-4 h-4" />
            Brands ({brands.length})
          </button>
          <button
            onClick={() => setTab('processes')}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition ${
              tab === 'processes' ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Workflow className="w-4 h-4" />
            Processes ({processes.length})
          </button>
        </div>
        <button
          onClick={tab === 'brands' ? openBrandCreate : openProcCreate}
          className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg"
        >
          <Plus className="w-4 h-4" />
          {tab === 'brands' ? 'Add Brand' : 'Add Process'}
        </button>
      </div>

      {loading ? (
        <div className="p-8 text-center text-slate-500 bg-white rounded-xl border border-slate-200">Loading...</div>
      ) : tab === 'brands' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {brands.map((b) => (
            <div key={b.id} className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs flex flex-col justify-between">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-semibold text-slate-900 text-base">{b.name}</h3>
                    <div className="text-xs text-slate-500 mt-0.5">{b.pod_name}</div>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                      b.employee_count <= 1
                        ? 'bg-blue-50 text-blue-700 border-blue-200'
                        : 'bg-violet-50 text-violet-700 border-violet-200'
                    }`}
                  >
                    {b.employee_count <= 1 ? 'Single-Resource' : `Multi-Resource (${b.employee_count})`}
                  </span>
                </div>

                <div className="mt-4">
                  <div className="text-xs font-medium text-slate-500 mb-1.5">Processes & Min Coverage</div>
                  <div className="flex flex-wrap gap-1.5">
                    {b.process_details?.map((pd) => (
                      <span
                        key={pd.process_id}
                        className="px-2 py-0.5 text-xs rounded bg-slate-100 text-slate-700 border border-slate-200"
                      >
                        {pd.code} (min {pd.min_coverage})
                      </span>
                    ))}
                  </div>
                </div>

                <div className="mt-4">
                  <div className="text-xs font-medium text-slate-500 mb-1.5">Assigned Employees</div>
                  {b.assigned_employees?.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {b.assigned_employees.map((e) => (
                        <span
                          key={e.id}
                          className="px-2 py-0.5 text-xs rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200"
                        >
                          {e.full_name}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-xs text-rose-600 font-medium">No dedicated employee assigned</span>
                  )}
                </div>
              </div>

              <div className="mt-5 pt-3 border-t border-slate-100 flex items-center justify-between">
                <button
                  onClick={() => openAssignModal(b)}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-600 hover:text-indigo-800"
                >
                  <Users className="w-3.5 h-3.5" />
                  Assign Staff
                </button>
                <div className="flex items-center gap-1">
                  <button
                    onClick={() => openBrandEdit(b)}
                    className="p-1.5 text-slate-500 hover:text-blue-600 hover:bg-blue-50 rounded-lg"
                  >
                    <Edit2 className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => deleteBrand(b)}
                    className="p-1.5 text-slate-500 hover:text-rose-600 hover:bg-rose-50 rounded-lg"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-xs">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-600 uppercase">
                <th className="py-3 px-4">Code</th>
                <th className="py-3 px-4">Process Name</th>
                <th className="py-3 px-4">Description</th>
                <th className="py-3 px-4">Brands Using</th>
                <th className="py-3 px-4">Certified Staff</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {processes.map((pr) => (
                <tr key={pr.id} className="hover:bg-slate-50/70">
                  <td className="py-3 px-4">
                    <span className="px-2.5 py-1 rounded-md text-xs font-bold bg-slate-900 text-white">{pr.code}</span>
                  </td>
                  <td className="py-3 px-4 font-semibold text-slate-900">{pr.name}</td>
                  <td className="py-3 px-4 text-slate-600 text-xs max-w-md">{pr.description}</td>
                  <td className="py-3 px-4 font-medium text-slate-700">{pr.brand_count}</td>
                  <td className="py-3 px-4 font-medium text-slate-700">{pr.employee_count}</td>
                  <td className="py-3 px-4 text-right">
                    <button
                      onClick={() => openProcEdit(pr)}
                      className="p-1.5 text-slate-500 hover:text-blue-600 hover:bg-blue-50 rounded-lg"
                    >
                      <Edit2 className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => deleteProc(pr)}
                      className="p-1.5 text-slate-500 hover:text-rose-600 hover:bg-rose-50 rounded-lg"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Brand Add/Edit Modal */}
      <Modal
        isOpen={brandModal}
        onClose={() => setBrandModal(false)}
        title={editingBrand ? `Edit Brand: ${editingBrand.name}` : 'Add New Brand'}
      >
        <form onSubmit={saveBrand} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Brand Name *</label>
              <input
                required
                value={brandForm.name}
                onChange={(e) => setBrandForm({ ...brandForm, name: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Operational Pod</label>
              <select
                value={brandForm.pod_id}
                onChange={(e) => setBrandForm({ ...brandForm, pod_id: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                <option value="">Select Pod</option>
                {pods.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-2">Required Processes & Minimum Daily Coverage</label>
            <div className="space-y-2">
              {processes.map((pr) => {
                const selected = brandForm.processes.find((x) => x.process_id === pr.id);
                return (
                  <div key={pr.id} className="flex items-center justify-between p-2.5 border border-slate-200 rounded-lg">
                    <label className="flex items-center gap-2 text-sm text-slate-800 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={!!selected}
                        onChange={() => toggleBrandProc(pr.id)}
                      />
                      <span className="font-medium">{pr.name}</span>
                      <span className="text-xs text-slate-500">({pr.code})</span>
                    </label>
                    {selected && (
                      <div className="flex items-center gap-2 text-xs">
                        <span className="text-slate-500">Min Staff:</span>
                        <input
                          type="number"
                          min="1"
                          max="20"
                          value={selected.min_coverage}
                          onChange={(e) => setProcCoverage(pr.id, e.target.value)}
                          className="w-16 px-2 py-1 border border-slate-300 rounded"
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
            <button type="button" onClick={() => setBrandModal(false)} className="px-4 py-2 text-sm bg-slate-100 rounded-lg">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 text-sm bg-indigo-600 text-white rounded-lg hover:bg-indigo-700">
              Save Brand
            </button>
          </div>
        </form>
      </Modal>

      {/* Assign Employees to Brand Modal */}
      <Modal
        isOpen={!!assignModal}
        onClose={() => setAssignModal(null)}
        title={assignModal ? `Assign Employees to ${assignModal.name}` : ''}
        subtitle="Select dedicated or shared employees for this brand"
      >
        {assignModal && (
          <div className="space-y-4">
            <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 border border-slate-200 rounded-lg">
              {employees.map((emp) => {
                const checked = selectedEmpIds.includes(emp.id);
                return (
                  <label key={emp.id} className="flex items-center justify-between p-2.5 hover:bg-slate-50 cursor-pointer text-sm">
                    <div className="flex items-center gap-2.5">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setSelectedEmpIds((prev) =>
                            prev.includes(emp.id) ? prev.filter((x) => x !== emp.id) : [...prev, emp.id]
                          )
                        }
                      />
                      <div>
                        <div className="font-medium text-slate-900">{emp.full_name}</div>
                        <div className="text-xs text-slate-500">
                          {emp.employee_id} • {emp.pod_name}
                        </div>
                      </div>
                    </div>
                    <span className="text-xs text-slate-500">
                      {(emp.brand_names || []).length} brand(s)
                    </span>
                  </label>
                );
              })}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button onClick={() => setAssignModal(null)} className="px-4 py-2 text-sm bg-slate-100 rounded-lg">
                Cancel
              </button>
              <button onClick={saveAssignments} className="px-4 py-2 text-sm bg-indigo-600 text-white rounded-lg">
                Save Assignments ({selectedEmpIds.length})
              </button>
            </div>
          </div>
        )}
      </Modal>

      {/* Process Modal */}
      <Modal
        isOpen={procModal}
        onClose={() => setProcModal(false)}
        title={editingProc ? `Edit Process: ${editingProc.name}` : 'Add New Process'}
      >
        <form onSubmit={saveProc} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Process Name *</label>
              <input
                required
                value={procForm.name}
                onChange={(e) => setProcForm({ ...procForm, name: e.target.value })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Code (e.g. CS, ACC) *</label>
              <input
                required
                value={procForm.code}
                onChange={(e) => setProcForm({ ...procForm, code: e.target.value.toUpperCase() })}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Description</label>
            <textarea
              rows={2}
              value={procForm.description}
              onChange={(e) => setProcForm({ ...procForm, description: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
            <button type="button" onClick={() => setProcModal(false)} className="px-4 py-2 text-sm bg-slate-100 rounded-lg">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 text-sm bg-indigo-600 text-white rounded-lg">
              Save Process
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
