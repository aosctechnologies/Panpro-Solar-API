import type React from 'react';

export const labelStyle: React.CSSProperties = {
  display: 'block',
  fontSize: 12,
  fontWeight: 400,
  color: 'var(--text-secondary)',
  marginBottom: 4,
};

export const inputStyle: React.CSSProperties = {
  width: '100%',
  height: 42,
  lineHeight: '40px',
  padding: '0 14px',
  boxSizing: 'border-box',
  borderRadius: 'var(--radius-inputs)',
  border: '1px solid var(--border-input)',
  background: 'var(--bg-surface)',
  color: 'var(--text-primary)',
  fontSize: 13.5,
  fontWeight: 400,
  outline: 'none',
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
  transition: 'border-color 300ms ease, box-shadow 300ms ease',
};
