import { Routes, Route } from "react-router-dom";
import { AppHeader } from "./components/AppHeader";
import { DemoBanner } from "./components/DemoBanner";
import { ServerStatusBanner } from "./components/ServerStatusBanner";
import { Dashboard } from "./pages/Dashboard";
import { Campaign } from "./pages/Campaign";
import { History } from "./pages/History";
import { CampaignDetail } from "./pages/CampaignDetail";

function App() {
  return (
    <div className="min-h-screen">
      <AppHeader />
      <DemoBanner />
      <main className="mx-auto w-full max-w-6xl min-w-0 px-4 py-8 md:px-8 md:py-12">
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
