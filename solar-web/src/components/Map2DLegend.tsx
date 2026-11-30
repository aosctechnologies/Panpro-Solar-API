import React from 'react';

export interface Map2DLegendProps {
  colorMode: 'heatmap' | 'uniform';
  providerName: string;
}

export const Map2DLegend: React.FC<Map2DLegendProps> = ({ colorMode, providerName }) => {
  return (
    <>
      {colorMode === 'heatmap' && (
        <div
          style={{
            position: 'absolute',
            bottom: 12,
            right: 12,
            background: 'rgba(15, 23, 42, 0.90)',
            color: '#f8fafc',
            padding: '6px 10px',
            borderRadius: 8,
            fontSize: 11,
            display: 'flex',
            flexDirection: 'column',
            gap: 4,
            boxShadow: 'var(--shadow-md)',
            zIndex: 10,
          }}
        >
          <div style={{ fontWeight: 600, fontSize: 10.5, color: '#94a3b8' }}>
            Solar Access Irradiance
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ color: '#ea580c', fontWeight: 600 }}>56%</span>
            <div
              style={{
                width: 90,
                height: 7,
                borderRadius: 4,
                background: 'linear-gradient(to right, #ea580c, #f59e0b, #eab308, #84cc16)',
              }}
            />
            <span style={{ color: '#84cc16', fontWeight: 600 }}>69%+</span>
          </div>
        </div>
      )}

      {/* Active Aerial Imagery & Map Labels Provider Attribution */}
      <div
        style={{
          position: 'absolute',
          bottom: 10,
          right: colorMode === 'heatmap' ? 140 : 10,
          background: 'rgba(15, 23, 42, 0.78)',
          color: '#cbd5e1',
          fontSize: 10.5,
          padding: '4px 9px',
          borderRadius: 4,
          zIndex: 10,
          pointerEvents: 'none',
          backdropFilter: 'blur(4px)',
          border: '1px solid rgba(255, 255, 255, 0.12)',
        }}
      >
        Aerial: <strong style={{ color: '#ffffff' }}>{providerName}</strong>
      </div>
    </>
  );
};
