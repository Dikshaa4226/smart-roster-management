const API_BASE = 'https://smart-roster-management-a4xi.onrender.com/api';

async function request(path, options = {}) {
  const url = `${API_BASE}${path}`;
  const config = {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  };
  if (config.body && typeof config.body !== 'string') {
    config.body = JSON.stringify(config.body);
  }
  const res = await fetch(url, config);
  const contentType = res.headers.get('content-type') || '';
  if (!res.ok) {
    let errMsg = `Request failed (${res.status})`;
    let errData = null;
    if (contentType.includes('application/json')) {
      errData = await res.json();
      errMsg = errData.error || errMsg;
    }
    const err = new Error(errMsg);
    err.status = res.status;
    err.data = errData;
    throw err;
  }
  if (contentType.includes('application/json')) {
    return res.json();
  }
  return res;
}

export const api = {
  // Dashboard
  getDashboard: (date) => request(`/dashboard${date ? `?date=${date}` : ''}`),

  // Employees
  getEmployees: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== '')
    ).toString();
    return request(`/employees${qs ? `?${qs}` : ''}`);
  },
  getEmployee: (id) => request(`/employees/${id}`),
  createEmployee: (data) => request('/employees', { method: 'POST', body: data }),
  updateEmployee: (id, data) => request(`/employees/${id}`, { method: 'PUT', body: data }),
  deleteEmployee: (id) => request(`/employees/${id}`, { method: 'DELETE' }),

  // Brands & Processes
  getBrands: () => request('/brands'),
  createBrand: (data) => request('/brands', { method: 'POST', body: data }),
  updateBrand: (id, data) => request(`/brands/${id}`, { method: 'PUT', body: data }),
  updateBrandAssignments: (id, employeeIds) =>
    request(`/brands/${id}/assignments`, { method: 'PUT', body: { employee_ids: employeeIds } }),
  deleteBrand: (id) => request(`/brands/${id}`, { method: 'DELETE' }),

  getProcesses: () => request('/processes'),
  createProcess: (data) => request('/processes', { method: 'POST', body: data }),
  updateProcess: (id, data) => request(`/processes/${id}`, { method: 'PUT', body: data }),
  deleteProcess: (id) => request(`/processes/${id}`, { method: 'DELETE' }),

  // Pods
  getPods: () => request('/pods'),
  createPod: (data) => request('/pods', { method: 'POST', body: data }),
  updatePod: (id, data) => request(`/pods/${id}`, { method: 'PUT', body: data }),
  deletePod: (id) => request(`/pods/${id}`, { method: 'DELETE' }),

  // Availability, Leaves, Holidays
  getLeaves: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== '')
    ).toString();
    return request(`/leaves${qs ? `?${qs}` : ''}`);
  },
  createLeave: (data) => request('/leaves', { method: 'POST', body: data }),
  updateLeave: (id, data) => request(`/leaves/${id}`, { method: 'PUT', body: data }),
  deleteLeave: (id) => request(`/leaves/${id}`, { method: 'DELETE' }),

  getHolidays: () => request('/holidays'),
  createHoliday: (data) => request('/holidays', { method: 'POST', body: data }),
  deleteHoliday: (id) => request(`/holidays/${id}`, { method: 'DELETE' }),

  updateEmployeeAvailability: (id, data) =>
    request(`/availability/employee/${id}`, { method: 'PUT', body: data }),

  // Working Rules
  getRules: () => request('/rules'),
  updateRule: (brandId, data) => request(`/rules/${brandId}`, { method: 'PUT', body: data }),

  // Rosters & Conflicts
  getRosters: () => request('/rosters'),
  generateRoster: (month, year, autoAssignBackups = false, options = {}) =>
    request('/rosters/generate', {
      method: 'POST',
      body: {
        month,
        year,
        auto_assign_backups: autoAssignBackups,
        confirm_overwrite: !!options.confirmOverwrite,
        preserve_manual_edits: options.preserveManualEdits ?? true,
      },
    }),
  getRosterByMonth: (month, year) => request(`/rosters/${month}/${year}`),
  validateRoster: (rosterId) => request(`/rosters/${rosterId}/validate`, { method: 'POST' }),
  updateRosterStatus: (rosterId, status) =>
    request(`/rosters/${rosterId}/status`, { method: 'POST', body: { status } }),
  editRosterEntry: (rosterId, data) =>
    request(`/rosters/${rosterId}/entry`, { method: 'PUT', body: data }),
  getBackupSuggestions: (rosterId, date, brandId, processId) =>
    request(
      `/rosters/${rosterId}/backups?date=${encodeURIComponent(date)}&brand_id=${encodeURIComponent(
        brandId
      )}&process_id=${encodeURIComponent(processId)}`
    ),
  reassignBackup: (rosterId, data) =>
    request(`/rosters/${rosterId}/reassign`, { method: 'POST', body: data }),
  bulkResolveConflicts: (rosterId) =>
    request(`/rosters/${rosterId}/bulk-resolve`, { method: 'POST' }),
  getWeeklyOffOptions: (rosterId, employeeId, date) =>
    request(
      `/rosters/${rosterId}/weekly-off-options?employee_id=${encodeURIComponent(
        employeeId
      )}&date=${encodeURIComponent(date)}`
    ),
  fixWeeklyOff: (rosterId, data) =>
    request(`/rosters/${rosterId}/fix-weekly-off`, { method: 'POST', body: data }),
  demoUrbanCartLeave: (month, year, date) =>
    request('/rosters/demo-urbancart-leave', {
      method: 'POST',
      body: { month, year, date },
    }),
  getExportUrl: (rosterId, format = 'csv') =>
    `${API_BASE}/rosters/${rosterId}/export?format=${format}`,
};
