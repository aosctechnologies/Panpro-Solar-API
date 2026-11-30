import React from 'react';

export interface SelectedEntityCardProps {
  info: Record<string, unknown> | null;
  onClose: () => void;
  onSelectBuilding?: (buildingId: string) => void;
}

export const SelectedEntityCard: React.FC<SelectedEntityCardProps> = ({
  info,
  onClose,
  onSelectBuilding,
}) => {
  if (!info) return null;

  return (
    <div
      style={{
        position: 'absolute',
        top: 56,
        left: 10,
        background: 'rgba(255, 255, 255, 0.97)',
        color: 'var(--text-primary)',
        padding: '10px 14px',
        borderRadius: 8,
        fontSize: 12,
        boxShadow: 'var(--shadow-md)',
        border: '1px solid var(--border-subtle)',
        zIndex: 15,
        minWidth: 220,
      }}
      className="tabular-nums"
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
        <strong style={{ fontSize: 13 }}>Selected Entity</strong>
        <button
          type="button"
          onClick={onClose}
          style={{
            background: 'none',
            border: 'none',
            color: 'var(--text-muted)',
            cursor: 'pointer',
            fontSize: 14,
            lineHeight: 1,
          }}
        >
          &times;
        </button>
      </div>
      {Object.entries(info).map(([k, v]) => (
        <div key={k} style={{ display: 'flex', justifyContent: 'space-between', gap: 10, padding: '2px 0' }}>
          <span style={{ color: 'var(--text-secondary)' }}>{k}:</span>
          <strong>{String(v)}</strong>
        </div>
      ))}
      {info.role === 'neighbor' && onSelectBuilding && (
        <button
          type="button"
          className="btn btn-primary"
          style={{ marginTop: 8, width: '100%', padding: '6px 12px', fontSize: 12 }}
          onClick={() => {
            const bId = String(info.building_id || info.osm_id);
            onSelectBuilding(bId);
            onClose();
          }}
        >
          Analyze This Building
        </button>
      )}
    </div>
  );
};
