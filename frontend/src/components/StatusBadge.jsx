import React from 'react';

const STATUS_STYLES = {
  Working: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  'Weekly Off': 'bg-slate-100 text-slate-700 border-slate-300',
  Leave: 'bg-rose-50 text-rose-700 border-rose-200',
  'Comp-Off': 'bg-amber-50 text-amber-700 border-amber-200',
  Holiday: 'bg-sky-50 text-sky-700 border-sky-200',
  Conflict: 'bg-red-100 text-red-800 border-red-300',
  Warning: 'bg-yellow-50 text-yellow-800 border-yellow-300',
  Unassigned: 'bg-gray-100 text-gray-600 border-gray-200',
  Available: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  'On Leave': 'bg-rose-50 text-rose-700 border-rose-200',
  Limited: 'bg-amber-50 text-amber-700 border-amber-200',
  Inactive: 'bg-slate-200 text-slate-600 border-slate-300',
  Approved: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  Pending: 'bg-amber-50 text-amber-700 border-amber-200',
  Rejected: 'bg-rose-50 text-rose-700 border-rose-200',
  Draft: 'bg-amber-50 text-amber-700 border-amber-200',
  Validated: 'bg-blue-50 text-blue-700 border-blue-200',
  Published: 'bg-emerald-50 text-emerald-700 border-emerald-200',
};

export default function StatusBadge({ status, label, className = '' }) {
  const style = STATUS_STYLES[status] || 'bg-slate-100 text-slate-700 border-slate-200';
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border whitespace-nowrap ${style} ${className}`}
    >
      {label || status}
    </span>
  );
}
