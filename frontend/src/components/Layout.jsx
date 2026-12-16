import React, { useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  Users,
  Briefcase,
  Layers,
  CalendarClock,
  Sliders,
  CalendarRange,
  Menu,
  X,
  ShieldCheck,
  Bell,
} from 'lucide-react';

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/roster', label: 'Monthly Roster', icon: CalendarRange },
  { to: '/employees', label: 'Employees', icon: Users },
  { to: '/brands', label: 'Brands & Processes', icon: Briefcase },
  { to: '/pods', label: 'Operational Pods', icon: Layers },
  { to: '/availability', label: 'Availability & Leaves', icon: CalendarClock },
  { to: '/rules', label: 'Working Rules', icon: Sliders },
];

export default function Layout({ children, conflictCount = 0 }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const currentNav = NAV_ITEMS.find((item) => item.to === location.pathname) || NAV_ITEMS[0];

  const SidebarContent = () => (
    <div className="flex flex-col h-full bg-slate-900 text-slate-100">
      <div className="flex items-center gap-3 px-5 py-5 border-b border-slate-800">
        <div className="w-9 h-9 rounded-lg bg-indigo-600 flex items-center justify-center shadow-sm">
          <ShieldCheck className="w-5 h-5 text-white" />
        </div>
        <div>
          <div className="font-bold text-sm tracking-tight text-white">SmartRoster</div>
          <div className="text-[11px] text-slate-400">Datastraw Ops Suite</div>
        </div>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                isActive
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              }`
            }
          >
            <span className="flex items-center gap-3">
              <Icon className="w-4 h-4 shrink-0" />
              {label}
            </span>
            {to === '/roster' && conflictCount > 0 && (
              <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded-full bg-rose-500 text-white">
                {conflictCount}
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="p-4 border-t border-slate-800 text-xs text-slate-400">
        <div className="font-medium text-slate-300">Workforce Engine v1.0</div>
        <div className="mt-0.5">Deterministic Rule Scheduler</div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 fixed inset-y-0 left-0 z-30">
        <SidebarContent />
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/60" onClick={() => setMobileOpen(false)} />
          <aside className="relative w-64 max-w-[80vw] h-full z-50">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute top-4 right-3 p-1 text-slate-400 hover:text-white"
            >
              <X className="w-5 h-5" />
            </button>
            <SidebarContent />
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 lg:pl-64 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 bg-white/95 backdrop-blur border-b border-slate-200 px-4 sm:px-6 py-3.5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div>
              <h1 className="text-lg font-semibold text-slate-900">{currentNav.label}</h1>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {conflictCount > 0 ? (
              <NavLink
                to="/roster"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-rose-50 text-rose-700 border border-rose-200 text-xs font-medium hover:bg-rose-100 transition"
              >
                <Bell className="w-3.5 h-3.5" />
                <span>{conflictCount} Mandatory Conflict{conflictCount > 1 ? 's' : ''}</span>
              </NavLink>
            ) : (
              <span className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-medium">
                All Rules Healthy
              </span>
            )}
            <div className="w-8 h-8 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center text-xs font-bold border border-indigo-200">
              OM
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
