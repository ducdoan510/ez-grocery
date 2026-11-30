import { useCallback, useEffect, useState } from 'react';
import { Users } from 'lucide-react';
import { api } from './api/client';
import BrainstormView from './components/BrainstormView';
import Header from './components/Header';
import InventoryView from './components/InventoryView';
import KitchenModal from './components/KitchenModal';
import LoginScreen from './components/LoginScreen';
import RecipesView from './components/RecipesView';
import ShoppingView from './components/ShoppingView';

function parseInviteTokenFromUrl() {
  const match = window.location.pathname.match(/^\/invite\/([A-Za-z0-9_-]+)/);
  return match ? match[1] : null;
}

function parseAuthErrorFromUrl() {
  const params = new URLSearchParams(window.location.search);
  return params.get('auth_error') || '';
}

export default function App() {
  const [authConfig, setAuthConfig] = useState(null);
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);

  const [kitchens, setKitchens] = useState([]);
  const [activeKitchenId, setActiveKitchenId] = useState(null);
  const [pendingInvites, setPendingInvites] = useState([]);
  const [kitchenModalOpen, setKitchenModalOpen] = useState(false);

  const [activeTab, setActiveTab] = useState('inventory');
  const [inviteToken, setInviteToken] = useState(parseInviteTokenFromUrl);
  const [authError] = useState(parseAuthErrorFromUrl);
  const [toast, setToast] = useState(null);

  const notify = useCallback((message, isError = false) => {
    setToast({ message, isError, id: Date.now() });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3400);
    return () => clearTimeout(t);
  }, [toast]);

  const refreshKitchensAndInvites = useCallback(async (preferredId) => {
    const [kList, pList] = await Promise.all([api.listKitchens(), api.listPendingInvites()]);
    setKitchens(kList);
    setPendingInvites(pList);
    setActiveKitchenId((prev) => {
      if (preferredId && kList.some((k) => k.id === preferredId)) return preferredId;
      if (prev && kList.some((k) => k.id === prev)) return prev;
      const stored = Number(localStorage.getItem('ez_active_kitchen_id'));
      if (stored && kList.some((k) => k.id === stored)) return stored;
      return kList[0]?.id ?? null;
    });
  }, []);

  const acceptInviteToken = useCallback(
    async (token) => {
      try {
        const joined = await api.acceptInvite(token);
        await refreshKitchensAndInvites(joined.id);
        setInviteToken(null);
        if (window.location.pathname.startsWith('/invite/')) {
          window.history.replaceState({}, '', '/');
        }
        notify(`Joined "${joined.name}" as ${joined.role}!`);
      } catch (err) {
        notify(err.message, true);
      }
    },
    [refreshKitchensAndInvites, notify]
  );

  const loadSession = useCallback(async () => {
    setBooting(true);
    try {
      const cfg = await api.getAuthConfig();
      setAuthConfig(cfg);
      try {
        const me = await api.getMe();
        setUser(me);
      } catch {
        // not logged in yet
      }
    } catch (err) {
      setAuthConfig(null);
      notify(`Unable to reach backend API: ${err.message}`, true);
    } finally {
      setBooting(false);
    }
  }, [notify]);

  // Initial session check
  useEffect(() => {
    loadSession();
  }, [loadSession]);

  // Load kitchens once authenticated & process any /invite/<token> deep link
  useEffect(() => {
    if (!user) return;
    (async () => {
      try {
        if (inviteToken) {
          await acceptInviteToken(inviteToken);
        } else {
          await refreshKitchensAndInvites();
        }
      } catch (err) {
        notify(err.message, true);
      }
    })();
  }, [user]);

  useEffect(() => {
    if (activeKitchenId) {
      localStorage.setItem('ez_active_kitchen_id', String(activeKitchenId));
    }
  }, [activeKitchenId]);

  const handleLogout = async () => {
    try {
      await api.logout();
    } finally {
      setUser(null);
      setKitchens([]);
      setActiveKitchenId(null);
      setPendingInvites([]);
    }
  };

  if (booting) {
    return (
      <div className="login-page">
        <p style={{ color: 'var(--ink-secondary)' }}>Loading ez-grocery...</p>
      </div>
    );
  }

  if (!user) {
    return (
      <>
        <LoginScreen
          authConfig={authConfig}
          inviteToken={inviteToken}
          authError={authError}
          onLoggedIn={(loggedUser) => setUser(loggedUser)}
          onRetryConfig={loadSession}
        />
        {toast && <div className={`toast ${toast.isError ? 'error' : ''}`}>{toast.message}</div>}
      </>
    );
  }

  const activeKitchen = kitchens.find((k) => k.id === activeKitchenId) || kitchens[0] || null;

  return (
    <div className="app-shell">
      <Header
        user={user}
        activeKitchen={activeKitchen}
        pendingInviteCount={pendingInvites.length}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        onOpenKitchenModal={() => setKitchenModalOpen(true)}
        onLogout={handleLogout}
      />

      <main className="main-wrap">
        {pendingInvites.length > 0 && (
          <div className="invite-banner">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
              <Users size={18} style={{ color: 'var(--terra-600)' }} />
              <span>
                <strong>{pendingInvites[0].invited_by_name || 'Family'}</strong> invited you to
                share <strong>{pendingInvites[0].kitchen_name}</strong> ({pendingInvites[0].role}).
              </span>
            </div>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => acceptInviteToken(pendingInvites[0].token)}
              >
                Join Shared Kitchen
              </button>
              {pendingInvites.length > 1 && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setKitchenModalOpen(true)}
                >
                  View All ({pendingInvites.length})
                </button>
              )}
            </div>
          </div>
        )}

        {activeKitchen && activeTab === 'inventory' && (
          <InventoryView
            kitchen={activeKitchen}
            onDataChanged={() => refreshKitchensAndInvites(activeKitchen.id)}
            notify={notify}
          />
        )}

        {activeKitchen && activeTab === 'recipes' && (
          <RecipesView
            kitchen={activeKitchen}
            onDataChanged={() => refreshKitchensAndInvites(activeKitchen.id)}
            onGoToShopping={() => setActiveTab('shopping')}
            notify={notify}
          />
        )}

        {activeKitchen && activeTab === 'brainstorm' && (
          <BrainstormView
            kitchen={activeKitchen}
            authConfig={authConfig}
            onDataChanged={() => refreshKitchensAndInvites(activeKitchen.id)}
            notify={notify}
          />
        )}

        {activeKitchen && activeTab === 'shopping' && (
          <ShoppingView
            kitchen={activeKitchen}
            onDataChanged={() => refreshKitchensAndInvites(activeKitchen.id)}
            notify={notify}
          />
        )}
      </main>

      {kitchenModalOpen && (
        <KitchenModal
          user={user}
          kitchens={kitchens}
          activeKitchen={activeKitchen}
          pendingInvites={pendingInvites}
          onSelectKitchen={(id) => {
            setActiveKitchenId(id);
            setKitchenModalOpen(false);
          }}
          onRefreshKitchens={refreshKitchensAndInvites}
          onAcceptInvite={acceptInviteToken}
          onClose={() => setKitchenModalOpen(false)}
          notify={notify}
        />
      )}

      {toast && <div className={`toast ${toast.isError ? 'error' : ''}`}>{toast.message}</div>}
    </div>
  );
}
