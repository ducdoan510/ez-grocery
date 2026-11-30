import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  Check,
  CheckCircle2,
  Clock,
  Edit3,
  Plus,
  Search,
  ShoppingBasket,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { UNITS, formatQty } from '../utils/format';

const EMPTY_RECIPE_FORM = {
  id: null,
  title: '',
  description: '',
  instructions: '',
  servings: 2,
  prep_minutes: 25,
  tagsText: '',
  ingredients: [{ name: '', quantity: '1', unit: 'pcs', optional: false }],
};

export default function RecipesView({ kitchen, onDataChanged, onGoToShopping, notify }) {
  const [recipes, setRecipes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // Multi-select for combined shopping diff
  const [selectedIds, setSelectedIds] = useState([]);

  // Create / Edit modal
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState(EMPTY_RECIPE_FORM);
  const [saving, setSaving] = useState(false);

  // Recipe Detail / Pantry Check Modal
  const [diffModal, setDiffModal] = useState(null); // { selections: [{recipe, multiplier}], diff, loading }

  const canEdit = kitchen?.role === 'owner' || kitchen?.role === 'editor';

  const fetchRecipes = async () => {
    if (!kitchen) return;
    try {
      const data = await api.listRecipes(kitchen.id, { search: search.trim() });
      setRecipes(data);
    } catch (err) {
      notify(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setLoading(true);
    setSelectedIds([]);
    fetchRecipes();
  }, [kitchen?.id]);

  useEffect(() => {
    const timer = setTimeout(fetchRecipes, 180);
    return () => clearTimeout(timer);
  }, [search]);

  const openNewForm = () => {
    setForm({
      ...EMPTY_RECIPE_FORM,
      ingredients: [{ name: '', quantity: '1', unit: 'pcs', optional: false }],
    });
    setFormOpen(true);
  };

  const openEditForm = (rec) => {
    setForm({
      id: rec.id,
      title: rec.title,
      description: rec.description || '',
      instructions: rec.instructions || '',
      servings: rec.servings,
      prep_minutes: rec.prep_minutes,
      tagsText: (rec.tags || []).join(', '),
      ingredients: rec.ingredients.map((i) => ({
        name: i.name,
        quantity: String(i.quantity),
        unit: i.unit,
        optional: Boolean(i.optional),
      })),
    });
    setFormOpen(true);
  };

  const handleSaveRecipe = async (e) => {
    e.preventDefault();
    const cleanedIngredients = form.ingredients
      .filter((i) => i.name.trim() && Number(i.quantity) > 0)
      .map((i) => ({
        name: i.name.trim(),
        quantity: Number(i.quantity),
        unit: i.unit,
        optional: Boolean(i.optional),
      }));

    if (!form.title.trim() || cleanedIngredients.length === 0) {
      notify('Add a title and at least one ingredient', true);
      return;
    }

    const payload = {
      title: form.title.trim(),
      description: form.description.trim(),
      instructions: form.instructions.trim(),
      servings: Math.max(1, Number(form.servings) || 2),
      prep_minutes: Math.max(1, Number(form.prep_minutes) || 25),
      tags: form.tagsText
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean),
      ingredients: cleanedIngredients,
    };

    setSaving(true);
    try {
      if (form.id) {
        await api.updateRecipe(kitchen.id, form.id, payload);
        notify('Recipe updated');
      } else {
        await api.createRecipe(kitchen.id, payload);
        notify('Recipe saved');
      }
      setFormOpen(false);
      await fetchRecipes();
      onDataChanged();
    } catch (err) {
      notify(err.message, true);
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteRecipe = async (rec) => {
    try {
      await api.deleteRecipe(kitchen.id, rec.id);
      setSelectedIds((prev) => prev.filter((id) => id !== rec.id));
      await fetchRecipes();
      onDataChanged();
      notify(`Deleted "${rec.title}"`);
    } catch (err) {
      notify(err.message, true);
    }
  };

  const runShoppingDiff = async (selections) => {
    setDiffModal({ selections, diff: null, loading: true });
    try {
      const diff = await api.checkRecipesShopping(
        kitchen.id,
        selections.map((s) => ({ recipe_id: s.recipe.id, multiplier: s.multiplier }))
      );
      setDiffModal({ selections, diff, loading: false });
    } catch (err) {
      setDiffModal(null);
      notify(err.message, true);
    }
  };

  const updateSelectionMultiplier = async (recipeId, newMult) => {
    if (!diffModal) return;
    const clamped = Math.max(0.5, Math.min(10, Number(newMult) || 1));
    const updated = diffModal.selections.map((s) =>
      s.recipe.id === recipeId ? { ...s, multiplier: clamped } : s
    );
    await runShoppingDiff(updated);
  };

  const handleAddShortfallToShopping = async () => {
    if (!diffModal?.diff) return;
    const itemsToAdd = diffModal.diff.items
      .filter((i) => i.status !== 'in_stock' && i.buy_quantity > 0)
      .map((i) => ({
        name: i.name,
        quantity: i.buy_quantity,
        unit: i.buy_unit,
        category: i.category,
        source_recipe_title: i.recipe_titles.join(', '),
        notes: i.status === 'unit_mismatch' || i.status === 'need_more' ? i.note : '',
      }));

    if (itemsToAdd.length === 0) {
      notify('Everything is already covered by your pantry!');
      return;
    }

    try {
      await api.bulkAddShopping(kitchen.id, itemsToAdd);
      onDataChanged();
      setDiffModal(null);
      setSelectedIds([]);
      notify(`Added ${itemsToAdd.length} needed items to Shopping List`);
    } catch (err) {
      notify(err.message, true);
    }
  };

  const toggleSelect = (id) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <section>
      <div className="page-header">
        <div>
          <h1 className="page-title">Saved Recipes</h1>
          <p className="page-subtitle">
            Save household favorites and compare ingredients against your pantry before shopping.
          </p>
        </div>

        <div style={{ display: 'flex', gap: '0.6rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <div className="search-box">
            <Search size={15} />
            <input
              id="input-search-recipes"
              className="input"
              placeholder="Search recipes or ingredients..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          {canEdit && (
            <button id="btn-new-recipe" type="button" className="btn btn-primary" onClick={openNewForm}>
              <Plus size={16} />
              New Recipe
            </button>
          )}
        </div>
      </div>

      {loading ? (
        <div className="surface empty-state">Loading recipes...</div>
      ) : recipes.length === 0 ? (
        <div className="surface empty-state">
          <BookOpen size={36} style={{ color: 'var(--ink-muted)', marginBottom: '0.65rem' }} />
          <h3>No saved recipes yet</h3>
          <p style={{ maxWidth: 430, margin: '0 auto 1.15rem', fontSize: '0.92rem' }}>
            Add your own family recipes here, or save ideas directly from the Brainstorm tab.
          </p>
          {canEdit && (
            <button type="button" className="btn btn-primary" onClick={openNewForm}>
              <Plus size={15} />
              Save Your First Recipe
            </button>
          )}
        </div>
      ) : (
        <div className="card-grid">
          {recipes.map((rec) => {
            const isSelected = selectedIds.includes(rec.id);
            return (
              <article key={rec.id} className={`recipe-card ${isSelected ? 'selected' : ''}`}>
                <div className="recipe-card-head">
                  <div style={{ flex: 1 }}>
                    <h2 className="recipe-title">{rec.title}</h2>
                    <div
                      style={{
                        display: 'flex',
                        gap: '0.85rem',
                        color: 'var(--ink-muted)',
                        fontSize: '0.81rem',
                        marginTop: '0.3rem',
                      }}
                    >
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                        <Clock size={13} /> {rec.prep_minutes}m
                      </span>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                        <Users size={13} /> {rec.servings} servings
                      </span>
                    </div>
                  </div>

                  <button
                    type="button"
                    className={`check-btn ${isSelected ? 'checked' : ''}`}
                    onClick={() => toggleSelect(rec.id)}
                    title="Select for combined shopping calculation"
                    aria-label={`Select ${rec.title} for meal plan`}
                  >
                    {isSelected && <Check size={14} />}
                  </button>
                </div>

                {rec.description && (
                  <p style={{ color: 'var(--ink-secondary)', fontSize: '0.89rem' }}>{rec.description}</p>
                )}

                {/* Pantry Readiness Bar */}
                <div>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      fontSize: '0.8rem',
                      fontWeight: 600,
                      marginBottom: '0.3rem',
                    }}
                  >
                    <span style={{ color: rec.match_percent === 100 ? 'var(--herb-700)' : 'var(--ink-secondary)' }}>
                      {rec.matched_count} of {rec.required_count} ingredients in pantry
                    </span>
                    <span className="tabular">{rec.match_percent}%</span>
                  </div>
                  <div className="match-bar-track">
                    <div
                      className={`match-bar-fill ${rec.match_percent < 100 ? 'partial' : ''}`}
                      style={{ width: `${rec.match_percent}%` }}
                    />
                  </div>
                </div>

                {/* Ingredient preview */}
                <div className="chip-wrap">
                  {rec.ingredients.slice(0, 6).map((ing) => (
                    <span key={ing.id} className="tag">
                      {ing.name} ({formatQty(ing.quantity, ing.unit)})
                    </span>
                  ))}
                  {rec.ingredients.length > 6 && (
                    <span className="tag">+{rec.ingredients.length - 6} more</span>
                  )}
                </div>

                {rec.tags?.length > 0 && (
                  <div className="chip-wrap">
                    {rec.tags.map((t) => (
                      <span key={t} className="tag tag-green">
                        {t}
                      </span>
                    ))}
                  </div>
                )}

                <div className="recipe-card-foot">
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => runShoppingDiff([{ recipe: rec, multiplier: 1 }])}
                  >
                    <ShoppingBasket size={14} />
                    Check Pantry &amp; Shop
                  </button>

                  {canEdit && (
                    <div style={{ display: 'flex', gap: '0.2rem' }}>
                      <button
                        type="button"
                        className="btn btn-ghost btn-icon"
                        onClick={() => openEditForm(rec)}
                        title="Edit recipe"
                      >
                        <Edit3 size={15} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger-ghost btn-icon"
                        onClick={() => handleDeleteRecipe(rec)}
                        title="Delete recipe"
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Multi-Recipe Meal Plan Sticky Bar */}
      {selectedIds.length > 0 && (
        <div className="action-bar">
          <div>
            <strong>{selectedIds.length}</strong> {selectedIds.length === 1 ? 'recipe' : 'recipes'}{' '}
            selected — calculate combined groceries needed on top of your pantry.
          </div>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button
              type="button"
              className="btn btn-sm"
              style={{ background: 'rgba(255,255,255,0.16)', color: '#fff' }}
              onClick={() => setSelectedIds([])}
            >
              Clear
            </button>
            <button
              id="btn-calc-multi-shopping"
              type="button"
              className="btn btn-accent btn-sm"
              onClick={() => {
                const chosen = recipes
                  .filter((r) => selectedIds.includes(r.id))
                  .map((r) => ({ recipe: r, multiplier: 1 }));
                runShoppingDiff(chosen);
              }}
            >
              <ShoppingBasket size={15} />
              Calculate Combined Groceries
            </button>
          </div>
        </div>
      )}

      {/* Create / Edit Recipe Modal */}
      {formOpen && (
        <div className="modal-backdrop" onClick={() => setFormOpen(false)}>
          <div className="modal-panel" style={{ maxWidth: 680 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2 style={{ fontSize: '1.4rem' }}>{form.id ? 'Edit Recipe' : 'Save a Recipe'}</h2>
              <button type="button" className="btn btn-ghost btn-icon" onClick={() => setFormOpen(false)}>
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleSaveRecipe} style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
              <div>
                <label className="field-label" htmlFor="rec-title">
                  Recipe Title
                </label>
                <input
                  id="rec-title"
                  className="input"
                  placeholder="e.g. Weeknight Garlic Butter Chicken Pasta"
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  required
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 2fr', gap: '0.65rem' }}>
                <div>
                  <label className="field-label" htmlFor="rec-servings">
                    Servings
                  </label>
                  <input
                    id="rec-servings"
                    className="input tabular"
                    type="number"
                    min="1"
                    max="50"
                    value={form.servings}
                    onChange={(e) => setForm({ ...form, servings: e.target.value })}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="rec-prep">
                    Prep + Cook (min)
                  </label>
                  <input
                    id="rec-prep"
                    className="input tabular"
                    type="number"
                    min="1"
                    max="600"
                    value={form.prep_minutes}
                    onChange={(e) => setForm({ ...form, prep_minutes: e.target.value })}
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="rec-tags">
                    Tags (comma separated)
                  </label>
                  <input
                    id="rec-tags"
                    className="input"
                    placeholder="Weeknight, Asian, High-Protein"
                    value={form.tagsText}
                    onChange={(e) => setForm({ ...form, tagsText: e.target.value })}
                  />
                </div>
              </div>

              <div>
                <label className="field-label" htmlFor="rec-desc">
                  Short Description
                </label>
                <input
                  id="rec-desc"
                  className="input"
                  placeholder="One-line note about this dish..."
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                />
              </div>

              {/* Ingredients Builder */}
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
                  <span className="field-label" style={{ margin: 0 }}>
                    Ingredients
                  </span>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() =>
                      setForm({
                        ...form,
                        ingredients: [
                          ...form.ingredients,
                          { name: '', quantity: '1', unit: 'pcs', optional: false },
                        ],
                      })
                    }
                  >
                    <Plus size={14} /> Add Ingredient
                  </button>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                  {form.ingredients.map((ing, idx) => (
                    <div
                      key={idx}
                      style={{
                        display: 'grid',
                        gridTemplateColumns: '2fr 0.7fr 0.85fr auto auto',
                        gap: '0.45rem',
                        alignItems: 'center',
                      }}
                    >
                      <input
                        className="input"
                        placeholder="Ingredient name"
                        value={ing.name}
                        onChange={(e) => {
                          const next = [...form.ingredients];
                          next[idx] = { ...next[idx], name: e.target.value };
                          setForm({ ...form, ingredients: next });
                        }}
                        required
                      />
                      <input
                        className="input tabular"
                        type="number"
                        min="0.05"
                        step="any"
                        value={ing.quantity}
                        onChange={(e) => {
                          const next = [...form.ingredients];
                          next[idx] = { ...next[idx], quantity: e.target.value };
                          setForm({ ...form, ingredients: next });
                        }}
                        required
                      />
                      <select
                        className="select"
                        value={ing.unit}
                        onChange={(e) => {
                          const next = [...form.ingredients];
                          next[idx] = { ...next[idx], unit: e.target.value };
                          setForm({ ...form, ingredients: next });
                        }}
                      >
                        {UNITS.map((u) => (
                          <option key={u} value={u}>
                            {u}
                          </option>
                        ))}
                      </select>
                      <label style={{ fontSize: '0.78rem', display: 'flex', alignItems: 'center', gap: 4, color: 'var(--ink-secondary)' }}>
                        <input
                          type="checkbox"
                          checked={ing.optional}
                          onChange={(e) => {
                            const next = [...form.ingredients];
                            next[idx] = { ...next[idx], optional: e.target.checked };
                            setForm({ ...form, ingredients: next });
                          }}
                        />
                        Opt
                      </label>
                      <button
                        type="button"
                        className="btn btn-danger-ghost btn-icon"
                        disabled={form.ingredients.length <= 1}
                        onClick={() => {
                          const next = form.ingredients.filter((_, i) => i !== idx);
                          setForm({ ...form, ingredients: next });
                        }}
                        aria-label="Remove ingredient"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <label className="field-label" htmlFor="rec-inst">
                  Cooking Steps / Notes
                </label>
                <textarea
                  id="rec-inst"
                  className="textarea"
                  placeholder="1. Boil pasta...&#10;2. Sear chicken..."
                  value={form.instructions}
                  onChange={(e) => setForm({ ...form, instructions: e.target.value })}
                />
              </div>

              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setFormOpen(false)}>
                  Cancel
                </button>
                <button id="btn-save-recipe" type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? 'Saving...' : form.id ? 'Update Recipe' : 'Save Recipe'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Recipe-vs-Inventory Gap Modal */}
      {diffModal && (
        <div className="modal-backdrop" onClick={() => setDiffModal(null)}>
          <div className="modal-panel" style={{ maxWidth: 680 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <h2 style={{ fontSize: '1.4rem' }}>What You Need to Buy</h2>
                <p style={{ color: 'var(--ink-secondary)', fontSize: '0.88rem', marginTop: '0.2rem' }}>
                  Automatically compared against your current pantry inventory.
                </p>
              </div>
              <button type="button" className="btn btn-ghost btn-icon" onClick={() => setDiffModal(null)}>
                <X size={18} />
              </button>
            </div>

            {/* Selected recipes & servings multiplier */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', marginBottom: '1rem' }}>
              {diffModal.selections.map((sel) => (
                <div
                  key={sel.recipe.id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '0.75rem',
                    padding: '0.6rem 0.85rem',
                    background: 'var(--bg-subtle)',
                    borderRadius: 'var(--radius-sm)',
                  }}
                >
                  <div>
                    <strong>{sel.recipe.title}</strong>
                    <div style={{ fontSize: '0.79rem', color: 'var(--ink-muted)' }}>
                      Base {sel.recipe.servings} servings →{' '}
                      <strong className="tabular">{Math.round(sel.recipe.servings * sel.multiplier)}</strong>{' '}
                      servings
                    </div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                    {[0.5, 1, 2, 3].map((mult) => (
                      <button
                        key={mult}
                        type="button"
                        className={`pill ${sel.multiplier === mult ? 'active' : ''}`}
                        style={{ padding: '0.22rem 0.55rem', fontSize: '0.78rem' }}
                        onClick={() => updateSelectionMultiplier(sel.recipe.id, mult)}
                      >
                        {mult}x
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            {/* Single recipe instructions preview */}
            {diffModal.selections.length === 1 && diffModal.selections[0].recipe.instructions && (
              <details
                style={{
                  marginBottom: '1rem',
                  padding: '0.65rem 0.9rem',
                  borderRadius: 'var(--radius-sm)',
                  border: '1px solid var(--border-hairline)',
                  fontSize: '0.87rem',
                }}
              >
                <summary style={{ cursor: 'pointer', fontWeight: 600 }}>View Cooking Instructions</summary>
                <pre
                  style={{
                    whiteSpace: 'pre-wrap',
                    fontFamily: 'inherit',
                    margin: '0.6rem 0 0',
                    color: 'var(--ink-secondary)',
                    lineHeight: 1.55,
                  }}
                >
                  {diffModal.selections[0].recipe.instructions}
                </pre>
              </details>
            )}

            {diffModal.loading ? (
              <div className="empty-state">Calculating pantry gap...</div>
            ) : diffModal.diff ? (
              <>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.85rem' }}>
                  <span className="tag tag-green">{diffModal.diff.in_stock_count} in stock</span>
                  <span className="tag tag-terra">{diffModal.diff.need_to_buy_count} to buy</span>
                  {diffModal.diff.unit_mismatch_count > 0 && (
                    <span className="tag tag-amber">
                      {diffModal.diff.unit_mismatch_count} unit check
                    </span>
                  )}
                </div>

                <div className="surface" style={{ overflow: 'hidden' }}>
                  {diffModal.diff.items.map((item, idx) => (
                    <div
                      key={`${item.normalized_name}-${idx}`}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: '0.85rem',
                        padding: '0.72rem 0.95rem',
                        borderBottom: '1px solid var(--border-hairline)',
                      }}
                    >
                      <div>
                        <div style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                          {item.status === 'in_stock' ? (
                            <CheckCircle2 size={15} style={{ color: 'var(--herb-600)' }} />
                          ) : item.status === 'unit_mismatch' ? (
                            <AlertTriangle size={15} style={{ color: 'var(--amber-700)' }} />
                          ) : (
                            <ShoppingBasket size={15} style={{ color: 'var(--terra-600)' }} />
                          )}
                          <span>{item.name}</span>
                          {item.optional && <span className="tag">optional</span>}
                        </div>
                        <div style={{ fontSize: '0.8rem', color: 'var(--ink-muted)', marginTop: 2 }}>
                          {item.note}
                        </div>
                      </div>

                      <div style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                        {item.status === 'in_stock' ? (
                          <span className="tag tag-green">In Pantry</span>
                        ) : (
                          <span
                            className={`tag tabular ${
                              item.status === 'unit_mismatch' ? 'tag-amber' : 'tag-terra'
                            }`}
                          >
                            Buy {formatQty(item.buy_quantity, item.buy_unit)}
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                <div className="modal-footer">
                  <button type="button" className="btn btn-secondary" onClick={() => setDiffModal(null)}>
                    Close
                  </button>
                  {canEdit &&
                    diffModal.diff.need_to_buy_count + diffModal.diff.unit_mismatch_count > 0 && (
                      <button
                        id="btn-add-diff-to-shopping"
                        type="button"
                        className="btn btn-primary"
                        onClick={handleAddShortfallToShopping}
                      >
                        <ShoppingBasket size={15} />
                        Add Needed to Shopping List
                      </button>
                    )}
                  {diffModal.diff.need_to_buy_count + diffModal.diff.unit_mismatch_count === 0 && (
                    <button type="button" className="btn btn-primary" onClick={onGoToShopping}>
                      All Set — View Shopping List
                    </button>
                  )}
                </div>
              </>
            ) : null}
          </div>
        </div>
      )}
    </section>
  );
}
