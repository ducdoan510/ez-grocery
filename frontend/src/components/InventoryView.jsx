import { useEffect, useState } from 'react';
import {
  Clock,
  Edit3,
  History,
  Minus,
  Package,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import {
  CATEGORIES,
  LOCATIONS,
  UNITS,
  expiryBadge,
  formatQty,
  relativeTime,
  stepAmountForUnit,
} from '../utils/format';

export default function InventoryView({ kitchen, onDataChanged, notify }) {
  const [items, setItems] = useState([]);
  const [logs, setLogs] = useState([]);
  const [showLogs, setShowLogs] = useState(false);
  const [loading, setLoading] = useState(true);

  // Filters
  const [locationFilter, setLocationFilter] = useState('All');
  const [categoryFilter, setCategoryFilter] = useState('All');
  const [expiringOnly, setExpiringOnly] = useState(false);
  const [search, setSearch] = useState('');

  // Quick Add state
  const [name, setName] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [unit, setUnit] = useState('pcs');
  const [location, setLocation] = useState('Fridge');
  const [category, setCategory] = useState('Other');
  const [expiresOn, setExpiresOn] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Edit modal
  const [editing, setEditing] = useState(null);

  const canEdit = kitchen?.role === 'owner' || kitchen?.role === 'editor';

  const fetchInventory = async () => {
    if (!kitchen) return;
    try {
      const data = await api.listInventory(kitchen.id, {
        location: locationFilter,
        category: categoryFilter,
        search: search.trim(),
        expiring_within_days: expiringOnly ? 5 : undefined,
      });
      setItems(data);
    } catch (err) {
      notify(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  const fetchLogs = async () => {
    if (!kitchen) return;
    try {
      const data = await api.listInventoryLogs(kitchen.id);
      setLogs(data);
    } catch (err) {
      notify(err.message, true);
    }
  };

  useEffect(() => {
    setLoading(true);
    fetchInventory();
  }, [kitchen?.id, locationFilter, categoryFilter, expiringOnly]);

  useEffect(() => {
    const timer = setTimeout(() => {
      fetchInventory();
    }, 180);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    if (showLogs) fetchLogs();
  }, [showLogs, kitchen?.id]);

  const handleQuickAdd = async (e) => {
    e.preventDefault();
    if (!name.trim() || Number(quantity) <= 0) return;
    setSubmitting(true);
    try {
      await api.addInventoryItem(kitchen.id, {
        name: name.trim(),
        quantity: Number(quantity),
        unit,
        location,
        category,
        expires_on: expiresOn || null,
        merge_if_exists: true,
      });
      setName('');
      setQuantity('1');
      setExpiresOn('');
      await fetchInventory();
      if (showLogs) fetchLogs();
      onDataChanged();
      notify(`Logged ${name.trim()} in pantry`);
    } catch (err) {
      notify(err.message, true);
    } finally {
      setSubmitting(false);
    }
  };

  const handleAdjust = async (item, delta) => {
    try {
      const updated = await api.adjustInventoryItem(kitchen.id, item.id, delta);
      setItems((prev) => prev.map((x) => (x.id === item.id ? updated : x)));
      if (showLogs) fetchLogs();
      onDataChanged();
    } catch (err) {
      notify(err.message, true);
    }
  };

  const handleDelete = async (item) => {
    try {
      await api.deleteInventoryItem(kitchen.id, item.id);
      setItems((prev) => prev.filter((x) => x.id !== item.id));
      if (showLogs) fetchLogs();
      onDataChanged();
      notify(`Removed ${item.name}`);
    } catch (err) {
      notify(err.message, true);
    }
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    if (!editing) return;
    try {
      const updated = await api.updateInventoryItem(kitchen.id, editing.id, {
        name: editing.name.trim(),
        quantity: Number(editing.quantity),
        unit: editing.unit,
        category: editing.category,
        location: editing.location,
        expires_on: editing.expires_on || null,
        clear_expires_on: !editing.expires_on,
        notes: editing.notes,
      });
      setItems((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      setEditing(null);
      if (showLogs) fetchLogs();
      onDataChanged();
      notify('Item updated');
    } catch (err) {
      notify(err.message, true);
    }
  };

  const handleSeedSample = async () => {
    try {
      const res = await api.seedSampleKitchen(kitchen.id);
      await fetchInventory();
      onDataChanged();
      notify(`Loaded ${res.added_items} starter groceries and ${res.added_recipes} recipes`);
    } catch (err) {
      notify(err.message, true);
    }
  };

  const activeCount = items.filter((i) => i.quantity > 0).length;
  const expiringCount = items.filter((i) => {
    const b = expiryBadge(i.expires_on);
    return b && (b.tone === 'tag-danger' || b.tone === 'tag-terra');
  }).length;

  return (
    <section>
      <div className="page-header">
        <div>
          <h1 className="page-title">Pantry &amp; Inventory</h1>
          <p className="page-subtitle">
            {activeCount} in stock
            {expiringCount > 0 ? ` · ${expiringCount} expiring soon` : ''} · Shared with{' '}
            {kitchen.member_count} {kitchen.member_count === 1 ? 'person' : 'family members'}
          </p>
        </div>

        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button
            id="btn-toggle-activity"
            type="button"
            className={`btn btn-sm ${showLogs ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setShowLogs((v) => !v)}
          >
            <History size={15} />
            Activity Log
          </button>
        </div>
      </div>

      {/* Quick Add Grocery Form */}
      {canEdit && (
        <form onSubmit={handleQuickAdd} className="surface surface-padded" style={{ marginBottom: '1.1rem' }}>
          <div className="quick-add-grid">
            <div className="span-full-tablet span-full-mobile">
              <label className="field-label" htmlFor="inv-add-name">
                Log bought or on-hand grocery
              </label>
              <input
                id="inv-add-name"
                className="input"
                placeholder="e.g. Chicken Breast, Tomatoes, Soy Sauce..."
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>

            <div>
              <label className="field-label" htmlFor="inv-add-qty">
                Qty
              </label>
              <input
                id="inv-add-qty"
                className="input tabular"
                type="number"
                min="0.05"
                step="any"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                required
              />
            </div>

            <div>
              <label className="field-label" htmlFor="inv-add-unit">
                Unit
              </label>
              <select
                id="inv-add-unit"
                className="select"
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
              >
                {UNITS.map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="field-label" htmlFor="inv-add-loc">
                Storage
              </label>
              <select
                id="inv-add-loc"
                className="select"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              >
                {LOCATIONS.map((loc) => (
                  <option key={loc} value={loc}>
                    {loc}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="field-label" htmlFor="inv-add-cat">
                Category
              </label>
              <select
                id="inv-add-cat"
                className="select"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                <option value="Other">Auto-detect</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div className="span-full-mobile">
              <label className="field-label" htmlFor="inv-add-exp">
                Expires (optional)
              </label>
              <input
                id="inv-add-exp"
                className="input"
                type="date"
                value={expiresOn}
                onChange={(e) => setExpiresOn(e.target.value)}
              />
            </div>

            <button
              id="btn-add-inventory"
              type="submit"
              className="btn btn-primary span-full-tablet span-full-mobile"
              disabled={submitting || !name.trim()}
              style={{ height: 42 }}
            >
              <Plus size={16} />
              Log Item
            </button>
          </div>
        </form>
      )}

      {/* Activity Drawer */}
      {showLogs && (
        <div className="surface surface-padded" style={{ marginBottom: '1.1rem', background: 'var(--bg-elevated)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.65rem' }}>
            <h3 style={{ fontSize: '1.05rem' }}>Recent Kitchen Activity</h3>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowLogs(false)}>
              Hide
            </button>
          </div>
          {logs.length === 0 ? (
            <p style={{ color: 'var(--ink-muted)', fontSize: '0.86rem' }}>No updates logged yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', maxHeight: 200, overflowY: 'auto' }}>
              {logs.map((log) => (
                <div
                  key={log.id}
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    gap: '0.75rem',
                    fontSize: '0.84rem',
                    paddingBottom: '0.35rem',
                    borderBottom: '1px dashed var(--border-hairline)',
                  }}
                >
                  <span>
                    <strong>{log.actor_name || 'Someone'}</strong> {log.action}{' '}
                    <strong>{log.item_name}</strong>
                    {log.delta !== null && (
                      <span className="tabular" style={{ color: 'var(--herb-700)', marginLeft: 6 }}>
                        ({log.delta > 0 ? '+' : ''}
                        {log.delta} {log.unit})
                      </span>
                    )}
                    {log.note && <span style={{ color: 'var(--ink-muted)' }}> — {log.note}</span>}
                  </span>
                  <span style={{ color: 'var(--ink-muted)', whiteSpace: 'nowrap' }}>
                    {relativeTime(log.created_at)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Filters & Search Toolbar */}
      <div className="toolbar">
        <div className="pill-row">
          {['All', ...LOCATIONS].map((loc) => (
            <button
              key={loc}
              type="button"
              className={`pill ${locationFilter === loc ? 'active' : ''}`}
              onClick={() => setLocationFilter(loc)}
            >
              {loc}
            </button>
          ))}
          <button
            type="button"
            className={`pill ${expiringOnly ? 'active' : ''}`}
            onClick={() => setExpiringOnly((v) => !v)}
          >
            <Clock size={13} style={{ verticalAlign: '-2px', marginRight: 4 }} />
            Expiring Soon
          </button>
        </div>

        <div className="toolbar-filters">
          <select
            aria-label="Filter by category"
            className="select toolbar-select"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
          >
            <option value="All">All Categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <div className="search-box">
            <Search size={15} />
            <input
              id="input-search-inventory"
              className="input"
              placeholder="Search pantry..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>
      </div>

      {/* Inventory Table/List */}
      <div className="surface" style={{ overflow: 'hidden' }}>
        {loading ? (
          <div className="empty-state">Loading pantry...</div>
        ) : items.length === 0 ? (
          <div className="empty-state">
            <Package size={36} style={{ color: 'var(--ink-muted)', marginBottom: '0.65rem' }} />
            <h3>Your pantry is empty</h3>
            <p style={{ maxWidth: 420, margin: '0 auto 1.15rem', fontSize: '0.92rem' }}>
              Log the groceries you have on hand above, or load a starter pantry &amp; sample recipes
              to try dish brainstorming and shopping calculations right away.
            </p>
            {canEdit && !search && locationFilter === 'All' && categoryFilter === 'All' && !expiringOnly && (
              <button
                id="btn-load-sample"
                type="button"
                className="btn btn-primary"
                onClick={handleSeedSample}
              >
                <Sparkles size={15} />
                Load Sample Pantry &amp; Recipes
              </button>
            )}
          </div>
        ) : (
          <div className="inventory-list">
            {items.map((item) => {
              const exp = expiryBadge(item.expires_on);
              const step = stepAmountForUnit(item.unit);
              return (
                <div
                  key={item.id}
                  className={`inventory-row ${item.quantity <= 0 ? 'depleted' : ''}`}
                >
                  <div className="inv-main">
                    <div className="item-title">
                      <span>{item.name}</span>
                      {item.quantity <= 0 && <span className="tag tag-danger">Out of stock</span>}
                      {exp && <span className={`tag ${exp.tone}`}>{exp.label}</span>}
                    </div>
                    <div className="item-meta">
                      {item.notes && <span>{item.notes} · </span>}
                      Updated {relativeTime(item.updated_at)}
                      {item.updated_by_name ? ` by ${item.updated_by_name}` : ''}
                    </div>
                  </div>

                  <div className="row-tags chip-wrap">
                    <span className="tag tag-green">{item.location}</span>
                    <span className="tag">{item.category}</span>
                  </div>

                  <div className="inv-stepper">
                    {canEdit ? (
                      <div className="stepper" aria-label={`Adjust quantity for ${item.name}`}>
                        <button
                          type="button"
                          onClick={() => handleAdjust(item, -step)}
                          disabled={item.quantity <= 0}
                          title={`Decrease by ${step} ${item.unit}`}
                        >
                          <Minus size={14} />
                        </button>
                        <span className="stepper-val tabular">{formatQty(item.quantity, item.unit)}</span>
                        <button
                          type="button"
                          onClick={() => handleAdjust(item, step)}
                          title={`Increase by ${step} ${item.unit}`}
                        >
                          <Plus size={14} />
                        </button>
                      </div>
                    ) : (
                      <span className="tabular" style={{ fontWeight: 700 }}>
                        {formatQty(item.quantity, item.unit)}
                      </span>
                    )}
                  </div>

                  {canEdit && (
                    <div className="inv-actions">
                      <button
                        type="button"
                        className="btn btn-ghost btn-icon"
                        onClick={() => setEditing({ ...item, expires_on: item.expires_on || '' })}
                        title="Edit item"
                        aria-label={`Edit ${item.name}`}
                      >
                        <Edit3 size={15} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger-ghost btn-icon"
                        onClick={() => handleDelete(item)}
                        title="Remove item"
                        aria-label={`Remove ${item.name}`}
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Edit Item Modal */}
      {editing && (
        <div className="modal-backdrop" onClick={() => setEditing(null)}>
          <div className="modal-panel" style={{ maxWidth: 480 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2 style={{ fontSize: '1.35rem' }}>Edit Inventory Item</h2>
              <button type="button" className="btn btn-ghost btn-icon" onClick={() => setEditing(null)}>
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleSaveEdit} style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
              <div>
                <label className="field-label">Item Name</label>
                <input
                  className="input"
                  value={editing.name}
                  onChange={(e) => setEditing({ ...editing, name: e.target.value })}
                  required
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.7rem' }}>
                <div>
                  <label className="field-label">Quantity</label>
                  <input
                    className="input tabular"
                    type="number"
                    min="0"
                    step="any"
                    value={editing.quantity}
                    onChange={(e) => setEditing({ ...editing, quantity: e.target.value })}
                    required
                  />
                </div>
                <div>
                  <label className="field-label">Unit</label>
                  <select
                    className="select"
                    value={editing.unit}
                    onChange={(e) => setEditing({ ...editing, unit: e.target.value })}
                  >
                    {UNITS.map((u) => (
                      <option key={u} value={u}>
                        {u}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.7rem' }}>
                <div>
                  <label className="field-label">Location</label>
                  <select
                    className="select"
                    value={editing.location}
                    onChange={(e) => setEditing({ ...editing, location: e.target.value })}
                  >
                    {LOCATIONS.map((loc) => (
                      <option key={loc} value={loc}>
                        {loc}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label">Category</label>
                  <select
                    className="select"
                    value={editing.category}
                    onChange={(e) => setEditing({ ...editing, category: e.target.value })}
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="field-label">Expiry Date</label>
                <input
                  className="input"
                  type="date"
                  value={editing.expires_on || ''}
                  onChange={(e) => setEditing({ ...editing, expires_on: e.target.value })}
                />
              </div>

              <div>
                <label className="field-label">Notes</label>
                <input
                  className="input"
                  placeholder="e.g. Organic, opened Monday..."
                  value={editing.notes}
                  onChange={(e) => setEditing({ ...editing, notes: e.target.value })}
                />
              </div>

              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setEditing(null)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary">
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}
