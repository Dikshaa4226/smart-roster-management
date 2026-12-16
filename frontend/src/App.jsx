import React, { useState, useEffect } from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import Dashboard from './pages/Dashboard';
import Employees from './pages/Employees';
import BrandsProcesses from './pages/BrandsProcesses';
import Pods from './pages/Pods';
import AvailabilityLeaves from './pages/AvailabilityLeaves';
import WorkingRules from './pages/WorkingRules';
import MonthlyRoster from './pages/MonthlyRoster';
import { api } from './api/client';

export default function App() {
  const [conflictCount, setConflictCount] = useState(0);

  useEffect(() => {
    api
      .getDashboard('2026-12-15')
      .then((res) => setConflictCount(res.kpis?.scheduling_conflicts || 0))
      .catch(() => {});
  }, []);

  return (
    <BrowserRouter>
      <Layout conflictCount={conflictCount}>
        <Routes>
          <Route path="/" element={<Dashboard onRefreshGlobal={setConflictCount} />} />
          <Route path="/roster" element={<MonthlyRoster onRefreshGlobal={setConflictCount} />} />
          <Route path="/employees" element={<Employees />} />
          <Route path="/brands" element={<BrandsProcesses />} />
          <Route path="/pods" element={<Pods />} />
          <Route path="/availability" element={<AvailabilityLeaves />} />
          <Route path="/rules" element={<WorkingRules />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}
