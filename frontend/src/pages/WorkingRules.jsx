import React, { useEffect, useState } from 'react';
import { Save, Plus, Trash2, CheckCircle2 } from 'lucide-react';
import { api } from '../api/client';

const SCHEDULE_OPTIONS = [
  { value: '365_DAYS', label: '365-Day Operations (Incl. Sundays & Holidays)' },
  { value: 'DAILY_EXCEPT_HOLIDAYS', label: 'Daily Operations Except Public Holidays' },
  { value: 'MON_SAT_EXCEPT_HOLIDAYS', label: 'Mon–Sat (Sundays & Public Holidays Off)' },
  { value: 'MON_FRI_EXCEPT_HOLIDAYS', label: 'Mon–Fri (Weekends & Public Holidays Off)' },
  { value: 'CUSTOM', label: 'Custom Working Days' },
];

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export default function WorkingRules() {
  const [items, setItems] = useState([]);
  const [selectedBrandId, setSelectedBrandId] = useState('');
  const [draft, setDraft] = useState(null);
  const [minCovMap, setMinCovMap] = useState({});
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');

  const loadRules = async (keepSelected = true) => {
    const data = await api.getRules();
    setItems(data);
    if (data.length > 0) {
      const target = keepSelected && selectedBrandId
        ? data.find((x) => x.brand_id === selectedBrandId) || data[0]
        : data[0];
      selectBrand(target);
    }
  };

  const selectBrand = (item) => {
    setSelectedBrandId(item.brand_id);
    setDraft({
      schedule_type: item.rule?.schedule_type || 'MON_SAT_EXCEPT_HOLIDAYS',
      working_days: item.rule?.working_days || [0, 1, 2, 3, 4, 5],
      observe_public_holidays: item.rule?.observe_public_holidays ?? true,
      allow_staggered_offs: item.rule?.allow_staggered_offs ?? true,
      process_overrides: item.rule?.process_overrides || [],
    });
    const cov = {};
    (item.processes || []).forEach((p) => {
      cov[p.process_id] = p.min_coverage || 1;
    });
    setMinCovMap(cov);
    setSavedMsg('');
  };

  useEffect(() => {
    loadRules(false);
  }, []);

  const currentItem = items.find((x) => x.brand_id === selectedBrandId);

  const toggleDay = (dayIdx) => {
    setDraft((prev) => {
      const has = prev.working_days.includes(dayIdx);
      const next = has ? prev.working_days.filter((d) => d !== dayIdx) : [...prev.working_days, dayIdx].sort();
      return { ...prev, working_days: next.length ? next : [0] };
    });
  };

  const addOverride = (proc) => {
    setDraft((prev) => {
      if (prev.process_overrides.some((o) => o.process_id === proc.process_id)) return prev;
      return {
        ...prev,
        process_overrides: [
          ...prev.process_overrides,
          {
            process_id: proc.process_id,
            schedule_type: '365_DAYS',
            observe_public_holidays: false,
            min_coverage: minCovMap[proc.process_id] || 1,
          },
        ],
      };
    });
  };

  const updateOverride = (procId, patch) => {
    setDraft((prev) => ({
      ...prev,
      process_overrides: prev.process_overrides.map((o) =>
        o.process_id === procId ? { ...o, ...patch } : o
      ),
    }));
  };

  const removeOverride = (procId) => {
    setDraft((prev) => ({
      ...prev,
      process_overrides: prev.process_overrides.filter((o) => o.process_id !== procId),
    }));
  };

  const handleSave = async () => {
    if (!currentItem || !draft) return;
    setSaving(true);
    setSavedMsg('');
    try {
      await api.updateRule(currentItem.brand_id, {
        ...draft,
        process_min_coverage: minCovMap,
      });
      await loadRules(true);
      setSavedMsg('Operating rules saved and synced to roster validation.');
    } catch (err) {
      alert(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Brand Selector List */}
      <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="p-4 border-b border-slate-200 bg-slate-50">
          <h2 className="text-sm font-semibold text-slate-900">Brand Operating Calendars</h2>
          <p className="text-xs text-slate-500 mt-0.5">Select a brand to configure schedule rules & process overrides</p>
        </div>
        <div className="divide-y divide-slate-100 max-h-[650px] overflow-y-auto">
          {items.map((item) => {
            const active = item.brand_id === selectedBrandId;
            const ovCount = item.rule?.process_overrides?.length || 0;
            return (
              <button
                key={item.brand_id}
                onClick={() => selectBrand(item)}
                className={`w-full text-left px-4 py-3 transition flex items-center justify-between ${
                  active ? 'bg-indigo-50 border-l-4 border-indigo-600' : 'hover:bg-slate-50'
                }`}
              >
                <div>
                  <div className="text-sm font-semibold text-slate-900">{item.brand_name}</div>
                  <div className="text-xs text-slate-500 mt-0.5">
                    {item.rule?.schedule_type?.replace(/_/g, ' ')}
                  </div>
                </div>
                {ovCount > 0 && (
                  <span className="px-2 py-0.5 text-[11px] font-medium bg-violet-100 text-violet-700 rounded-full">
                    {ovCount} override{ovCount > 1 ? 's' : ''}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Rule Editor */}
      <div className="lg:col-span-8">
        {currentItem && draft ? (
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-xs space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-200">
              <div>
                <h3 className="text-lg font-semibold text-slate-900">{currentItem.brand_name} — Working Rules</h3>
                <p className="text-xs text-slate-500">
                  Configure default brand calendar, process-level exceptions, staggered weekly offs, and minimum staffing
                </p>
              </div>
              <button
                onClick={handleSave}
                disabled={saving}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg disabled:opacity-50"
              >
                <Save className="w-4 h-4" />
                {saving ? 'Saving...' : 'Save Rules'}
              </button>
            </div>

            {savedMsg && (
              <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-lg text-xs flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                {savedMsg}
              </div>
            )}

            {/* Default Schedule */}
            <div className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase text-slate-500 mb-1.5">
                  Default Brand Operating Schedule
                </label>
                <select
                  value={draft.schedule_type}
                  onChange={(e) => {
                    const st = e.target.value;
                    setDraft({
                      ...draft,
                      schedule_type: st,
                      observe_public_holidays: st !== '365_DAYS',
                    });
                  }}
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
                >
                  {SCHEDULE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </div>

              {draft.schedule_type === 'CUSTOM' && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1.5">Custom Operating Weekdays</label>
                  <div className="flex flex-wrap gap-2">
                    {WEEKDAYS.map((day, idx) => {
                      const active = draft.working_days.includes(idx);
                      return (
                        <button
                          key={day}
                          type="button"
                          onClick={() => toggleDay(idx)}
                          className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                            active
                              ? 'bg-indigo-600 text-white border-indigo-600'
                              : 'bg-white text-slate-700 border-slate-300'
                          }`}
                        >
                          {day}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              <div className="flex flex-wrap gap-6 pt-1">
                <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={draft.observe_public_holidays}
                    onChange={(e) => setDraft({ ...draft, observe_public_holidays: e.target.checked })}
                  />
                  Observe Public Holidays (closed on holidays)
                </label>
                <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={draft.allow_staggered_offs}
                    onChange={(e) => setDraft({ ...draft, allow_staggered_offs: e.target.checked })}
                  />
                  Allow staggered weekly-off patterns across employees
                </label>
              </div>
            </div>

            {/* Process Min Coverage & Overrides */}
            <div className="pt-4 border-t border-slate-200 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h4 className="text-sm font-semibold text-slate-900">Process Coverage & Schedule Overrides</h4>
                  <p className="text-xs text-slate-500">
                    Set minimum required daily staff and optional process-specific operating calendars
                  </p>
                </div>
              </div>

              <div className="space-y-3">
                {(currentItem.processes || []).map((proc) => {
                  const ov = draft.process_overrides.find((o) => o.process_id === proc.process_id);
                  return (
                    <div key={proc.process_id} className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <span className="px-2 py-0.5 text-xs font-bold bg-slate-900 text-white rounded mr-2">
                            {proc.code}
                          </span>
                          <span className="font-semibold text-sm text-slate-900">{proc.name}</span>
                        </div>

                        <div className="flex items-center gap-3">
                          <label className="flex items-center gap-1.5 text-xs text-slate-600">
                            Min Coverage:
                            <input
                              type="number"
                              min="1"
                              max="20"
                              value={minCovMap[proc.process_id] || 1}
                              onChange={(e) =>
                                setMinCovMap({ ...minCovMap, [proc.process_id]: Math.max(1, Number(e.target.value) || 1) })
                              }
                              className="w-16 px-2 py-1 border border-slate-300 rounded bg-white text-slate-900"
                            />
                          </label>

                          {!ov ? (
                            <button
                              type="button"
                              onClick={() => addOverride(proc)}
                              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium bg-white border border-slate-300 rounded-lg hover:bg-slate-100"
                            >
                              <Plus className="w-3.5 h-3.5" />
                              Custom Schedule
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => removeOverride(proc.process_id)}
                              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-rose-600 bg-rose-50 border border-rose-200 rounded-lg hover:bg-rose-100"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                              Use Brand Default
                            </button>
                          )}
                        </div>
                      </div>

                      {ov && (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-slate-200">
                          <div>
                            <label className="block text-[11px] font-medium text-slate-600 mb-1">
                              Override Schedule for {proc.code}
                            </label>
                            <select
                              value={ov.schedule_type}
                              onChange={(e) =>
                                updateOverride(proc.process_id, {
                                  schedule_type: e.target.value,
                                  observe_public_holidays: e.target.value !== '365_DAYS',
                                })
                              }
                              className="w-full px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
                            >
                              {SCHEDULE_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>{opt.label}</option>
                              ))}
                            </select>
                          </div>
                          <div className="flex items-end pb-1">
                            <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                              <input
                                type="checkbox"
                                checked={ov.observe_public_holidays ?? ov.schedule_type !== '365_DAYS'}
                                onChange={(e) =>
                                  updateOverride(proc.process_id, { observe_public_holidays: e.target.checked })
                                }
                              />
                              Observe Public Holidays for {proc.code}
                            </label>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        ) : (
          <div className="p-8 bg-white rounded-xl border border-slate-200 text-center text-slate-500">
            Loading brand rules...
          </div>
        )}
      </div>
    </div>
  );
}
