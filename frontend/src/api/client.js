const TOKEN_KEY = 'ez_grocery_session_token';
let memoryToken = null;

export function getSessionToken() {
  if (memoryToken) return memoryToken;
  try {
    memoryToken = sessionStorage.getItem(TOKEN_KEY);
  } catch {
    // storage may be restricted in sandboxed iframes
  }
  return memoryToken;
}

export function setSessionToken(token) {
  memoryToken = token || null;
  try {
    if (token) {
      sessionStorage.setItem(TOKEN_KEY, token);
    } else {
      sessionStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

async function request(path, options = {}) {
  const token = getSessionToken();
  const res = await fetch(path, {
    credentials: 'include',
    headers: {
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) {
        message = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // keep default message
    }
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }

  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  // Auth
  getAuthConfig: () => request('/api/auth/config'),
  getMe: () => request('/api/auth/me'),
  devLogin: async (email, name) => {
    const data = await request('/api/auth/dev-login', {
      method: 'POST',
      body: JSON.stringify({ email, name }),
    });
    if (data?.session_token) {
      setSessionToken(data.session_token);
    }
    return data;
  },
  logout: async () => {
    try {
      return await request('/api/auth/logout', { method: 'POST' });
    } finally {
      setSessionToken(null);
    }
  },

  // Kitchens & Sharing
  listKitchens: () => request('/api/kitchens'),
  createKitchen: (name) =>
    request('/api/kitchens', { method: 'POST', body: JSON.stringify({ name }) }),
  updateKitchen: (kitchenId, name) =>
    request(`/api/kitchens/${kitchenId}`, { method: 'PATCH', body: JSON.stringify({ name }) }),
  deleteKitchen: (kitchenId) => request(`/api/kitchens/${kitchenId}`, { method: 'DELETE' }),
  listMembers: (kitchenId) => request(`/api/kitchens/${kitchenId}/members`),
  updateMemberRole: (kitchenId, userId, role) =>
    request(`/api/kitchens/${kitchenId}/members/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify({ role }),
    }),
  removeMember: (kitchenId, userId) =>
    request(`/api/kitchens/${kitchenId}/members/${userId}`, { method: 'DELETE' }),
  listKitchenInvites: (kitchenId) => request(`/api/kitchens/${kitchenId}/invites`),
  createInvite: (kitchenId, payload) =>
    request(`/api/kitchens/${kitchenId}/invites`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  revokeInvite: (kitchenId, inviteId) =>
    request(`/api/kitchens/${kitchenId}/invites/${inviteId}`, { method: 'DELETE' }),
  listPendingInvites: () => request('/api/invites/pending'),
  acceptInvite: (token) => request(`/api/invites/accept/${token}`, { method: 'POST' }),

  // Inventory
  listInventory: (kitchenId, params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'All') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/kitchens/${kitchenId}/inventory${suffix}`);
  },
  addInventoryItem: (kitchenId, payload) =>
    request(`/api/kitchens/${kitchenId}/inventory`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateInventoryItem: (kitchenId, itemId, payload) =>
    request(`/api/kitchens/${kitchenId}/inventory/${itemId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  adjustInventoryItem: (kitchenId, itemId, delta, note = '') =>
    request(`/api/kitchens/${kitchenId}/inventory/${itemId}/adjust`, {
      method: 'POST',
      body: JSON.stringify({ delta, note }),
    }),
  deleteInventoryItem: (kitchenId, itemId) =>
    request(`/api/kitchens/${kitchenId}/inventory/${itemId}`, { method: 'DELETE' }),
  listInventoryLogs: (kitchenId) => request(`/api/kitchens/${kitchenId}/inventory/logs?limit=25`),
  seedSampleKitchen: (kitchenId) =>
    request(`/api/kitchens/${kitchenId}/seed-sample`, { method: 'POST' }),

  // Recipes
  listRecipes: (kitchenId, params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'All') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/kitchens/${kitchenId}/recipes${suffix}`);
  },
  createRecipe: (kitchenId, payload) =>
    request(`/api/kitchens/${kitchenId}/recipes`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateRecipe: (kitchenId, recipeId, payload) =>
    request(`/api/kitchens/${kitchenId}/recipes/${recipeId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteRecipe: (kitchenId, recipeId) =>
    request(`/api/kitchens/${kitchenId}/recipes/${recipeId}`, { method: 'DELETE' }),
  checkRecipesShopping: (kitchenId, selections) =>
    request(`/api/kitchens/${kitchenId}/recipes/check-shopping`, {
      method: 'POST',
      body: JSON.stringify({ selections }),
    }),

  // Brainstorm
  brainstormOffline: (kitchenId, params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/kitchens/${kitchenId}/brainstorm${suffix}`);
  },
  brainstormAI: (kitchenId, payload) =>
    request(`/api/kitchens/${kitchenId}/brainstorm/ai`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Shopping
  listShopping: (kitchenId) => request(`/api/kitchens/${kitchenId}/shopping`),
  addShoppingItem: (kitchenId, payload) =>
    request(`/api/kitchens/${kitchenId}/shopping`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  bulkAddShopping: (kitchenId, items) =>
    request(`/api/kitchens/${kitchenId}/shopping/bulk-add`, {
      method: 'POST',
      body: JSON.stringify({ items }),
    }),
  addShoppingFromRecipes: (kitchenId, selections) =>
    request(`/api/kitchens/${kitchenId}/shopping/from-recipes`, {
      method: 'POST',
      body: JSON.stringify({ selections }),
    }),
  updateShoppingItem: (kitchenId, itemId, payload) =>
    request(`/api/kitchens/${kitchenId}/shopping/${itemId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteShoppingItem: (kitchenId, itemId) =>
    request(`/api/kitchens/${kitchenId}/shopping/${itemId}`, { method: 'DELETE' }),
  moveCheckedToInventory: (kitchenId) =>
    request(`/api/kitchens/${kitchenId}/shopping/move-checked-to-inventory`, { method: 'POST' }),
  clearCheckedShopping: (kitchenId) =>
    request(`/api/kitchens/${kitchenId}/shopping/clear-checked`, { method: 'DELETE' }),
};
