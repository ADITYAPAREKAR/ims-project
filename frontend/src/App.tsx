import React, { useState } from 'react';
import Dashboard from './pages/Dashboard';
import IncidentDetail from './pages/IncidentDetail';
import './App.css';

export type Page =
  | { name: 'dashboard' }
  | { name: 'detail'; id: string };

const App: React.FC = () => {
  const [page, setPage] = useState<Page>({ name: 'dashboard' });

  const navigate = (p: Page) => setPage(p);

  return (
    <div className="app">
      <header className="app-header">
        <div className="header-left">
          <div className="logo-mark">⬡</div>
          <div>
            <div className="logo-title">IMS</div>
            <div className="logo-sub">INCIDENT MANAGEMENT SYSTEM</div>
          </div>
        </div>
        <nav className="header-nav">
          <button
            className={`nav-btn ${page.name === 'dashboard' ? 'active' : ''}`}
            onClick={() => navigate({ name: 'dashboard' })}
          >
            LIVE FEED
          </button>
        </nav>
        <div className="header-right">
          <div className="status-dot"></div>
          <span className="status-text">SYSTEM OPERATIONAL</span>
        </div>
      </header>

      <main className="app-main">
        {page.name === 'dashboard' && <Dashboard navigate={navigate} />}
        {page.name === 'detail' && (
          <IncidentDetail id={page.id} navigate={navigate} />
        )}
      </main>
    </div>
  );
};

export default App;