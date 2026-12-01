import {
  BookOpen,
  ChefHat,
  ChevronDown,
  Leaf,
  LogOut,
  Package,
  ShoppingBasket,
  Users,
} from 'lucide-react';
import { initialsFor } from '../utils/format';

export default function Header({
  user,
  activeKitchen,
  pendingInviteCount,
  activeTab,
  onSelectTab,
  onOpenKitchenModal,
  onLogout,
}) {
  const tabs = [
    { id: 'inventory', label: 'Pantry', icon: Package },
    { id: 'recipes', label: 'Recipes', icon: BookOpen },
    { id: 'brainstorm', label: 'Brainstorm', icon: ChefHat },
    {
      id: 'shopping',
      label: 'Shopping',
      icon: ShoppingBasket,
      badge: activeKitchen?.unchecked_shopping_count || 0,
    },
  ];

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <div className="brand-group">
          <span className="brand-mark">
            <span className="brand-icon">
              <Leaf size={17} />
            </span>
            <span className="brand-wordmark">ez-grocery</span>
          </span>

          {activeKitchen && (
            <button
              id="btn-open-kitchen-modal"
              type="button"
              className="kitchen-trigger"
              onClick={onOpenKitchenModal}
              title="Switch kitchen or share with family"
            >
              <span className="kitchen-trigger-name">{activeKitchen.name}</span>
              <span className="kitchen-badge">
                <Users size={12} />
                {activeKitchen.member_count}
              </span>
              {pendingInviteCount > 0 && (
                <span className="nav-count" title="Pending family invites">
                  +{pendingInviteCount}
                </span>
              )}
              <ChevronDown size={14} style={{ color: 'var(--ink-muted)', flexShrink: 0 }} />
            </button>
          )}
        </div>

        <nav className="nav-tabs" aria-label="Primary navigation">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                id={`nav-tab-${tab.id}`}
                type="button"
                className={`nav-tab ${activeTab === tab.id ? 'active' : ''}`}
                onClick={() => onSelectTab(tab.id)}
              >
                <Icon size={16} />
                <span>{tab.label}</span>
                {tab.badge > 0 && <span className="nav-count tabular">{tab.badge}</span>}
              </button>
            );
          })}
        </nav>

        <div className="user-cluster">
          <div className="avatar-chip" title={user.email}>
            {user.avatar_url ? (
              <img className="avatar-circle" src={user.avatar_url} alt={user.name} />
            ) : (
              <span className="avatar-circle">{initialsFor(user.name)}</span>
            )}
            <span className="avatar-name">{user.name.split(' ')[0]}</span>
          </div>
          <button
            id="btn-logout"
            type="button"
            className="btn btn-ghost btn-icon"
            onClick={onLogout}
            title="Sign out or switch account"
            aria-label="Sign out"
          >
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </header>
  );
}
