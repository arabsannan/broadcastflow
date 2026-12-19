import { Routes, Route } from "react-router-dom";
import { Sidebar } from "./components/Sidebar";
import { ServerStatusBanner } from "./components/ServerStatusBanner";
import { Dashboard } from "./pages/Dashboard";
import { Campaign } from "./pages/Campaign";
import { History } from "./pages/History";
import { CampaignDetail } from "./pages/CampaignDetail";

function App() {
  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <main className="flex-1 p-8">
        <ServerStatusBanner />
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/campaign" element={<Campaign />} />
          <Route path="/history" element={<History />} />
          <Route path="/campaigns/:id" element={<CampaignDetail />} />
        </Routes>
      </main>
    </div>
  );
}

export default App;
