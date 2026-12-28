import AdminDashboard from './AdminDashboard.jsx'
import StreetlaneStore from './StreetlaneStore.jsx'

export default function App() {
  return window.location.pathname.startsWith('/admin') ? <AdminDashboard /> : <StreetlaneStore />
}
