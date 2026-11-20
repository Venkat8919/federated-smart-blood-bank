/**
 * Formatting utilities for dates, numbers, units, and blood banking displays.
 */

import { BloodGroups, UnitStatuses, TransferStatuses, UrgencyLevels, AlertSeverities, UserRoles } from './constants';

export function formatDateTime(isoString) {
  if (!isoString) return '—';
  try {
    const d = new Date(isoString);
    return new Intl.DateTimeFormat('en-IN', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    }).format(d);
  } catch {
    return isoString;
  }
}

export function formatDate(isoString) {
  if (!isoString) return '—';
  try {
    const d = new Date(isoString);
    return new Intl.DateTimeFormat('en-IN', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    }).format(d);
  } catch {
    return isoString;
  }
}

export function formatRemainingDays(expiryIso) {
  if (!expiryIso) return { text: '—', isUrgent: false, isExpired: false };
  const diffMs = new Date(expiryIso) - new Date();
  const diffDays = Math.ceil(diffMs / (1000 * 60 * 60 * 24));

  if (diffDays <= 0) {
    return { text: 'Expired', days: diffDays, isUrgent: true, isExpired: true };
  } else if (diffDays <= 3) {
    return { text: `${diffDays}d (Critical)`, days: diffDays, isUrgent: true, isExpired: false };
  } else if (diffDays <= 7) {
    return { text: `${diffDays}d (Expiring soon)`, days: diffDays, isUrgent: true, isExpired: false };
  }
  return { text: `${diffDays} days`, days: diffDays, isUrgent: false, isExpired: false };
}

export function formatTimeRemaining(expiryIso) {
  if (!expiryIso) return { text: '—', isExpiringSoon: false, isExpired: false };
  const diffMs = new Date(expiryIso) - new Date();
  const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
  const diffDays = Math.floor(diffHours / 24);
  const remainingHours = diffHours % 24;

  if (diffMs <= 0) {
    return { text: 'EXPIRED', isExpiringSoon: true, isExpired: true };
  } else if (diffDays === 0) {
    return { text: `${remainingHours}h left (Expiring Soon)`, isExpiringSoon: true, isExpired: false };
  } else if (diffDays <= 3) {
    return { text: `${diffDays}d ${remainingHours}h left (Expiring Soon)`, isExpiringSoon: true, isExpired: false };
  }
  return { text: `${diffDays}d ${remainingHours}h left`, isExpiringSoon: false, isExpired: false };
}

export function getStatusBadgeClass(status) {
  switch (status) {
    case 'AVAILABLE':
    case 'TESTED_SAFE':
    case 'DELIVERED_VERIFIED':
    case 'COMPLETED':
    case 'FULFILLED':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    case 'RESERVED':
    case 'SUPPLIER_APPROVED':
    case 'PARTIALLY_ALLOCATED':
      return 'bg-indigo-50 text-indigo-700 border-indigo-200';
    case 'IN_TRANSIT':
    case 'PACKAGED':
      return 'bg-sky-50 text-sky-700 border-sky-200';
    case 'QUARANTINE':
    case 'PENDING':
    case 'REQUESTED':
      return 'bg-amber-50 text-amber-700 border-amber-200';
    case 'EXPIRED':
    case 'DISCARDED_BIOHAZARD':
    case 'REJECTED_ON_ARRIVAL':
    case 'CANCELLED':
    case 'SUPPLIER_REJECTED':
      return 'bg-rose-50 text-rose-700 border-rose-200';
    default:
      return 'bg-slate-100 text-slate-700 border-slate-200';
  }
}

export function getUrgencyBadgeClass(urgency) {
  switch (urgency) {
    case 'EMERGENCY_CODE_RED':
      return 'bg-rose-100 text-rose-800 border-rose-300 font-black';
    case 'URGENT':
      return 'bg-amber-50 text-amber-800 border-amber-200 font-bold';
    case 'ROUTINE':
    default:
      return 'bg-slate-100 text-slate-700 border-slate-200';
  }
}

export function getBloodGroupDisplay(code) {
  return BloodGroups[code]?.label || code || '—';
}

export function getRoleDisplay(role) {
  return UserRoles[role]?.label || role || 'Staff';
}

export function getUnitStatusBadge(status) {
  return UnitStatuses[status] || { label: status, color: 'slate' };
}

export function getTransferStatusBadge(status) {
  return TransferStatuses[status] || { label: status, color: 'slate' };
}

export function getUrgencyBadge(urgency) {
  return UrgencyLevels[urgency] || { label: urgency, color: 'blue' };
}

export function getSeverityBadge(severity) {
  return AlertSeverities[severity] || { label: severity, color: 'blue' };
}

export function formatNumber(num) {
  if (num === null || num === undefined) return '0';
  return new Intl.NumberFormat('en-IN').format(num);
}
