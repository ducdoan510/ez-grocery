import { useEffect, useState } from 'react';
import {
  BookmarkPlus,
  ChefHat,
  Clock,
  Flame,
  ShoppingBasket,
  Sparkles,
  Users,
  Wand2,
} from 'lucide-react';
import { api } from '../api/client';
import { formatQty } from '../utils/format';

export default function BrainstormView({ kitchen, authConfig, onDataChanged, notify }) {
  const [mode, setMode] = useState('offline'); // 'offline' | 'ai'
  const [sourceFilter, setSourceFilter] = useState('all');
  const [prioritizeExpiring, setPrioritizeExpiring] = useState(true);
  const [maxMissing, setMaxMissing] = useState('');
  const [loading, setLoading] = useState(true);

  const [result, setResult] = useState({
    dishes: [],
    inventory_count: 0,
    expiring_soon_items: [],
    ai_providers: [],
  });

  // AI Chef state
  const [aiPrompt, setAiPrompt] = useState('');
  const [aiResult, setAiResult] = useState(null);
  const [aiBusy, setAiBusy] = useState(false);

  const [expandedId, setExpandedId] = useState(null);
  const canEdit = kitchen?.role === 'owner' || kitchen?.role === 'editor';
  const aiAvailable = (authConfig?.ai_providers?.length || result.ai_providers?.length || 0) > 0;

  const fetchOffline = async () => {
    if (!kitchen) return;
    setLoading(true);
    try {
      const data = await api.brainstormOffline(kitchen.id, {
        source: sourceFilter,
        prioritize_expiring: prioritizeExpiring,
        max_missing: maxMissing === '' ? undefined : maxMissing,
      });
      setResult(data);
    } catch (err) {
      notify(err.message, true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOffline();
  }, [kitchen?.id, sourceFilter, prioritizeExpiring, maxMissing]);

  const handleRunAI = async (e) => {
    e.preventDefault();
    setAiBusy(true);
    try {
      const data = await api.brainstormAI(kitchen.id, {
        preferences: aiPrompt.trim(),
        prioritize_expiring: prioritizeExpiring,
        count: 4,
      });
      setAiResult(data);
    } catch (err) {
      notify(err.message, true);
    } finally {
      setAiBusy(false);
    }
  };

  const handleSaveAsRecipe = async (dish) => {
    try {
      await api.createRecipe(kitchen.id, {
        title: dish.title,
        description: dish.description,
        instructions: dish.instructions,
        servings: dish.servings,
        prep_minutes: dish.prep_minutes,
        tags: dish.tags || [],
        source: dish.source === 'ai' ? 'ai' : 'catalog',
        ingredients: dish.ingredients.map((i) => ({
          name: i.name,
          quantity: i.quantity,
          unit: i.unit,
          optional: i.optional,
        })),
      });
      notify(`Saved "${dish.title}" to Recipes`);
      onDataChanged();
      if (mode === 'offline') fetchOffline();
    } catch (err) {
      notify(err.message, true);
    }
  };

  const handleAddMissingToShopping = async (dish) => {
    const missing = dish.ingredients
      .filter((i) => !i.in_pantry && !i.optional)
      .map((i) => ({
        name: i.name,
        quantity: i.quantity,
        unit: i.unit,
        category: 'Other',
        source_recipe_title: dish.title,
        notes: `Missing for ${dish.title}`,
      }));

    if (missing.length === 0) {
      notify('You already have all required ingredients!');
      return;
    }

    try {
      await api.bulkAddShopping(kitchen.id, missing);
      onDataChanged();
      notify(`Added ${missing.length} missing items for "${dish.title}"`);
    } catch (err) {
      notify(err.message, true);
    }
  };

  const activeDishes = mode === 'ai' ? aiResult?.dishes || [] : result.dishes;

  return (
    <section>
      <div className="page-header">
        <div>
          <h1 className="page-title">What Can We Cook?</h1>
          <p className="page-subtitle">
            Dishes ranked by your {result.inventory_count} stocked pantry items
            {result.expiring_soon_items.length > 0
              ? ` · Rescuing ${result.expiring_soon_items.slice(0, 3).join(', ')}`
              : ''}
            .
          </p>
        </div>

        <div className="nav-tabs">
          <button
            id="btn-mode-offline"
            type="button"
            className={`nav-tab ${mode === 'offline' ? 'active' : ''}`}
            onClick={() => setMode('offline')}
          >
            <ChefHat size={15} />
            Pantry Matcher
          </button>
          <button
            id="btn-mode-ai"
            type="button"
            className={`nav-tab ${mode === 'ai' ? 'active' : ''}`}
            onClick={() => setMode('ai')}
          >
            <Wand2 size={15} />
            AI Chef
          </button>
        </div>
      </div>

      {/* Mode Controls */}
      {mode === 'offline' ? (
        <div className="toolbar" style={{ marginTop: 0 }}>
          <div className="pill-row">
            {[
              { id: 'all', label: 'All Ideas' },
              { id: 'saved', label: 'Saved Recipes' },
              { id: 'catalog', label: 'Idea Library' },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                className={`pill ${sourceFilter === opt.id ? 'active' : ''}`}
                onClick={() => setSourceFilter(opt.id)}
              >
                {opt.label}
              </button>
            ))}

            <button
              type="button"
              className={`pill ${prioritizeExpiring ? 'active' : ''}`}
              onClick={() => setPrioritizeExpiring((v) => !v)}
            >
              <Flame size={13} style={{ verticalAlign: '-2px', marginRight: 4 }} />
              Use Expiring First
            </button>
          </div>

          <select
            aria-label="Filter by missing ingredients"
            className="select"
            style={{ width: 205 }}
            value={maxMissing}
            onChange={(e) => setMaxMissing(e.target.value)}
          >
            <option value="">Any missing ingredients</option>
            <option value="0">Ready to cook (0 missing)</option>
            <option value="2">Missing up to 2 items</option>
            <option value="4">Missing up to 4 items</option>
          </select>
        </div>
      ) : (
        <div className="surface surface-padded" style={{ marginBottom: '1.25rem' }}>
          {!aiAvailable ? (
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.85rem' }}>
              <Sparkles size={20} style={{ color: 'var(--terra-500)', flexShrink: 0, marginTop: 2 }} />
              <div>
                <h3 style={{ fontSize: '1.08rem', marginBottom: '0.25rem' }}>
                  Unlock AI Chef with your own API key
                </h3>
                <p style={{ color: 'var(--ink-secondary)', fontSize: '0.9rem' }}>
                  Set <code>GEMINI_API_KEY</code> or <code>OPENAI_API_KEY</code> in{' '}
                  <code>backend/.env</code> and restart the backend server. Your offline Pantry
                  Matcher already works with zero setup!
                </p>
              </div>
            </div>
          ) : (
            <form onSubmit={handleRunAI} style={{ display: 'flex', gap: '0.65rem', flexWrap: 'wrap' }}>
              <input
                id="input-ai-preferences"
                className="input"
                style={{ flex: '1 1 280px' }}
                placeholder="Craving something specific? e.g. 20-min Asian dinner, kid-friendly, high protein..."
                value={aiPrompt}
                onChange={(e) => setAiPrompt(e.target.value)}
              />
              <button
                id="btn-run-ai-brainstorm"
                type="submit"
                className="btn btn-primary"
                disabled={aiBusy || result.inventory_count === 0}
              >
                <Wand2 size={15} />
                {aiBusy ? 'Brainstorming...' : 'Generate Dish Ideas'}
              </button>
            </form>
          )}
        </div>
      )}

      {/* Results Grid */}
      {mode === 'offline' && loading ? (
        <div className="surface empty-state">Matching recipes to your pantry...</div>
      ) : activeDishes.length === 0 ? (
        <div className="surface empty-state">
          <ChefHat size={36} style={{ color: 'var(--ink-muted)', marginBottom: '0.65rem' }} />
          <h3>
            {mode === 'ai'
              ? 'Ready to brainstorm custom dishes'
              : 'No dishes match these filters yet'}
          </h3>
          <p style={{ maxWidth: 420, margin: '0 auto', fontSize: '0.92rem' }}>
            {mode === 'ai'
              ? 'Enter your cravings above and AI Chef will craft recipes around what you already have.'
              : 'Log a few items in your Pantry or relax the missing-ingredient filter to discover ideas.'}
          </p>
        </div>
      ) : (
        <div className="card-grid">
          {activeDishes.map((dish) => {
            const expanded = expandedId === dish.id;
            const missingRequired = dish.ingredients.filter((i) => !i.in_pantry && !i.optional);
            return (
              <article key={dish.id} className="recipe-card">
                <div className="recipe-card-head">
                  <div>
                    <div style={{ display: 'flex', gap: '0.4rem', marginBottom: '0.35rem', flexWrap: 'wrap' }}>
                      <span
                        className={`tag ${
                          dish.source === 'saved'
                            ? 'tag-green'
                            : dish.source === 'ai'
                            ? 'tag-terra'
                            : ''
                        }`}
                      >
                        {dish.source === 'saved'
                          ? 'Saved Recipe'
                          : dish.source === 'ai'
                          ? 'AI Chef'
                          : 'Idea Library'}
                      </span>
                      {dish.expiring_matches.length > 0 && (
                        <span className="tag tag-amber">
                          <Flame size={11} /> Uses {dish.expiring_matches.join(', ')}
                        </span>
                      )}
                    </div>
                    <h2 className="recipe-title">{dish.title}</h2>
                  </div>

                  <div
                    className="tabular"
                    style={{
                      fontWeight: 700,
                      fontSize: '0.95rem',
                      padding: '0.3rem 0.6rem',
                      borderRadius: 'var(--radius-sm)',
                      background: dish.match_percent >= 80 ? 'var(--herb-100)' : 'var(--terra-100)',
                      color: dish.match_percent >= 80 ? 'var(--herb-700)' : 'var(--terra-600)',
                    }}
                  >
                    {dish.match_percent}%
                  </div>
                </div>

                {dish.description && (
                  <p style={{ color: 'var(--ink-secondary)', fontSize: '0.89rem' }}>{dish.description}</p>
                )}

                <div style={{ display: 'flex', gap: '0.85rem', fontSize: '0.8rem', color: 'var(--ink-muted)' }}>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                    <Clock size={13} /> {dish.prep_minutes}m
                  </span>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                    <Users size={13} /> {dish.servings} servings
                  </span>
                  <span>
                    {dish.missing_count === 0
                      ? 'Ready to cook now!'
                      : `Missing ${dish.missing_count} ${dish.missing_count === 1 ? 'item' : 'items'}`}
                  </span>
                </div>

                {/* Have vs Missing Chips */}
                <div className="chip-wrap">
                  {dish.ingredients.map((ing, i) => (
                    <span
                      key={`${ing.name}-${i}`}
                      className={`tag ${
                        ing.in_pantry
                          ? 'tag-green'
                          : ing.optional
                          ? ''
                          : 'tag-terra'
                      }`}
                      title={
                        ing.in_pantry
                          ? `In pantry: ${ing.have_note}`
                          : `Need ${formatQty(ing.quantity, ing.unit)}`
                      }
                    >
                      {ing.in_pantry ? '✓ ' : ing.optional ? '○ ' : '+ '}
                      {ing.name}
                    </span>
                  ))}
                </div>

                {expanded && dish.instructions && (
                  <pre
                    style={{
                      whiteSpace: 'pre-wrap',
                      fontFamily: 'inherit',
                      fontSize: '0.84rem',
                      color: 'var(--ink-secondary)',
                      background: 'var(--bg-subtle)',
                      padding: '0.75rem',
                      borderRadius: 'var(--radius-sm)',
                      margin: 0,
                      lineHeight: 1.55,
                    }}
                  >
                    {dish.instructions}
                  </pre>
                )}

                <div className="recipe-card-foot">
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => setExpandedId(expanded ? null : dish.id)}
                  >
                    {expanded ? 'Hide Steps' : 'View Steps'}
                  </button>

                  {canEdit && (
                    <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                      {dish.source !== 'saved' && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleSaveAsRecipe(dish)}
                        >
                          <BookmarkPlus size={14} />
                          Save Recipe
                        </button>
                      )}
                      {missingRequired.length > 0 && (
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => handleAddMissingToShopping(dish)}
                        >
                          <ShoppingBasket size={14} />
                          Shop Missing ({missingRequired.length})
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
