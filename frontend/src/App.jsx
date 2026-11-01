import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useAuth } from './auth.jsx';
import Layout from './components/Layout.jsx';
import { DialogHost, Loading } from './components/ui.jsx';
import Dashboard from './pages/Dashboard.jsx';
import Equipment from './pages/Equipment.jsx';
import HubDetail from './pages/HubDetail.jsx';
import Hubs from './pages/Hubs.jsx';
import Imports from './pages/Imports.jsx';
import Inspections from './pages/Inspections.jsx';
import Invoices from './pages/Invoices.jsx';
import Login from './pages/Login.jsx';
import Logs from './pages/Logs.jsx';
import Maintenance from './pages/Maintenance.jsx';
import MaintenanceDashboard from './pages/MaintenanceDashboard.jsx';
import Preventive from './pages/Preventive.jsx';
import Manpower from './pages/Manpower.jsx';
import Materials from './pages/Materials.jsx';
import Notifications from './pages/Notifications.jsx';
import ResetPassword from './pages/ResetPassword.jsx';
import Settings from './pages/Settings.jsx';

export default function App() {
  return <><Screens /><DialogHost /></>;
}

function Screens() {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (location.pathname.startsWith('/reset-password')) return <ResetPassword />;
  if (!ready) return <Loading />;
  if (!user) return <Login />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="hubs" element={<Hubs />} />
        <Route path="hubs/:id" element={<HubDetail />} />
        <Route path="logs" element={<Logs />} />
        <Route path="materials" element={<Materials />} />
        <Route path="manpower" element={<Manpower />} />
        <Route path="equipment" element={<Equipment />} />
        <Route path="inspections" element={<Inspections />} />
        <Route path="invoices" element={<Invoices />} />
        <Route path="imports" element={<Imports />} />
        <Route path="settings" element={<Settings />} />
        <Route path="notifications" element={<Notifications />} />
        <Route path="maintenance" element={<Maintenance />} />
        <Route path="maintenance/preventive" element={<Preventive />} />
        <Route path="maintenance/dashboard" element={<MaintenanceDashboard />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
