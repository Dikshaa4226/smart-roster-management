import React, { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Play,
  ShieldCheck,
  CheckCircle2,
  Download,
  Printer,
  AlertTriangle,
  AlertCircle,
  Zap,
  UserPlus,
  Search,
  Edit3,
  Sparkles,
  X,
  CalendarOff,
} from 'lucide-react';
import { api } from '../api/client';
import StatusBadge from '../components/StatusBadge';
import Modal from '../components/Modal';

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

const CELL_STYLES = {
  Working: 'bg-emerald-50 text-emerald-800 border-emerald-200 hover:bg-emerald-100',
  'Weekly Off': 'bg-slate-100 text-slate-600 border-slate-200 hover:bg-slate-200',
  Leave: 'bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100',
  'Comp-Off': 'bg-amber-50 text-amber-700 border-amber-200 hover:bg-amber-100',
  Holiday: 'bg-sky-50 text-sky-700 border-sky-200 hover:bg-sky-100',
  Unassigned: 'bg-yellow-50 text-yellow-700 border-yellow-200',
};

const SHORT_CODE = {
  Working: 'W',
  'Weekly Off': 'WO',
  Leave: 'LV',
  'Comp-Off': 'CO',
  Holiday: 'HL',
  Unassigned: 'UA',
};

export default function MonthlyRoster({ onRefreshGlobal }) {
  const [searchParams] = useSearchParams();
  const [month, setMonth] = useState(() => {
    const saved = Number(localStorage.getItem('smart_roster_month'));
    return saved >= 1 && saved <= 12 ? saved : 12;
  });
  const [year, setYear] = useState(() => {
    const saved = Number(localStorage.getItem('smart_roster_year'));
    return saved >= 2020 && saved <= 2100 ? saved : 2026;
  });
  const [autoBackups, setAutoBackups] = useState(false);

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [validating, setValidating] = useState(false);
  const [actionMsg, setActionMsg] = useState('');
  const [actionErr, setActionErr] = useState('');

  // Views: company | pod | brand | process | employee
  const [view, setView] = useState(searchParams.get('view') || 'company');
  const [selectedPodId, setSelectedPodId] = useState(searchParams.get('podId') || '');
  const [selectedBrandId, setSelectedBrandId] = useState('');
  const [selectedProcessId, setSelectedProcessId] = useState('');
  const [selectedEmpId, setSelectedEmpId] = useState('');
  const [searchTerm, setSearchTerm] = useState('');
  const [conflictTab, setConflictTab] = useState('mandatory');

  // Edit Cell Modal
  const [editCell, setEditCell] = useState(null);
  const [editStatus, setEditStatus] = useState('Working');
  const [editAssignments, setEditAssignments] = useState([]);
  const [editNotes, setEditNotes] = useState('');
  const [savingCell, setSavingCell] = useState(false);

  // Backup Reassign Modal
  const [reassignConflict, setReassignConflict] = useState(null);
  const [backupCandidates, setBackupCandidates] = useState([]);
  const [loadingBackups, setLoadingBackups] = useState(false);

  // Bulk Resolve Eligible Conflicts
  const [bulkResolving, setBulkResolving] = useState(false);
  const [bulkResult, setBulkResult] = useState(null);

  // Manual Weekly-Off Correction Modal
  const [weeklyOffConflict, setWeeklyOffConflict] = useState(null);
  const [weeklyOffData, setWeeklyOffData] = useState(null);
  const [loadingWeeklyOff, setLoadingWeeklyOff] = useState(false);
  const [selectedOffDate, setSelectedOffDate] = useState('');
  const [replacementMap, setReplacementMap] = useState({});
  const [applyingWeeklyOff, setApplyingWeeklyOff] = useState(false);

  // Published Roster Regeneration Confirmation Modal
  const [confirmRegenOpen, setConfirmRegenOpen] = useState(false);
  const [preserveManualOnRegen, setPreserveManualOnRegen] = useState(true);
  const [regenPreservedCount, setRegenPreservedCount] = useState(0);

  const loadRoster = async (m = month, y = year) => {
    setLoading(true);
    setActionErr('');
    try {
      const res = await api.getRosterByMonth(m, y);
      setData(res);
      if (!selectedPodId && res.pods?.length) setSelectedPodId(res.pods[0].id);
      if (!selectedBrandId && res.brands?.length) setSelectedBrandId(res.brands[0].id);
      if (!selectedProcessId && res.processes?.length) setSelectedProcessId(res.processes[0].id);
      if (!selectedEmpId && res.employees?.length) setSelectedEmpId(res.employees[0].id);
      if (onRefreshGlobal) onRefreshGlobal(res.roster?.summary?.mandatory_conflicts || 0);
    } catch (err) {
      if (err.status === 404) {
        setData(null);
      } else {
        setActionErr(err.message);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    localStorage.setItem('smart_roster_month', String(month));
    localStorage.setItem('smart_roster_year', String(year));
    setBulkResult(null);
    loadRoster(month, year);
  }, [month, year]);

  const executeGenerate = async ({ confirmOverwrite = false, preserveManualEdits = true } = {}) => {
    setGenerating(true);
    setActionMsg('');
    setActionErr('');
    setBulkResult(null);
    try {
      const res = await api.generateRoster(month, year, autoBackups, {
        confirmOverwrite,
        preserveManualEdits,
      });
      setConfirmRegenOpen(false);
      await loadRoster(month, year);
      const preservedNote =
        res.preserved_edits_count > 0
          ? ` Preserved ${res.preserved_edits_count} manually resolved/backup entry(ies).`
          : '';
      setActionMsg(
        `Generated ${MONTHS[month - 1]} ${year} roster (${res.summary.coverage_percentage}% coverage, ${res.mandatory_conflicts} mandatory conflicts).${preservedNote}`
      );
    } catch (err) {
      if (err.status === 409 && err.data?.requires_confirmation) {
        setRegenPreservedCount(err.data.preserved_edits_count || 0);
        setPreserveManualOnRegen(true);
        setConfirmRegenOpen(true);
      } else {
        setActionErr(err.message);
      }
    } finally {
      setGenerating(false);
    }
  };

  const handleGenerate = async () => {
    if (data?.roster?.status === 'Published') {
      setRegenPreservedCount(data.roster.preserved_edits_count || 0);
      setPreserveManualOnRegen(true);
      setConfirmRegenOpen(true);
      return;
    }
    await executeGenerate({ confirmOverwrite: false, preserveManualEdits: true });
  };

  const handleValidate = async () => {
    if (!data?.roster?.id) return;
    setValidating(true);
    setActionMsg('');
    setActionErr('');
    setBulkResult(null);
    try {
      const res = await api.validateRoster(data.roster.id);
      await loadRoster(month, year);
      setActionMsg(
        `Validation complete: ${res.mandatory_conflicts} mandatory conflict(s), ${res.preference_warnings} preference warning(s).`
      );
    } catch (err) {
      setActionErr(err.message);
    } finally {
      setValidating(false);
    }
  };

  const handleStatusChange = async (newStatus) => {
    if (!data?.roster?.id) return;
    setActionErr('');
    setActionMsg('');
    try {
      await api.updateRosterStatus(data.roster.id, newStatus);
      await loadRoster(month, year);
      setActionMsg(`Roster marked as ${newStatus}.`);
    } catch (err) {
      setActionErr(err.message);
    }
  };

  const handleDemoUrbanCart = async () => {
    setActionErr('');
    setActionMsg('');
    setBulkResult(null);
    try {
      const targetDate = `${year}-${String(month).padStart(2, '0')}-16`;
      const res = await api.demoUrbanCartLeave(month, year, targetDate);
      await loadRoster(month, year);
      setConflictTab('mandatory');
      setActionMsg(
        `${res.message} Detected ${res.affected_conflicts.length} UrbanCart process coverage gap(s) on ${res.date}. Scroll to Conflicts below to reassign a backup!`
      );
    } catch (err) {
      setActionErr(err.message);
    }
  };

  // Indexed lookups
  const { dates, entryMap, brandsMap, procsMap, podsMap, conflictByEmpDate } = useMemo(() => {
    if (!data) {
      return { dates: [], entryMap: {}, brandsMap: {}, procsMap: {}, podsMap: {}, conflictByEmpDate: {} };
    }
    const dtSet = new Set(data.entries.map((e) => e.date));
    const sortedDates = Array.from(dtSet).sort();
    const eMap = {};
    data.entries.forEach((e) => {
      eMap[`${e.employee_id}_${e.date}`] = e;
    });
    const bMap = Object.fromEntries(data.brands.map((b) => [b.id, b]));
    const prMap = Object.fromEntries(data.processes.map((p) => [p.id, p]));
    const pMap = Object.fromEntries(data.pods.map((p) => [p.id, p]));
    const cMap = {};
    data.conflicts.forEach((c) => {
      if (c.employee_id) {
        const k = `${c.employee_id}_${c.date}`;
        if (!cMap[k] || c.severity === 'mandatory') cMap[k] = c;
      }
    });
    return {
      dates: sortedDates,
      entryMap: eMap,
      brandsMap: bMap,
      procsMap: prMap,
      podsMap: pMap,
      conflictByEmpDate: cMap,
    };
  }, [data]);

  const openCellEditor = (emp, dt) => {
    const entry = entryMap[`${emp.id}_${dt}`];
    if (!entry) return;
    setEditCell({ emp, date: dt, entry });
    setEditStatus(entry.status);
    setEditAssignments(entry.assignments || []);
    setEditNotes(entry.notes || '');
  };

  const saveCellEdit = async (e) => {
    e.preventDefault();
    if (!editCell || !data?.roster?.id) return;
    setSavingCell(true);
    setActionErr('');
    try {
      const res = await api.editRosterEntry(data.roster.id, {
        employee_id: editCell.emp.id,
        date: editCell.date,
        status: editStatus,
        assignments: editStatus === 'Working' ? editAssignments : [],
        notes: editNotes,
      });
      setEditCell(null);
      setBulkResult(null);
      await loadRoster(month, year);
      setActionMsg(
        `Updated ${editCell.emp.full_name} on ${editCell.date}. Auto-validation: ${res.validation.mandatory_conflicts} mandatory conflict(s).`
      );
    } catch (err) {
      setActionErr(err.message);
    } finally {
      setSavingCell(false);
    }
  };

  const openReassignModal = async (conflict) => {
    setReassignConflict(conflict);
    setLoadingBackups(true);
    try {
      const candidates = await api.getBackupSuggestions(
        data.roster.id,
        conflict.date,
        conflict.brand_id,
        conflict.process_id
      );
      setBackupCandidates(candidates);
    } catch (err) {
      setBackupCandidates(conflict.suggested_backups || []);
    } finally {
      setLoadingBackups(false);
    }
  };

  const assignBackupEmployee = async (candidate, assignAllBrandProcesses = false) => {
    if (!reassignConflict || !data?.roster?.id) return;
    try {
      const brand = brandsMap[reassignConflict.brand_id];
      const procIds = assignAllBrandProcesses && brand
        ? (brand.processes || []).map((p) => p.process_id)
        : [reassignConflict.process_id];
      const res = await api.reassignBackup(data.roster.id, {
        employee_id: candidate.employee_id,
        date: reassignConflict.date,
        brand_id: reassignConflict.brand_id,
        process_ids: procIds,
      });
      setReassignConflict(null);
      setBulkResult(null);
      await loadRoster(month, year);
      setActionMsg(
        `Assigned ${candidate.employee_name} to cover ${reassignConflict.brand_name} on ${reassignConflict.date}. Mandatory conflicts remaining: ${res.validation.mandatory_conflicts}. Updated coverage: ${res.validation.summary.coverage_percentage}%.`
      );
    } catch (err) {
      alert(err.message);
    }
  };

  const openWeeklyOffModal = async (conflict) => {
    if (!data?.roster?.id || !conflict.employee_id) return;
    setWeeklyOffConflict(conflict);
    setWeeklyOffData(null);
    setSelectedOffDate('');
    setReplacementMap({});
    setLoadingWeeklyOff(true);
    try {
      const res = await api.getWeeklyOffOptions(data.roster.id, conflict.employee_id, conflict.date);
      setWeeklyOffData(res);
      const best = res.options?.[0];
      if (best) {
        setSelectedOffDate(best.date);
        const initialRep = {};
        (best.coverage_impacts || []).forEach((imp) => {
          if (imp.needs_backup && imp.available_backups?.length > 0) {
            initialRep[`${imp.brand_id}_${imp.process_id}`] = imp.available_backups[0].employee_id;
          }
        });
        setReplacementMap(initialRep);
      }
    } catch (err) {
      alert(err.message);
      setWeeklyOffConflict(null);
    } finally {
      setLoadingWeeklyOff(false);
    }
  };

  const handleSelectOffDate = (opt) => {
    setSelectedOffDate(opt.date);
    const nextRep = {};
    (opt.coverage_impacts || []).forEach((imp) => {
      if (imp.needs_backup && imp.available_backups?.length > 0) {
        nextRep[`${imp.brand_id}_${imp.process_id}`] = imp.available_backups[0].employee_id;
      }
    });
    setReplacementMap(nextRep);
  };

  const handleApplyWeeklyOff = async () => {
    if (!weeklyOffConflict || !selectedOffDate || !data?.roster?.id) return;
    setApplyingWeeklyOff(true);
    setActionErr('');
    try {
      const chosenOpt = (weeklyOffData?.options || []).find((o) => o.date === selectedOffDate);
      const backupAssignments = [];
      (chosenOpt?.coverage_impacts || []).forEach((imp) => {
        if (imp.needs_backup) {
          const repEmpId = replacementMap[`${imp.brand_id}_${imp.process_id}`];
          if (repEmpId) {
            backupAssignments.push({
              brand_id: imp.brand_id,
              process_id: imp.process_id,
              backup_employee_id: repEmpId,
            });
          }
        }
      });

      const res = await api.fixWeeklyOff(data.roster.id, {
        employee_id: weeklyOffConflict.employee_id,
        target_date: selectedOffDate,
        backup_assignments: backupAssignments,
      });
      const empName = weeklyOffConflict.employee_name;
      setWeeklyOffConflict(null);
      setBulkResult(null);
      await loadRoster(month, year);
      setActionMsg(
        `Assigned Weekly Off to ${empName} on ${selectedOffDate}${
          res.assigned_backups?.length ? ` with backup(s): ${res.assigned_backups.join(', ')}` : ''
        }. Mandatory conflicts remaining: ${res.validation.mandatory_conflicts}.`
      );
    } catch (err) {
      setActionErr(err.message);
    } finally {
      setApplyingWeeklyOff(false);
    }
  };

  const handleBulkResolve = async () => {
    if (!data?.roster?.id) return;
    setBulkResolving(true);
    setActionErr('');
    setActionMsg('');
    try {
      const res = await api.bulkResolveConflicts(data.roster.id);
      setBulkResult(res);
      await loadRoster(month, year);
      setActionMsg(
        `Bulk resolve finished: ${res.summary.resolved} resolved, ${res.summary.skipped} skipped, ${res.summary.still_unresolved} unresolved (Total remaining mandatory conflicts: ${res.summary.remaining_mandatory_conflicts}).`
      );
    } catch (err) {
      setActionErr(err.message);
    } finally {
      setBulkResolving(false);
    }
  };

  const filteredEmployees = useMemo(() => {
    if (!data) return [];
    let list = data.employees;
    if (view === 'pod' && selectedPodId) {
      list = list.filter((e) => e.pod_id === selectedPodId);
    } else if (view === 'brand' && selectedBrandId) {
      list = list.filter((e) => (e.assigned_brands || []).includes(selectedBrandId));
    } else if (view === 'process' && selectedProcessId) {
      list = list.filter((e) => (e.assigned_processes || []).includes(selectedProcessId));
    } else if (view === 'employee' && selectedEmpId) {
      list = list.filter((e) => e.id === selectedEmpId);
    }
    if (searchTerm.trim()) {
      const q = searchTerm.toLowerCase();
      list = list.filter(
        (e) =>
          e.full_name.toLowerCase().includes(q) ||
          e.employee_id.toLowerCase().includes(q)
      );
    }
    return list;
  }, [data, view, selectedPodId, selectedBrandId, selectedProcessId, selectedEmpId, searchTerm]);

  const mandatoryConflicts = useMemo(
    () => (data?.conflicts || []).filter((c) => c.severity === 'mandatory'),
    [data]
  );
  const warningConflicts = useMemo(
    () => (data?.conflicts || []).filter((c) => c.severity === 'warning'),
    [data]
  );

  return (
    <div className="space-y-5">
      {/* Control Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs space-y-4 no-print">
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={month}
              onChange={(e) => setMonth(Number(e.target.value))}
              className="px-3 py-2 text-sm font-medium border border-slate-300 rounded-lg bg-white"
            >
              {MONTHS.map((m, idx) => (
                <option key={m} value={idx + 1}>{m}</option>
              ))}
            </select>
            <select
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="px-3 py-2 text-sm font-medium border border-slate-300 rounded-lg bg-white"
            >
              {[2025, 2026, 2027].map((y) => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>

            <label className="flex items-center gap-2 text-xs text-slate-600 cursor-pointer bg-slate-50 px-3 py-2 rounded-lg border border-slate-200">
              <input
                type="checkbox"
                checked={autoBackups}
                onChange={(e) => setAutoBackups(e.target.checked)}
              />
              Auto-assign Pod Backups on Weekly Offs
            </label>

            <button
              onClick={handleGenerate}
              disabled={generating}
              className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg disabled:opacity-50"
            >
              <Play className="w-4 h-4" />
              {generating ? 'Generating...' : data ? 'Regenerate Roster' : 'Generate Monthly Roster'}
            </button>

            <button
              onClick={handleDemoUrbanCart}
              title="Demonstrates Section 12: marks UrbanCart's dedicated employee on Approved Leave on the 16th and detects affected processes"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-amber-50 text-amber-800 border border-amber-300 hover:bg-amber-100 text-xs font-semibold rounded-lg"
            >
              <Zap className="w-4 h-4 text-amber-600" />
              Demo: UrbanCart Leave Impact
            </button>
          </div>

          {data?.roster && (
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={handleValidate}
                disabled={validating}
                className="inline-flex items-center gap-1.5 px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold rounded-lg"
              >
                <ShieldCheck className="w-4 h-4 text-indigo-600" />
                {validating ? 'Validating...' : 'Validate Roster'}
              </button>
              <button
                onClick={() => handleStatusChange('Published')}
                disabled={data.roster.status === 'Published'}
                className="inline-flex items-center gap-1.5 px-3 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold rounded-lg disabled:opacity-60 disabled:cursor-default"
              >
                <CheckCircle2 className="w-4 h-4" />
                {data.roster.status === 'Published' ? 'Published' : 'Publish Roster'}
              </button>
              <a
                href={api.getExportUrl(data.roster.id, 'csv')}
                className="inline-flex items-center gap-1 px-3 py-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-medium rounded-lg"
              >
                <Download className="w-3.5 h-3.5" />
                CSV
              </a>
              <a
                href={api.getExportUrl(data.roster.id, 'xlsx')}
                className="inline-flex items-center gap-1 px-3 py-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-medium rounded-lg"
              >
                <Download className="w-3.5 h-3.5" />
                Excel
              </a>
              <button
                onClick={() => window.print()}
                className="inline-flex items-center gap-1 px-3 py-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-medium rounded-lg"
              >
                <Printer className="w-3.5 h-3.5" />
                Print
              </button>
            </div>
          )}
        </div>

        {actionMsg && (
          <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-lg text-xs font-medium">
            {actionMsg}
          </div>
        )}
        {actionErr && (
          <div className="p-3 bg-rose-50 border border-rose-200 text-rose-800 rounded-lg text-xs font-medium">
            {actionErr}
          </div>
        )}
      </div>

      {loading ? (
        <div className="p-12 text-center bg-white rounded-xl border border-slate-200 text-slate-500">
          Loading monthly roster...
        </div>
      ) : !data ? (
        <div className="p-12 text-center bg-white rounded-xl border border-slate-200 space-y-3">
          <h3 className="text-base font-semibold text-slate-900">
            No roster generated for {MONTHS[month - 1]} {year} yet
          </h3>
          <p className="text-sm text-slate-500">
            Click "Generate Monthly Roster" above to schedule all employees using active operating rules, leaves, and holidays.
          </p>
        </div>
      ) : (
        <>
          {/* Roster Summary Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-6 gap-3">
            <div className="bg-white p-3.5 rounded-xl border border-slate-200">
              <div className="text-[11px] font-medium text-slate-500">Roster Status</div>
              <div className="mt-1 flex items-center gap-2">
                <StatusBadge status={data.roster.status} />
                {data.roster.is_stale && <StatusBadge status="Warning" label="Stale" />}
              </div>
            </div>
            <div className="bg-white p-3.5 rounded-xl border border-slate-200">
              <div className="text-[11px] font-medium text-slate-500">Coverage</div>
              <div className="text-xl font-bold text-slate-900 mt-0.5">
                {data.roster.summary?.coverage_percentage ?? 0}%
              </div>
            </div>
            <div className="bg-white p-3.5 rounded-xl border border-slate-200">
              <div className="text-[11px] font-medium text-slate-500">Mandatory Conflicts</div>
              <div className={`text-xl font-bold mt-0.5 ${mandatoryConflicts.length > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>
                {mandatoryConflicts.length}
              </div>
            </div>
            <div className="bg-white p-3.5 rounded-xl border border-slate-200">
              <div className="text-[11px] font-medium text-slate-500">Preference Warnings</div>
              <div className="text-xl font-bold text-amber-600 mt-0.5">{warningConflicts.length}</div>
            </div>
            <div className="bg-white p-3.5 rounded-xl border border-slate-200">
              <div className="text-[11px] font-medium text-slate-500">Working Shifts</div>
              <div className="text-xl font-bold text-emerald-700 mt-0.5">
                {data.roster.summary?.working_count ?? 0}
              </div>
            </div>
            <div className="bg-white p-3.5 rounded-xl border border-slate-200">
              <div className="text-[11px] font-medium text-slate-500">Leaves & Holidays</div>
              <div className="text-xl font-bold text-sky-700 mt-0.5">
                {(data.roster.summary?.leave_count ?? 0) + (data.roster.summary?.holiday_count ?? 0)}
              </div>
            </div>
          </div>

          {/* 5 Roster View Switcher + Sub-filters */}
          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs space-y-3 no-print">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-1.5">
                {[
                  { id: 'company', label: 'Company-wide' },
                  { id: 'pod', label: 'Pod-wise' },
                  { id: 'brand', label: 'Brand-wise' },
                  { id: 'process', label: 'Process-wise' },
                  { id: 'employee', label: 'Employee-wise' },
                ].map((t) => (
                  <button
                    key={t.id}
                    onClick={() => setView(t.id)}
                    className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                      view === t.id
                        ? 'bg-indigo-600 text-white'
                        : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {view === 'pod' && (
                  <select
                    value={selectedPodId}
                    onChange={(e) => setSelectedPodId(e.target.value)}
                    className="px-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
                  >
                    {data.pods.map((p) => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    ))}
                  </select>
                )}
                {view === 'brand' && (
                  <select
                    value={selectedBrandId}
                    onChange={(e) => setSelectedBrandId(e.target.value)}
                    className="px-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
                  >
                    {data.brands.map((b) => (
                      <option key={b.id} value={b.id}>{b.name}</option>
                    ))}
                  </select>
                )}
                {view === 'process' && (
                  <select
                    value={selectedProcessId}
                    onChange={(e) => setSelectedProcessId(e.target.value)}
                    className="px-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
                  >
                    {data.processes.map((pr) => (
                      <option key={pr.id} value={pr.id}>{pr.name} ({pr.code})</option>
                    ))}
                  </select>
                )}
                {view === 'employee' && (
                  <select
                    value={selectedEmpId}
                    onChange={(e) => setSelectedEmpId(e.target.value)}
                    className="px-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
                  >
                    {data.employees.map((e) => (
                      <option key={e.id} value={e.id}>{e.full_name} ({e.employee_id})</option>
                    ))}
                  </select>
                )}
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
                  <input
                    type="text"
                    placeholder="Filter employee..."
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    className="pl-8 pr-3 py-1.5 text-xs border border-slate-300 rounded-lg"
                  />
                </div>
              </div>
            </div>

            {/* Legend */}
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-600 pt-1">
              <span className="font-semibold text-slate-700">Legend (Click any cell to edit):</span>
              <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200">W = Working</span>
              <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200">WO = Weekly Off</span>
              <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200">LV = Leave</span>
              <span className="px-2 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200">CO = Comp-Off</span>
              <span className="px-2 py-0.5 rounded bg-sky-50 text-sky-700 border border-sky-200">HL = Holiday</span>
              <span className="px-2 py-0.5 rounded bg-red-100 text-red-800 border border-red-400">Red Ring = Conflict</span>
            </div>
          </div>

          {/* Brand-wise Daily Coverage Matrix (when Brand-wise view active) */}
          {view === 'brand' && selectedBrandId && brandsMap[selectedBrandId] && (
            <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs overflow-x-auto">
              <h3 className="text-sm font-semibold text-slate-900 mb-2">
                {brandsMap[selectedBrandId].name} — Daily Process Coverage (Staffed / Required)
              </h3>
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200">
                    <th className="py-2 px-3 text-left font-semibold text-slate-700 sticky left-0 bg-slate-50">Process</th>
                    {dates.map((dt) => (
                      <th key={dt} className="py-1.5 px-1 text-center font-medium text-slate-600 min-w-[34px]">
                        {dt.slice(-2)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(brandsMap[selectedBrandId].processes || []).map((bp) => {
                    const proc = procsMap[bp.process_id];
                    if (!proc) return null;
                    return (
                      <tr key={bp.process_id}>
                        <td className="py-2 px-3 font-semibold text-slate-800 sticky left-0 bg-white whitespace-nowrap">
                          {proc.code} (min {bp.min_coverage})
                        </td>
                        {dates.map((dt) => {
                          let count = 0;
                          data.entries.forEach((e) => {
                            if (e.date === dt && e.status === 'Working') {
                              if ((e.assignments || []).some((a) => a.brand_id === selectedBrandId && a.process_id === bp.process_id)) {
                                count += 1;
                              }
                            }
                          });
                          const hasGap = data.conflicts.some(
                            (c) => c.date === dt && c.brand_id === selectedBrandId && c.process_id === bp.process_id && c.severity === 'mandatory'
                          );
                          return (
                            <td key={dt} className="p-1 text-center">
                              <span
                                className={`inline-block w-7 py-0.5 rounded font-semibold ${
                                  hasGap
                                    ? 'bg-rose-100 text-rose-800 border border-rose-300'
                                    : count >= bp.min_coverage
                                    ? 'bg-emerald-50 text-emerald-700'
                                    : 'bg-slate-100 text-slate-400'
                                }`}
                              >
                                {count}
                              </span>
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Employee-wise Detailed Calendar View */}
          {view === 'employee' && filteredEmployees.length > 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
              {(() => {
                const emp = filteredEmployees[0];
                return (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-200">
                      <div>
                        <h3 className="text-base font-semibold text-slate-900">
                          {emp.full_name} ({emp.employee_id})
                        </h3>
                        <p className="text-xs text-slate-500">
                          Pod: {podsMap[emp.pod_id]?.name || '-'} • Brands:{' '}
                          {(emp.assigned_brands || []).map((id) => brandsMap[id]?.name).filter(Boolean).join(', ') || 'Backup Pool'}
                        </p>
                      </div>
                      <StatusBadge status={emp.availability_status} />
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-7 gap-2.5">
                      {dates.map((dt) => {
                        const entry = entryMap[`${emp.id}_${dt}`];
                        const st = entry?.status || 'Unassigned';
                        const conf = conflictByEmpDate[`${emp.id}_${dt}`];
                        const dayLabel = new Date(`${dt}T00:00:00`).toLocaleDateString('en-US', { weekday: 'short' });
                        return (
                          <button
                            key={dt}
                            onClick={() => openCellEditor(emp, dt)}
                            className={`text-left p-2.5 rounded-xl border transition ${CELL_STYLES[st] || ''} ${
                              conf ? 'ring-2 ring-rose-500' : ''
                            }`}
                          >
                            <div className="flex items-center justify-between text-[11px] font-semibold">
                              <span>{dt.slice(-2)} ({dayLabel})</span>
                              <Edit3 className="w-3 h-3 opacity-60" />
                            </div>
                            <div className="text-xs font-bold mt-1">{st}</div>
                            {entry?.assignments?.length > 0 && (
                              <div className="mt-1 text-[10px] leading-tight opacity-90">
                                {entry.assignments.map((a, idx) => (
                                  <div key={idx}>
                                    {a.is_backup ? '[B] ' : ''}
                                    {brandsMap[a.brand_id]?.name}: {procsMap[a.process_id]?.code}
                                  </div>
                                ))}
                              </div>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </>
                );
              })()}
            </div>
          ) : (
            /* Monthly Grid (Company-wide, Pod-wise, Brand-wise, Process-wise) */
            <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden print-full">
              <div className="overflow-x-auto">
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200">
                      <th className="py-2.5 px-3 text-left font-semibold text-slate-700 sticky left-0 bg-slate-50 z-10 min-w-[190px] border-r border-slate-200">
                        Employee ({filteredEmployees.length})
                      </th>
                      {dates.map((dt) => {
                        const d = new Date(`${dt}T00:00:00`);
                        const isSun = d.getDay() === 0;
                        return (
                          <th
                            key={dt}
                            className={`py-2 px-1 text-center font-semibold min-w-[38px] border-r border-slate-100 ${
                              isSun ? 'bg-slate-100 text-slate-700' : 'text-slate-600'
                            }`}
                          >
                            <div>{dt.slice(-2)}</div>
                            <div className="text-[9px] font-normal">
                              {d.toLocaleDateString('en-US', { weekday: 'narrow' })}
                            </div>
                          </th>
                        );
                      })}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredEmployees.map((emp) => (
                      <tr key={emp.id} className="hover:bg-slate-50/50">
                        <td className="py-2 px-3 sticky left-0 bg-white z-10 border-r border-slate-200">
                          <div className="font-semibold text-slate-900 truncate max-w-[175px]">
                            {emp.full_name}
                          </div>
                          <div className="text-[10px] text-slate-500 truncate max-w-[175px]">
                            {emp.employee_id} • {podsMap[emp.pod_id]?.name || ''}
                          </div>
                        </td>
                        {dates.map((dt) => {
                          const entry = entryMap[`${emp.id}_${dt}`];
                          const st = entry?.status || 'Unassigned';
                          const conf = conflictByEmpDate[`${emp.id}_${dt}`];
                          const hasBackup = entry?.assignments?.some((a) => a.is_backup);
                          return (
                            <td key={dt} className="p-0.5 text-center border-r border-slate-100">
                              <button
                                onClick={() => openCellEditor(emp, dt)}
                                title={`${emp.full_name} (${dt}): ${st}${
                                  entry?.assignments?.length
                                    ? ' — ' +
                                      entry.assignments
                                        .map((a) => `${brandsMap[a.brand_id]?.name}:${procsMap[a.process_id]?.code}`)
                                        .join(', ')
                                    : ''
                                }`}
                                className={`w-full py-1.5 rounded text-[10px] font-bold border transition ${
                                  CELL_STYLES[st] || ''
                                } ${conf ? 'ring-2 ring-rose-500' : ''} ${hasBackup ? 'underline decoration-indigo-600' : ''}`}
                              >
                                {SHORT_CODE[st] || st.slice(0, 2)}
                              </button>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Conflict Detection & Resolution Center */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4 no-print">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold text-slate-900">Conflict Detection & Resolution</h3>
                <p className="text-xs text-slate-500">
                  Mandatory rule/coverage conflicts block publishing; preference warnings are advisory
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  onClick={handleBulkResolve}
                  disabled={bulkResolving || mandatoryConflicts.length === 0}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-700 text-white disabled:opacity-50 disabled:cursor-not-allowed transition"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  {bulkResolving ? 'Resolving Eligible Conflicts...' : 'Resolve All Eligible Conflicts'}
                </button>
                <button
                  onClick={() => setConflictTab('mandatory')}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${
                    conflictTab === 'mandatory'
                      ? 'bg-rose-600 text-white'
                      : 'bg-rose-50 text-rose-700 border border-rose-200'
                  }`}
                >
                  <AlertCircle className="w-3.5 h-3.5" />
                  Mandatory Conflicts ({mandatoryConflicts.length})
                </button>
                <button
                  onClick={() => setConflictTab('warning')}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${
                    conflictTab === 'warning'
                      ? 'bg-amber-600 text-white'
                      : 'bg-amber-50 text-amber-700 border border-amber-200'
                  }`}
                >
                  <AlertTriangle className="w-3.5 h-3.5" />
                  Preference Warnings ({warningConflicts.length})
                </button>
              </div>
            </div>

            {bulkResult && (
              <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-slate-900">Bulk Resolution Summary</div>
                    <div className="text-[11px] text-slate-600 mt-0.5">
                      Total Scanned ({bulkResult.summary.total_scanned}) = Resolved ({bulkResult.summary.resolved}) + Skipped ({bulkResult.summary.skipped}) + Still Unresolved ({bulkResult.summary.still_unresolved}) • Current Roster Mandatory Conflicts: <span className="font-semibold text-slate-900">{mandatoryConflicts.length}</span>
                    </div>
                  </div>
                  <button
                    onClick={() => setBulkResult(null)}
                    className="p-1 text-slate-400 hover:text-slate-700 rounded"
                    aria-label="Dismiss summary"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="p-3 bg-white rounded-lg border border-slate-200">
                    <div className="text-slate-500">Total Conflicts Scanned</div>
                    <div className="text-lg font-bold text-slate-900 mt-0.5">{bulkResult.summary.total_scanned}</div>
                  </div>
                  <div className="p-3 bg-emerald-50 rounded-lg border border-emerald-200">
                    <div className="text-emerald-700">Successfully Resolved</div>
                    <div className="text-lg font-bold text-emerald-800 mt-0.5">{bulkResult.summary.resolved}</div>
                  </div>
                  <div className="p-3 bg-amber-50 rounded-lg border border-amber-200">
                    <div className="text-amber-700">Skipped (Manual / Closed)</div>
                    <div className="text-lg font-bold text-amber-800 mt-0.5">{bulkResult.summary.skipped}</div>
                  </div>
                  <div className="p-3 bg-rose-50 rounded-lg border border-rose-200">
                    <div className="text-rose-700">Still Unresolved (No Backup)</div>
                    <div className="text-lg font-bold text-rose-800 mt-0.5">{bulkResult.summary.still_unresolved}</div>
                  </div>
                </div>

                {bulkResult.unresolved_details?.length > 0 && (
                  <div className="space-y-1.5 max-h-44 overflow-y-auto pt-1">
                    <div className="text-xs font-semibold text-slate-700">
                      Unresolved & Skipped Details ({bulkResult.unresolved_details.length})
                    </div>
                    {bulkResult.unresolved_details.map((item, i) => (
                      <div key={i} className="text-xs p-2.5 bg-white rounded border border-slate-200 text-slate-700 space-y-0.5">
                        <div>
                          <span className="font-semibold text-slate-900">{item.date}</span>
                          {item.brand_name ? ` • ${item.brand_name}` : ''}
                          {item.process_name ? ` (${item.process_name})` : ''}
                          {item.employee_name && item.employee_name !== 'Unassigned' ? ` • ${item.employee_name}` : ''}
                          {' — '}
                          <span className={item.status === 'skipped' ? 'text-amber-700 font-medium' : 'text-rose-700'}>
                            {item.reason}
                          </span>
                        </div>
                        {item.corrective_action && (
                          <div className="text-[11px] text-slate-500">
                            <strong>Corrective Action:</strong> {item.corrective_action}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {bulkResult.resolved_details?.length > 0 && (
                  <div className="space-y-1 max-h-32 overflow-y-auto pt-1">
                    <div className="text-xs font-semibold text-emerald-800">
                      Assigned Backups ({bulkResult.resolved_details.length})
                    </div>
                    {bulkResult.resolved_details.map((item, i) => (
                      <div key={i} className="text-xs text-slate-700">
                        <span className="font-medium text-slate-900">{item.date}</span> • {item.brand_name} ({item.process_name}) →{' '}
                        <span className="font-semibold text-emerald-700">{item.employee_name} ({item.emp_code})</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {(() => {
              const list = conflictTab === 'mandatory' ? mandatoryConflicts : warningConflicts;
              if (list.length === 0) {
                return (
                  <div className="p-6 text-center bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-800 text-sm">
                    No {conflictTab === 'mandatory' ? 'mandatory conflicts' : 'preference warnings'} detected in this roster.
                  </div>
                );
              }
              return (
                <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
                  {list.map((c, idx) => (
                    <div
                      key={c.id || idx}
                      className={`p-3.5 rounded-xl border flex flex-col md:flex-row md:items-center justify-between gap-3 ${
                        c.severity === 'mandatory'
                          ? 'bg-rose-50/50 border-rose-200'
                          : 'bg-amber-50/50 border-amber-200'
                      }`}
                    >
                      <div className="space-y-1 text-xs">
                        <div className="flex flex-wrap items-center gap-2">
                          <StatusBadge
                            status={c.severity === 'mandatory' ? 'Conflict' : 'Warning'}
                            label={c.conflict_type.replace(/_/g, ' ')}
                          />
                          <span className="font-semibold text-slate-900">{c.date}</span>
                          {c.brand_name && (
                            <span className="px-2 py-0.5 bg-blue-50 text-blue-700 rounded border border-blue-200 font-medium">
                              {c.brand_name} {c.process_name ? `• ${c.process_name}` : ''}
                            </span>
                          )}
                          {c.employee_name && c.employee_name !== 'Unassigned' && (
                            <span className="text-slate-700 font-medium">Employee: {c.employee_name}</span>
                          )}
                        </div>
                        <p className="text-slate-800 text-sm">{c.description}</p>
                        <p className="text-slate-600">
                          <strong>Suggested Resolution:</strong> {c.suggested_resolution}
                        </p>
                      </div>

                      {c.brand_id && c.process_id && (
                        <button
                          onClick={() => openReassignModal(c)}
                          className="inline-flex items-center gap-1.5 px-3 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold rounded-lg shrink-0"
                        >
                          <UserPlus className="w-3.5 h-3.5" />
                          Assign Backup
                        </button>
                      )}
                      {c.severity === 'mandatory' && c.conflict_type === 'RULE_VIOLATION' && c.employee_id && (
                        <button
                          onClick={() => openWeeklyOffModal(c)}
                          className="inline-flex items-center gap-1.5 px-3 py-2 bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold rounded-lg shrink-0"
                        >
                          <CalendarOff className="w-3.5 h-3.5" />
                          Fix Weekly Off
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              );
            })()}
          </div>
        </>
      )}

      {/* Manual Roster Entry Edit Modal */}
      <Modal
        isOpen={!!editCell}
        onClose={() => setEditCell(null)}
        title={editCell ? `Edit Roster: ${editCell.emp.full_name}` : ''}
        subtitle={editCell ? `Date: ${editCell.date} (${editCell.emp.employee_id})` : ''}
      >
        {editCell && (
          <form onSubmit={saveCellEdit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Day Status</label>
              <select
                value={editStatus}
                onChange={(e) => setEditStatus(e.target.value)}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                <option value="Working">Working</option>
                <option value="Weekly Off">Weekly Off</option>
                <option value="Leave">Leave</option>
                <option value="Comp-Off">Comp-Off</option>
                <option value="Holiday">Holiday</option>
              </select>
            </div>

            {editStatus === 'Working' && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-medium text-slate-700">Brand & Process Assignments</label>
                  <button
                    type="button"
                    onClick={() =>
                      setEditAssignments([
                        ...editAssignments,
                        {
                          brand_id: data.brands[0]?.id || '',
                          process_id: data.processes[0]?.id || '',
                          shift: 'General',
                          is_backup: true,
                        },
                      ])
                    }
                    className="text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                  >
                    + Add Brand/Process
                  </button>
                </div>
                {editAssignments.length === 0 ? (
                  <p className="text-xs text-slate-500 italic">No specific brand assignment (Pod Pool capacity).</p>
                ) : (
                  <div className="space-y-2 max-h-48 overflow-y-auto">
                    {editAssignments.map((a, idx) => (
                      <div key={idx} className="flex items-center gap-2">
                        <select
                          value={a.brand_id}
                          onChange={(e) =>
                            setEditAssignments((prev) =>
                              prev.map((item, i) => (i === idx ? { ...item, brand_id: e.target.value } : item))
                            )
                          }
                          className="flex-1 px-2 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
                        >
                          {data.brands.map((b) => (
                            <option key={b.id} value={b.id}>{b.name}</option>
                          ))}
                        </select>
                        <select
                          value={a.process_id}
                          onChange={(e) =>
                            setEditAssignments((prev) =>
                              prev.map((item, i) => (i === idx ? { ...item, process_id: e.target.value } : item))
                            )
                          }
                          className="w-36 px-2 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
                        >
                          {data.processes.map((p) => (
                            <option key={p.id} value={p.id}>{p.name} ({p.code})</option>
                          ))}
                        </select>
                        <button
                          type="button"
                          onClick={() => setEditAssignments((prev) => prev.filter((_, i) => i !== idx))}
                          className="px-2 py-1 text-xs text-rose-600 hover:bg-rose-50 rounded"
                        >
                          Remove
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Notes</label>
              <input
                value={editNotes}
                onChange={(e) => setEditNotes(e.target.value)}
                placeholder="Reason for manual roster override"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>

            <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setEditCell(null)}
                className="px-4 py-2 text-sm bg-slate-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={savingCell}
                className="px-4 py-2 text-sm bg-indigo-600 text-white rounded-lg hover:bg-indigo-700"
              >
                {savingCell ? 'Saving & Validating...' : 'Save & Revalidate'}
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* Backup Reassignment Modal */}
      <Modal
        isOpen={!!reassignConflict}
        onClose={() => setReassignConflict(null)}
        title="Assign Backup Employee"
        subtitle={
          reassignConflict
            ? `${reassignConflict.brand_name} • ${reassignConflict.process_name} on ${reassignConflict.date}`
            : ''
        }
      >
        {reassignConflict && (
          <div className="space-y-4">
            <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg text-xs text-rose-900">
              {reassignConflict.description}
            </div>

            {loadingBackups ? (
              <div className="py-6 text-center text-sm text-slate-500">Finding best available backups...</div>
            ) : backupCandidates.length === 0 ? (
              <div className="py-6 text-center text-sm text-slate-500">
                No eligible backup employees found automatically. Use manual roster edit to swap shifts.
              </div>
            ) : (
              <div className="space-y-2.5">
                {backupCandidates.map((cand) => (
                  <div
                    key={cand.employee_id}
                    className="p-3 rounded-xl border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-slate-50"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-sm text-slate-900">{cand.employee_name}</span>
                        <span className="text-xs text-slate-500">({cand.emp_code})</span>
                        <StatusBadge status={cand.current_status} />
                      </div>
                      <div className="text-xs text-slate-600 mt-1">{cand.reason}</div>
                    </div>
                    <div className="flex gap-2 shrink-0">
                      <button
                        onClick={() => assignBackupEmployee(cand, false)}
                        className="px-3 py-1.5 text-xs font-semibold bg-indigo-600 text-white rounded-lg hover:bg-indigo-700"
                      >
                        Cover Process
                      </button>
                      <button
                        onClick={() => assignBackupEmployee(cand, true)}
                        className="px-3 py-1.5 text-xs font-semibold bg-emerald-600 text-white rounded-lg hover:bg-emerald-700"
                      >
                        Cover All Brand Processes
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Manual Weekly-Off Correction Modal */}
      <Modal
        isOpen={!!weeklyOffConflict}
        onClose={() => setWeeklyOffConflict(null)}
        title={weeklyOffConflict ? `Fix Weekly-Off Violation: ${weeklyOffConflict.employee_name}` : ''}
        subtitle={
          weeklyOffData
            ? `${weeklyOffData.streak_length}-day working streak containing ${weeklyOffData.conflict_date}`
            : 'Analyzing consecutive working days and coverage impact...'
        }
        maxWidth="max-w-3xl"
      >
        {weeklyOffConflict && (
          <div className="space-y-4">
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-900">
              {weeklyOffConflict.description} Select a day in the working streak to convert into a <strong>Weekly Off</strong> and optionally assign replacement backups for any impacted processes.
            </div>

            {loadingWeeklyOff ? (
              <div className="py-8 text-center text-sm text-slate-500">
                Evaluating candidate weekly-off days and replacement coverage...
              </div>
            ) : !weeklyOffData?.options?.length ? (
              <div className="py-6 text-center text-sm text-slate-500">
                No candidate days found in this working streak.
              </div>
            ) : (
              <>
                <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                  {weeklyOffData.options.map((opt) => {
                    const selected = selectedOffDate === opt.date;
                    return (
                      <label
                        key={opt.date}
                        className={`block p-3 rounded-xl border cursor-pointer transition ${
                          selected
                            ? 'bg-indigo-50/70 border-indigo-500 ring-1 ring-indigo-500'
                            : 'bg-white border-slate-200 hover:bg-slate-50'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2.5">
                            <input
                              type="radio"
                              name="weeklyOffDay"
                              checked={selected}
                              onChange={() => handleSelectOffDate(opt)}
                            />
                            <span className="font-semibold text-sm text-slate-900">
                              {opt.date} ({opt.day_name})
                            </span>
                            {opt.is_preferred_off && (
                              <span className="px-2 py-0.5 text-[10px] font-semibold bg-sky-100 text-sky-700 rounded-full">
                                Preferred Off Day
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-1.5">
                            {opt.fixes_entire_streak ? (
                              <span className="px-2 py-0.5 text-[10px] font-semibold bg-emerald-100 text-emerald-700 rounded-full">
                                Clears Full Streak (Max {opt.max_remaining_streak}d)
                              </span>
                            ) : opt.fixes_conflict_date ? (
                              <span className="px-2 py-0.5 text-[10px] font-semibold bg-blue-100 text-blue-700 rounded-full">
                                Clears {weeklyOffData.conflict_date}
                              </span>
                            ) : (
                              <span className="px-2 py-0.5 text-[10px] font-semibold bg-rose-100 text-rose-700 rounded-full">
                                Does Not Clear Violation
                              </span>
                            )}
                            <span
                              className={`px-2 py-0.5 text-[10px] font-semibold rounded-full ${
                                opt.gaps_count === 0
                                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                  : 'bg-amber-50 text-amber-700 border border-amber-200'
                              }`}
                            >
                              {opt.gaps_count === 0 ? '0 Coverage Gaps' : `${opt.gaps_count} Backup(s) Needed`}
                            </span>
                          </div>
                        </div>
                        <div className="text-xs text-slate-600 mt-1 ml-6">{opt.recommendation}</div>
                      </label>
                    );
                  })}
                </div>

                {/* Replacement Coverage Section for the selected date */}
                {(() => {
                  const chosen = weeklyOffData.options.find((o) => o.date === selectedOffDate);
                  const impacted = (chosen?.coverage_impacts || []).filter((imp) => imp.needs_backup);
                  if (!chosen) return null;
                  return (
                    <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 space-y-2.5">
                      <div className="text-xs font-semibold text-slate-800">
                        Replacement Coverage Check for {chosen.date}
                      </div>
                      {impacted.length === 0 ? (
                        <div className="text-xs text-emerald-700 font-medium">
                          All brands/processes assigned to {weeklyOffConflict.employee_name} on {chosen.date} retain sufficient coverage without needing a replacement backup.
                        </div>
                      ) : (
                        <div className="space-y-2 max-h-44 overflow-y-auto">
                          {impacted.map((imp) => {
                            const key = `${imp.brand_id}_${imp.process_id}`;
                            return (
                              <div key={key} className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-2 bg-white rounded-lg border border-slate-200 text-xs">
                                <div>
                                  <span className="font-semibold text-slate-900">
                                    {imp.brand_name} • {imp.process_name} ({imp.process_code})
                                  </span>
                                  <div className="text-[11px] text-slate-500">
                                    Staff after off: {imp.after_off_staff} / Required: {imp.min_coverage}
                                  </div>
                                </div>
                                {imp.available_backups?.length > 0 ? (
                                  <select
                                    value={replacementMap[key] || ''}
                                    onChange={(e) =>
                                      setReplacementMap((prev) => ({ ...prev, [key]: e.target.value }))
                                    }
                                    className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white min-w-[210px]"
                                  >
                                    <option value="">Leave uncovered (manual later)</option>
                                    {imp.available_backups.map((b) => (
                                      <option key={b.employee_id} value={b.employee_id}>
                                        {b.employee_name} ({b.emp_code}) — {b.pod_name}
                                      </option>
                                    ))}
                                  </select>
                                ) : (
                                  <span className="text-[11px] text-rose-700 font-medium">
                                    {imp.diagnostic || 'No strict eligible backup available'}
                                  </span>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })()}

                <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
                  <button
                    type="button"
                    onClick={() => setWeeklyOffConflict(null)}
                    className="px-4 py-2 text-sm bg-slate-100 rounded-lg"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={applyingWeeklyOff || !selectedOffDate}
                    onClick={handleApplyWeeklyOff}
                    className="px-4 py-2 text-sm font-semibold bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50"
                  >
                    {applyingWeeklyOff ? 'Applying & Revalidating...' : 'Apply Weekly Off & Revalidate'}
                  </button>
                </div>
              </>
            )}
          </div>
        )}
      </Modal>

      {/* Published Roster Regeneration Confirmation Modal */}
      <Modal
        isOpen={confirmRegenOpen}
        onClose={() => setConfirmRegenOpen(false)}
        title="Published Roster Already Exists"
        subtitle={`${MONTHS[month - 1]} ${year} is currently Published`}
      >
        <div className="space-y-4 text-sm">
          <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
            <div className="text-xs leading-relaxed">
              <strong>Warning:</strong> A <strong>Published</strong> roster already exists for{' '}
              <strong>{MONTHS[month - 1]} {year}</strong>
              {regenPreservedCount > 0
                ? ` with ${regenPreservedCount} manually resolved assignment(s) / weekly-off correction(s)`
                : ''}
              . Regenerating will rebuild the schedule and return the roster to <strong>Draft</strong> status, which may overwrite existing assignments unless preserved.
            </div>
          </div>

          <label className="flex items-start gap-2.5 p-3 rounded-xl border border-slate-200 bg-slate-50 cursor-pointer text-xs text-slate-800">
            <input
              type="checkbox"
              checked={preserveManualOnRegen}
              onChange={(e) => setPreserveManualOnRegen(e.target.checked)}
              className="mt-0.5"
            />
            <div>
              <div className="font-semibold text-slate-900">
                Preserve manually resolved assignments & weekly-off corrections (Recommended)
              </div>
              <div className="text-slate-600 mt-0.5">
                Keep all manual cell edits, backup assignments, and weekly-off fixes while regenerating unedited days. Uncheck only if you want a full reset from scratch.
              </div>
            </div>
          </label>

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
            <button
              type="button"
              onClick={() => setConfirmRegenOpen(false)}
              className="px-4 py-2 text-sm font-medium text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg"
            >
              Cancel (Keep Published)
            </button>
            <button
              type="button"
              disabled={generating}
              onClick={() =>
                executeGenerate({
                  confirmOverwrite: true,
                  preserveManualEdits: preserveManualOnRegen,
                })
              }
              className="px-4 py-2 text-sm font-semibold text-white bg-amber-600 hover:bg-amber-700 rounded-lg disabled:opacity-50"
            >
              {generating ? 'Regenerating...' : 'Confirm & Regenerate'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
