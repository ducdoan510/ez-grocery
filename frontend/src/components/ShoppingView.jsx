import { useEffect, useMemo, useState } from 'react';
import { ArrowRight, Check, PackagePlus, Plus, ShoppingBasket, Trash2 } from 'lucide-react';
import { api } from '../api/client';
import { CATEGORIES, UNITS, formatQty } from '../utils/format';

export default function ShoppingView({ kitchen, onDataChanged, notify }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);

  // Manual quick add
  const [name, setName] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [unit, setUnit] = useState('pcs');
  const [category, setCategory] = useState('Other');
  const [busy, setBusy] = useState(false);

  const canEdit = kitchen?.role === 'owner' || kitchen?.role === 'editor';

  const fetchShopping = async () => {
    if (!kitchen) return;
    try {
      const data = await api.listShopping(kitchen.id);
      setItems(data);
    } catch (err) {
      notify(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setLoading(true);
    fetchShopping();
  }, [kitchen?.id]);

  const handleAdd = async (e) => {
    e.preventDefault();
    if (!name.trim() || Number(quantity) <= 0) return;
    setBusy(true);
    try {
      await api.addShoppingItem(kitchen.id, {
        name: name.trim(),
        quantity: Number(quantity),
        unit,
        category,
      });
      setName('');
      setQuantity('1');
      await fetchShopping();
      onDataChanged();
    } catch (err) {
      notify(err.message, true);
    } finally {
      setBusy(false);
    }
  };

  const handleToggleCheck = async (item) => {
    if (!canEdit) return;
    try {
      const updated = await api.updateShoppingItem(kitchen.id, item.id, {
        checked: !item.checked,
      });
      setItems((prev) => prev.map((x) => (x.id === item.id ? updated : x)));
      onDataChanged();
    } catch (err) {
      notify(err.message, true);
    }
  };

  const handleDelete = async (item) => {
    try {
      await api.deleteShoppingItem(kitchen.id, item.id);
      setItems((prev) => prev.filter((x) => x.id !== item.id));
      onDataChanged();
    } catch (err) {
      notify(err.message, true);
    }
  };

  const handleMoveCheckedToPantry = async () => {
    setBusy(true);
    try {
      const res = await api.moveCheckedToInventory(kitchen.id);
      await fetchShopping();
      onDataChanged();
      notify(`Moved ${res.moved_count} purchased items into your pantry!`);
    } catch (err) {
      notify(err.message, true);
    } finally {
      setBusy(false);
    }
  };

  const handleClearChecked = async () => {
    setBusy(true);
    try {
      await api.clearCheckedShopping(kitchen.id);
      await fetchShopping();
      onDataChanged();
      notify('Cleared checked items');
    } catch (err) {
      notify(err.message, true);
    } finally {
      setBusy(false);
    }
  };

  const { groupedUnchecked, checkedItems } = useMemo(() => {
    const groups = {};
    const checked = [];
    for (const item of items) {
      if (item.checked) {
        checked.push(item);
      } else {
        const cat = item.category || 'Other';
        if (!groups[cat]) groups[cat] = [];
        groups[cat].push(item);
      }
    }
    return { groupedUnchecked: Object.entries(groups), checkedItems: checked };
  }, [items]);

  const uncheckedCount = items.length - checkedItems.length;

  return (
    <section>
      <div className="page-header">
        <div>
          <h1 className="page-title">Shopping List</h1>
          <p className="page-subtitle">
            {uncheckedCount} left to buy
            {checkedItems.length > 0 ? ` · ${checkedItems.length} in cart` : ''} · Check items off
            at the store, then move them straight into your pantry.
          </p>
        </div>
      </div>

      {canEdit && (
        <form onSubmit={handleAdd} className="surface surface-padded" style={{ marginBottom: '1.25rem' }}>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: '2.2fr 0.7fr 0.85fr 1fr auto',
              gap: '0.6rem',
              alignItems: 'end',
            }}
          >
            <div>
              <label className="field-label" htmlFor="shop-add-name">
                Add grocery to buy
              </label>
              <input
                id="shop-add-name"
                className="input"
                placeholder="e.g. Parmesan, Fresh Basil, Honey..."
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>

            <div>
              <label className="field-label" htmlFor="shop-add-qty">
                Qty
              </label>
              <input
                id="shop-add-qty"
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
              <label className="field-label" htmlFor="shop-add-unit">
                Unit
              </label>
              <select
                id="shop-add-unit"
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
              <label className="field-label" htmlFor="shop-add-cat">
                Aisle
              </label>
              <select
                id="shop-add-cat"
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

            <button
              id="btn-add-shopping"
              type="submit"
              className="btn btn-primary"
              disabled={busy || !name.trim()}
              style={{ height: 40 }}
            >
              <Plus size={16} />
              Add
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="surface empty-state">Loading shopping list...</div>
      ) : items.length === 0 ? (
        <div className="surface empty-state">
          <ShoppingBasket size={36} style={{ color: 'var(--ink-muted)', marginBottom: '0.65rem' }} />
          <h3>Your shopping list is clear</h3>
          <p style={{ maxWidth: 440, margin: '0 auto', fontSize: '0.92rem' }}>
            Pick a recipe in <strong>Recipes</strong> and click <strong>Check Pantry &amp; Shop</strong>{' '}
            to log only what you need on top of your current inventory.
          </p>
        </div>
      ) : (
        <>
          {groupedUnchecked.map(([aisle, aisleItems]) => (
            <div key={aisle} className="aisle-section">
              <h2 className="aisle-heading">{aisle}</h2>
              <div className="surface" style={{ overflow: 'hidden' }}>
                {aisleItems.map((item) => (
                  <div key={item.id} className="shopping-row">
                    <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem', flex: 1 }}>
                      <button
                        type="button"
                        className="check-btn"
                        disabled={!canEdit}
                        onClick={() => handleToggleCheck(item)}
                        aria-label={`Mark ${item.name} bought`}
                        style={{ marginTop: 2 }}
                      />
                      <div>
                        <div className="shopping-name" style={{ fontWeight: 600 }}>
                          {item.name}
                        </div>
                        <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', marginTop: '0.2rem' }}>
                          {item.source_recipe_title && (
                            <span className="tag tag-green">For: {item.source_recipe_title}</span>
                          )}
                          {item.pantry_have_summary && (
                            <span className="tag">In pantry: {item.pantry_have_summary}</span>
                          )}
                          {item.notes && (
                            <span style={{ fontSize: '0.79rem', color: 'var(--ink-muted)' }}>
                              {item.notes}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                      <span className="tag tag-terra tabular" style={{ fontSize: '0.84rem' }}>
                        {formatQty(item.quantity, item.unit)}
                      </span>
                      {canEdit && (
                        <button
                          type="button"
                          className="btn btn-danger-ghost btn-icon"
                          onClick={() => handleDelete(item)}
                          aria-label={`Remove ${item.name}`}
                        >
                          <Trash2 size={15} />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}

          {checkedItems.length > 0 && (
            <div className="aisle-section" style={{ marginTop: '1.5rem' }}>
              <h2 className="aisle-heading">In Cart / Checked ({checkedItems.length})</h2>
              <div className="surface" style={{ overflow: 'hidden' }}>
                {checkedItems.map((item) => (
                  <div key={item.id} className="shopping-row checked">
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flex: 1 }}>
                      <button
                        type="button"
                        className="check-btn checked"
                        disabled={!canEdit}
                        onClick={() => handleToggleCheck(item)}
                        aria-label={`Uncheck ${item.name}`}
                      >
                        <Check size={14} />
                      </button>
                      <span className="shopping-name" style={{ fontWeight: 500 }}>
                        {item.name}
                      </span>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                      <span className="tag tabular">{formatQty(item.quantity, item.unit)}</span>
                      {canEdit && (
                        <button
                          type="button"
                          className="btn btn-danger-ghost btn-icon"
                          onClick={() => handleDelete(item)}
                          aria-label={`Remove ${item.name}`}
                        >
                          <Trash2 size={15} />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {canEdit && checkedItems.length > 0 && (
            <div className="action-bar">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem' }}>
                <PackagePlus size={18} />
                <span>
                  Done shopping? Move <strong>{checkedItems.length}</strong> checked{' '}
                  {checkedItems.length === 1 ? 'item' : 'items'} straight into your Pantry.
                </span>
              </div>
              <div style={{ display: 'flex', gap: '0.5rem' }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ background: 'rgba(255,255,255,0.16)', color: '#fff' }}
                  disabled={busy}
                  onClick={handleClearChecked}
                >
                  Clear Only
                </button>
                <button
                  id="btn-move-checked-to-pantry"
                  type="button"
                  className="btn btn-accent btn-sm"
                  disabled={busy}
                  onClick={handleMoveCheckedToPantry}
                >
                  Move to Pantry <ArrowRight size={14} />
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
