import { useEffect, useState } from 'react';
import { Check, Copy, Link2, Mail, Plus, Trash2, Users, X } from 'lucide-react';
import { api } from '../api/client';
import { initialsFor } from '../utils/format';

export default function KitchenModal({
  user,
  kitchens,
  activeKitchen,
  pendingInvites,
  onSelectKitchen,
  onRefreshKitchens,
  onAcceptInvite,
  onClose,
  notify,
}) {
  const [members, setMembers] = useState([]);
  const [invites, setInvites] = useState([]);
  const [newKitchenName, setNewKitchenName] = useState('');
  const [renameValue, setRenameValue] = useState(activeKitchen?.name || '');
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState('editor');
  const [copiedId, setCopiedId] = useState(null);
  const [busy, setBusy] = useState(false);

  const isOwner = activeKitchen?.role === 'owner';

  const loadSharingData = async () => {
    if (!activeKitchen) return;
    try {
      const m = await api.listMembers(activeKitchen.id);
      setMembers(m);
      if (activeKitchen.role === 'owner') {
        const inv = await api.listKitchenInvites(activeKitchen.id);
        setInvites(inv);
      } else {
        setInvites([]);
      }
    } catch (err) {
      notify(err.message, true);
    }
  };

  useEffect(() => {
    setRenameValue(activeKitchen?.name || '');
    loadSharingData();
  }, [activeKitchen?.id]);

  const handleCreateKitchen = async (e) => {
    e.preventDefault();
    if (!newKitchenName.trim()) return;
    setBusy(true);
    try {
      const created = await api.createKitchen(newKitchenName.trim());
      setNewKitchenName('');
      await onRefreshKitchens(created.id);
      notify(`Created "${created.name}"`);
    } catch (err) {
      notify(err.message, true);
    } finally {
      setBusy(false);
    }
  };

  const handleRename = async (e) => {
    e.preventDefault();
    if (!renameValue.trim() || renameValue.trim() === activeKitchen.name) return;
    setBusy(true);
    try {
      await api.updateKitchen(activeKitchen.id, renameValue.trim());
      await onRefreshKitchens(activeKitchen.id);
      notify('Kitchen renamed');
    } catch (err) {
      notify(err.message, true);
    } finally {
      setBusy(false);
    }
  };

  const handleInvite = async (byLinkOnly = false) => {
    setBusy(true);
    try {
      const payload = {
        invited_email: byLinkOnly ? null : inviteEmail.trim() || null,
        role: inviteRole,
      };
      const created = await api.createInvite(activeKitchen.id, payload);
      setInviteEmail('');
      await loadSharingData();
      const link = `${window.location.origin}/invite/${created.token}`;
      if (byLinkOnly && navigator.clipboard) {
        await navigator.clipboard.writeText(link).catch(() => {});
        setCopiedId(created.id);
        setTimeout(() => setCopiedId(null), 2000);
        notify('Shareable invite link copied!');
      } else {
        notify(
          created.invited_email
            ? `Invite created for ${created.invited_email}`
            : 'Shareable invite link created'
        );
      }
    } catch (err) {
      notify(err.message, true);
    } finally {
      setBusy(false);
    }
  };

  const handleCopyLink = async (invite) => {
    const link = `${window.location.origin}/invite/${invite.token}`;
    try {
      await navigator.clipboard.writeText(link);
      setCopiedId(invite.id);
      setTimeout(() => setCopiedId(null), 2000);
      notify('Invite link copied to clipboard');
    } catch {
      notify(link);
    }
  };

  const handleRevokeInvite = async (inviteId) => {
    try {
      await api.revokeInvite(activeKitchen.id, inviteId);
      await loadSharingData();
      notify('Invite revoked');
    } catch (err) {
      notify(err.message, true);
    }
  };

  const handleRoleChange = async (userId, role) => {
    try {
      await api.updateMemberRole(activeKitchen.id, userId, role);
      await loadSharingData();
      await onRefreshKitchens(activeKitchen.id);
      notify('Member role updated');
    } catch (err) {
      notify(err.message, true);
    }
  };

  const handleRemoveMember = async (userId, isSelf) => {
    try {
      await api.removeMember(activeKitchen.id, userId);
      if (isSelf) {
        await onRefreshKitchens(null);
        notify('Left shared kitchen');
      } else {
        await loadSharingData();
        await onRefreshKitchens(activeKitchen.id);
        notify('Member removed');
      }
    } catch (err) {
      notify(err.message, true);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
        <div className="modal-header">
          <div>
            <h2 style={{ fontSize: '1.45rem' }}>Kitchens &amp; Family Sharing</h2>
            <p style={{ color: 'var(--ink-secondary)', fontSize: '0.88rem', marginTop: '0.2rem' }}>
              Switch kitchens or share your pantry, recipes, and shopping list with family.
            </p>
          </div>
          <button type="button" className="btn btn-ghost btn-icon" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        {/* Pending Invites Addressed to Me */}
        {pendingInvites.length > 0 && (
          <div style={{ marginBottom: '1.25rem' }}>
            <span className="field-label">Invitations for {user.email}</span>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {pendingInvites.map((inv) => (
                <div
                  key={inv.id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '0.75rem',
                    padding: '0.7rem 0.9rem',
                    background: 'var(--terra-50)',
                    border: '1px solid #ecc6b1',
                    borderRadius: 'var(--radius-sm)',
                  }}
                >
                  <div>
                    <strong>{inv.kitchen_name}</strong>
                    <div style={{ fontSize: '0.8rem', color: 'var(--ink-secondary)' }}>
                      Invited by {inv.invited_by_name || 'a family member'} as <strong>{inv.role}</strong>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => onAcceptInvite(inv.token)}
                  >
                    Join Kitchen
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Kitchen Switcher */}
        <div style={{ marginBottom: '1.3rem' }}>
          <span className="field-label">Your Kitchens</span>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', marginBottom: '0.75rem' }}>
            {kitchens.map((k) => {
              const active = k.id === activeKitchen?.id;
              return (
                <button
                  key={k.id}
                  type="button"
                  onClick={() => onSelectKitchen(k.id)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    padding: '0.65rem 0.85rem',
                    borderRadius: 'var(--radius-sm)',
                    border: active ? '1.5px solid var(--herb-600)' : '1px solid var(--border-hairline)',
                    background: active ? 'var(--herb-50)' : 'var(--bg-surface)',
                    textAlign: 'left',
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 600 }}>{k.name}</div>
                    <div style={{ fontSize: '0.79rem', color: 'var(--ink-muted)' }}>
                      {k.inventory_count} pantry items · {k.recipe_count} recipes · {k.member_count}{' '}
                      {k.member_count === 1 ? 'member' : 'members'}
                    </div>
                  </div>
                  <span className={`tag ${k.role === 'owner' ? 'tag-green' : ''}`}>{k.role}</span>
                </button>
              );
            })}
          </div>

          <form onSubmit={handleCreateKitchen} style={{ display: 'flex', gap: '0.5rem' }}>
            <input
              id="input-new-kitchen"
              className="input"
              placeholder="New kitchen name (e.g. Doan Family Pantry)"
              value={newKitchenName}
              onChange={(e) => setNewKitchenName(e.target.value)}
            />
            <button
              id="btn-create-kitchen"
              type="submit"
              className="btn btn-secondary"
              disabled={busy || !newKitchenName.trim()}
            >
              <Plus size={15} />
              Create
            </button>
          </form>
        </div>

        {/* Active Kitchen Settings & Members */}
        {activeKitchen && (
          <div
            style={{
              paddingTop: '1.1rem',
              borderTop: '1px solid var(--border-hairline)',
              display: 'flex',
              flexDirection: 'column',
              gap: '1.1rem',
            }}
          >
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '0.6rem',
                flexWrap: 'wrap',
              }}
            >
              <h3 style={{ fontSize: '1.12rem', display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                <Users size={17} />
                Members of {activeKitchen.name}
              </h3>
              {isOwner && (
                <form
                  onSubmit={handleRename}
                  style={{ display: 'flex', gap: '0.4rem', alignItems: 'center', flex: '1 1 220px', maxWidth: 280 }}
                >
                  <input
                    className="input"
                    style={{ padding: '0.35rem 0.6rem', fontSize: '0.84rem' }}
                    value={renameValue}
                    onChange={(e) => setRenameValue(e.target.value)}
                    aria-label="Rename kitchen"
                  />
                  <button
                    type="submit"
                    className="btn btn-secondary btn-sm"
                    disabled={busy || !renameValue.trim() || renameValue.trim() === activeKitchen.name}
                  >
                    Rename
                  </button>
                </form>
              )}
            </div>

            <div className="surface" style={{ overflow: 'hidden' }}>
              {members.map((m) => {
                const isSelf = m.user_id === user.id;
                return (
                  <div key={m.user_id} className="member-row">
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', minWidth: 0 }}>
                      {m.avatar_url ? (
                        <img className="avatar-circle" src={m.avatar_url} alt={m.name} />
                      ) : (
                        <span className="avatar-circle">{initialsFor(m.name)}</span>
                      )}
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>
                          {m.name} {isSelf && <span style={{ color: 'var(--ink-muted)' }}>(you)</span>}
                        </div>
                        <div
                          style={{
                            fontSize: '0.79rem',
                            color: 'var(--ink-muted)',
                            overflowWrap: 'anywhere',
                          }}
                        >
                          {m.email}
                        </div>
                      </div>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                      {isOwner && !isSelf ? (
                        <select
                          className="select"
                          style={{ width: 'auto', padding: '0.3rem 0.55rem', fontSize: '0.82rem' }}
                          value={m.role}
                          onChange={(e) => handleRoleChange(m.user_id, e.target.value)}
                        >
                          <option value="editor">Editor</option>
                          <option value="viewer">Viewer</option>
                          <option value="owner">Owner</option>
                        </select>
                      ) : (
                        <span className="tag">{m.role}</span>
                      )}

                      {((isOwner && !isSelf) || (!isOwner && isSelf)) && (
                        <button
                          type="button"
                          className="btn btn-danger-ghost btn-icon"
                          onClick={() => handleRemoveMember(m.user_id, isSelf)}
                          title={isSelf ? 'Leave kitchen' : 'Remove member'}
                        >
                          <Trash2 size={15} />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {isOwner && (
              <div>
                <span className="field-label">Invite Family Member</span>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <input
                    id="input-invite-email"
                    className="input"
                    style={{ flex: '2 1 190px' }}
                    type="email"
                    placeholder="Family Google email (e.g. partner@gmail.com)"
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                  />
                  <select
                    id="select-invite-role"
                    className="select"
                    style={{ width: 115 }}
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value)}
                  >
                    <option value="editor">Editor</option>
                    <option value="viewer">Viewer</option>
                  </select>
                  <button
                    id="btn-send-email-invite"
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={busy || !inviteEmail.trim()}
                    onClick={() => handleInvite(false)}
                  >
                    <Mail size={14} />
                    Invite
                  </button>
                  <button
                    id="btn-create-share-link"
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={busy}
                    onClick={() => handleInvite(true)}
                  >
                    <Link2 size={14} />
                    Copy Link
                  </button>
                </div>

                {invites.length > 0 && (
                  <div style={{ marginTop: '0.8rem', display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
                    <span className="field-label" style={{ marginBottom: '0.1rem' }}>
                      Active Invites
                    </span>
                    {invites.map((inv) => (
                      <div
                        key={inv.id}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: '0.5rem',
                          flexWrap: 'wrap',
                          padding: '0.55rem 0.75rem',
                          background: 'var(--bg-subtle)',
                          borderRadius: 'var(--radius-sm)',
                          fontSize: '0.84rem',
                        }}
                      >
                        <div style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
                          <strong>{inv.invited_email || 'Anyone with invite link'}</strong>{' '}
                          <span className="tag">{inv.role}</span>
                        </div>
                        <div style={{ display: 'flex', gap: '0.35rem' }}>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleCopyLink(inv)}
                          >
                            {copiedId === inv.id ? <Check size={13} /> : <Copy size={13} />}
                            {copiedId === inv.id ? 'Copied' : 'Copy Link'}
                          </button>
                          <button
                            type="button"
                            className="btn btn-danger-ghost btn-icon"
                            onClick={() => handleRevokeInvite(inv.id)}
                            title="Revoke invite"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
