export const UNITS = [
  'pcs',
  'g',
  'kg',
  'oz',
  'lb',
  'ml',
  'l',
  'cup',
  'tbsp',
  'tsp',
  'clove',
  'slice',
  'can',
  'bottle',
  'pack',
  'bunch',
  'head',
  'stalk',
  'bag',
];

export const CATEGORIES = [
  'Produce',
  'Dairy',
  'Protein',
  'Grains',
  'Spices',
  'Beverages',
  'Other',
];

export const LOCATIONS = ['Fridge', 'Pantry', 'Freezer', 'Counter'];

export function formatQty(qty, unit) {
  const n = Number(qty);
  const rounded = Number.isFinite(n) ? Number(n.toFixed(2)) : 0;
  return `${rounded} ${unit || 'pcs'}`;
}

export function stepAmountForUnit(unit) {
  switch (unit) {
    case 'g':
    case 'ml':
      return 50;
    case 'kg':
    case 'l':
    case 'lb':
      return 0.25;
    default:
      return 1;
  }
}

export function expiryBadge(expiresOn) {
  if (!expiresOn) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const target = new Date(`${expiresOn}T00:00:00`);
  const diffDays = Math.round((target - today) / (1000 * 60 * 60 * 24));

  if (diffDays < 0) {
    return { label: `Expired ${Math.abs(diffDays)}d ago`, tone: 'tag-danger' };
  }
  if (diffDays === 0) {
    return { label: 'Expires today', tone: 'tag-danger' };
  }
  if (diffDays <= 4) {
    return { label: `${diffDays}d left`, tone: 'tag-terra' };
  }
  if (diffDays <= 10) {
    return { label: `${diffDays}d left`, tone: 'tag-amber' };
  }
  return { label: expiresOn, tone: 'tag' };
}

export function initialsFor(name) {
  if (!name) return '?';
  const parts = name.trim().split(/\s+/);
  return (parts[0][0] + (parts[1]?.[0] || '')).toUpperCase();
}

export function relativeTime(isoStr) {
  if (!isoStr) return '';
  const diffSec = Math.max(0, Math.round((Date.now() - new Date(isoStr).getTime()) / 1000));
  if (diffSec < 60) return 'just now';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return `${Math.floor(diffSec / 86400)}d ago`;
}
