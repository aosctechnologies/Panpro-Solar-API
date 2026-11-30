import React from 'react';
import {
  Ban,
  Check,
  Edit3,
  Flame,
  Layers,
  Move,
  RotateCcw,
  Undo2,
  X,
} from 'lucide-react';

export type LayerKey = 'buildings' | 'trees' | 'roof_facets' | 'usable_area' | 'panels';

export const LAYER_LABELS: Record<LayerKey, { label: string; color: string }> = {
  buildings: { label: 'Buildings (3D)', color: '#64748b' },
  trees: { label: 'Trees', color: '#16a34a' },
  roof_facets: { label: 'Roof Facet', color: '#f59e0b' },
  usable_area: { label: 'Usable Area', color: '#0ea5e9' },
  panels: { label: 'Solar Panels', color: '#eab308' },
};

export interface Map2DToolbarProps {
  visible: Record<LayerKey, boolean>;
  onToggleLayer: (key: LayerKey) => void;
  colorMode: 'heatmap' | 'uniform';
  onToggleColorMode: () => void;
  pitch3D: boolean;
  onTogglePitch: () => void;
  onResetCamera: () => void;
  drawingKeepOut: boolean;
  keepOutPtsCount: number;
  onStartKeepOut: () => void;
  onFinishKeepOut: () => void;
  onCancelKeepOut: () => void;
  exclusionsCount: number;
  onClearExclusions?: () => void;
  editingRoof?: boolean;
  onStartEditRoof?: () => void;
  onFinishEditRoof?: () => void;
  onCancelEditRoof?: () => void;
  hasCustomFootprint?: boolean;
  onResetCustomFootprint?: () => void;
  alignMode?: boolean;
  onToggleAlignMode?: () => void;
  onResetNudge?: () => void;
  nudgeOffset?: { east: number; north: number };
}

export const Map2DToolbar: React.FC<Map2DToolbarProps> = ({
  visible,
  onToggleLayer,
  colorMode,
  onToggleColorMode,
  pitch3D,
  onTogglePitch,
  onResetCamera,
  drawingKeepOut,
  keepOutPtsCount,
  onStartKeepOut,
  onFinishKeepOut,
  onCancelKeepOut,
  exclusionsCount,
  onClearExclusions,
  editingRoof = false,
  onStartEditRoof,
  onFinishEditRoof,
  onCancelEditRoof,
  hasCustomFootprint = false,
  onResetCustomFootprint,
  alignMode = false,
  onToggleAlignMode,
  onResetNudge,
  nudgeOffset,
}) => {
  return (
    <div
      style={{
        position: 'absolute',
        top: 12,
        left: 12,
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        gap: 6,
        background: 'rgba(250, 249, 247, 0.94)',
        backdropFilter: 'blur(12px)',
        padding: '6px 12px',
        borderRadius: 'var(--radius-pill)',
        border: '1px solid var(--border-subtle)',
        boxShadow: 'var(--shadow-sm)',
        zIndex: 10,
        maxWidth: 'calc(100% - 70px)',
      }}
    >
      {(Object.keys(LAYER_LABELS) as LayerKey[]).map((key) => (
        <button
          key={key}
          type="button"
          onClick={() => onToggleLayer(key)}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 5,
            border: 'none',
            borderRadius: 'var(--radius-pill)',
            padding: '4px 10px',
            fontSize: 12,
            fontWeight: 400,
            cursor: 'pointer',
            background: visible[key] ? '#ffffff' : 'rgba(61, 74, 92, 0.08)',
            color: 'var(--text-primary)',
            opacity: visible[key] ? 1 : 0.6,
            boxShadow: visible[key] ? '0 1px 4px rgba(61, 74, 92, 0.06)' : 'none',
            transition: 'all 300ms ease',
          }}
        >
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: '50%',
              background: LAYER_LABELS[key].color,
            }}
          />
          {LAYER_LABELS[key].label}
        </button>
      ))}

      <div style={{ width: 1, height: 16, background: 'var(--border-subtle)', margin: '0 4px' }} />

      {/* Heatmap Toggle */}
      <button
        type="button"
        onClick={onToggleColorMode}
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: 4,
          border: '1px solid var(--border-subtle)',
          borderRadius: 6,
          padding: '3px 8px',
          fontSize: 11,
          fontWeight: 600,
          cursor: 'pointer',
          background: colorMode === 'heatmap' ? '#fef3c7' : '#ffffff',
          color: colorMode === 'heatmap' ? '#92400e' : 'var(--text-secondary)',
        }}
        title="Toggle solar irradiance heatmap color ramp on panels"
      >
        <Flame size={12} color={colorMode === 'heatmap' ? '#d97706' : '#64748b'} />
        Heatmap
      </button>

      {/* 3D Tilt Toggle */}
      <button
        type="button"
        onClick={onTogglePitch}
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: 4,
          border: '1px solid var(--border-subtle)',
          borderRadius: 6,
          padding: '3px 8px',
          fontSize: 11,
          fontWeight: 600,
          cursor: 'pointer',
          background: pitch3D ? '#e0f2fe' : '#ffffff',
          color: pitch3D ? '#0369a1' : 'var(--text-secondary)',
        }}
        title="Toggle 3D isometric tilt vs 2D top-down view"
      >
        <Layers size={12} />
        {pitch3D ? '3D Tilt' : '2D Flat'}
      </button>

      {/* Camera Reset */}
      <button
        type="button"
        onClick={onResetCamera}
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: 4,
          border: '1px solid var(--border-subtle)',
          borderRadius: 6,
          padding: '3px 8px',
          fontSize: 11,
          fontWeight: 600,
          cursor: 'pointer',
          background: '#ffffff',
          color: 'var(--text-secondary)',
        }}
        title="Reset camera to site bounds"
      >
        <RotateCcw size={12} />
        Reset
      </button>

      {/* Interactive Roof Boundary Editor */}
      {!editingRoof ? (
        <button
          type="button"
          onClick={onStartEditRoof}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 4,
            border: hasCustomFootprint ? '1px solid #d97706' : '1px solid var(--border-subtle)',
            borderRadius: 6,
            padding: '3px 8px',
            fontSize: 11,
            fontWeight: 600,
            cursor: 'pointer',
            background: hasCustomFootprint ? '#fef3c7' : '#ffffff',
            color: hasCustomFootprint ? '#92400e' : 'var(--text-secondary)',
          }}
          title="Drag and refine building roof vertices directly on the aerial map"
        >
          <Edit3 size={12} color={hasCustomFootprint ? '#b45309' : '#64748b'} />
          {hasCustomFootprint ? 'Roof (Edited)' : 'Edit Roof'}
        </button>
      ) : (
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
          <button
            type="button"
            onClick={onFinishEditRoof}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 4,
              border: '1px solid #16a34a',
              borderRadius: 6,
              padding: '3px 8px',
              fontSize: 11,
              fontWeight: 600,
              cursor: 'pointer',
              background: '#22c55e',
              color: '#ffffff',
            }}
            title="Save custom roof outline and recalculate solar layout"
          >
            <Check size={12} />
            Save & Recalculate
          </button>
          <button
            type="button"
            onClick={onCancelEditRoof}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 2,
              border: '1px solid var(--border-subtle)',
              borderRadius: 6,
              padding: '3px 6px',
              fontSize: 11,
              fontWeight: 600,
              cursor: 'pointer',
              background: '#ffffff',
              color: 'var(--text-secondary)',
            }}
            title="Discard changes and exit edit mode"
          >
            <X size={12} />
            Cancel
          </button>
        </div>
      )}

      {hasCustomFootprint && !editingRoof && onResetCustomFootprint && (
        <button
          type="button"
          onClick={onResetCustomFootprint}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 3,
            border: '1px solid var(--border-subtle)',
            borderRadius: 6,
            padding: '3px 6px',
            fontSize: 11,
            fontWeight: 500,
            cursor: 'pointer',
            background: '#ffffff',
            color: 'var(--text-secondary)',
          }}
          title="Reset to default automated database footprint"
        >
          <Undo2 size={11} />
          Reset to Auto
        </button>
      )}

      {/* Interactive Blueprint Drag Alignment Mode */}
      <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
        <button
          type="button"
          onClick={onToggleAlignMode}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 5,
            border: alignMode ? '1px solid #2563eb' : '1px solid var(--border-subtle)',
            borderRadius: 6,
            padding: '3px 9px',
            fontSize: 11,
            fontWeight: 600,
            cursor: 'pointer',
            background: alignMode
              ? '#dbeafe'
              : nudgeOffset && (nudgeOffset.east !== 0 || nudgeOffset.north !== 0)
              ? '#eff6ff'
              : '#ffffff',
            color: alignMode
              ? '#1d4ed8'
              : nudgeOffset && (nudgeOffset.east !== 0 || nudgeOffset.north !== 0)
              ? '#2563eb'
              : 'var(--text-secondary)',
            boxShadow: alignMode ? '0 0 0 2px rgba(37, 99, 235, 0.2)' : 'none',
          }}
          title={alignMode ? 'Click to finish aligning blueprint' : 'Drag the blue layout over the house to align with aerial photo'}
        >
          <Move size={12} color={alignMode ? '#1d4ed8' : '#64748b'} />
          {alignMode ? 'Aligning...' : 'Drag Blueprint'}
          {nudgeOffset && (nudgeOffset.east !== 0 || nudgeOffset.north !== 0) && (
            <span style={{ fontSize: 9.5, opacity: 0.85 }}>
              ({nudgeOffset.east > 0 ? `+${nudgeOffset.east}` : nudgeOffset.east}m, {nudgeOffset.north > 0 ? `+${nudgeOffset.north}` : nudgeOffset.north}m)
            </span>
          )}
        </button>

        {alignMode && (
          <button
            type="button"
            className="btn btn-primary"
            onClick={onToggleAlignMode}
            style={{ padding: '3px 8px', fontSize: 11, background: '#16a34a', borderColor: '#16a34a', color: '#ffffff' }}
            title="Lock in new blueprint position"
          >
            <Check size={12} /> Done
          </button>
        )}

        {nudgeOffset && (nudgeOffset.east !== 0 || nudgeOffset.north !== 0) && onResetNudge && (
          <button
            type="button"
            onClick={onResetNudge}
            style={{
              background: 'none',
              border: 'none',
              color: '#dc2626',
              fontSize: 10.5,
              cursor: 'pointer',
              padding: '2px 4px',
              textDecoration: 'underline',
            }}
            title="Reset footprint to original cadastral coordinates"
          >
            Reset
          </button>
        )}
      </div>


      {/* Draw Keep-Out Exclusion Tool */}
      {!drawingKeepOut ? (
        <button
          type="button"
          onClick={onStartKeepOut}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 4,
            border: '1px solid var(--border-subtle)',
            borderRadius: 6,
            padding: '3px 8px',
            fontSize: 11,
            fontWeight: 600,
            cursor: 'pointer',
            background: '#ffffff',
            color: '#dc2626',
          }}
          title="Click on the map to trace and exclude courtyards or rooftop obstacles"
        >
          <Ban size={12} />
          Keep-Out
        </button>
      ) : (
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
          <button
            type="button"
            onClick={onFinishKeepOut}
            disabled={keepOutPtsCount < 3}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 4,
              border: '1px solid #dc2626',
              borderRadius: 6,
              padding: '3px 8px',
              fontSize: 11,
              fontWeight: 600,
              cursor: keepOutPtsCount >= 3 ? 'pointer' : 'not-allowed',
              background: keepOutPtsCount >= 3 ? '#ef4444' : '#fee2e2',
              color: keepOutPtsCount >= 3 ? '#ffffff' : '#991b1b',
            }}
            title="Save keep-out exclusion zone and recalculate layout"
          >
            <Check size={12} />
            Save ({keepOutPtsCount} pts)
          </button>
          <button
            type="button"
            onClick={onCancelKeepOut}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 2,
              border: '1px solid var(--border-subtle)',
              borderRadius: 6,
              padding: '3px 6px',
              fontSize: 11,
              fontWeight: 600,
              cursor: 'pointer',
              background: '#ffffff',
              color: 'var(--text-secondary)',
            }}
          >
            <X size={12} />
            Cancel
          </button>
        </div>
      )}

      {exclusionsCount > 0 && onClearExclusions && (
        <button
          type="button"
          onClick={onClearExclusions}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 4,
            border: '1px solid var(--border-subtle)',
            borderRadius: 6,
            padding: '3px 8px',
            fontSize: 11,
            fontWeight: 500,
            cursor: 'pointer',
            background: '#fff1f2',
            color: '#e11d48',
          }}
          title="Clear all manual exclusion zones"
        >
          Clear ({exclusionsCount})
        </button>
      )}
    </div>
  );
};
