import React from 'react';
import { Car, Flame, Leaf, Sparkles, Trees } from 'lucide-react';

interface EnvironmentalImpactWidgetProps {
  co2TonnesPerYear: number;
  capacityKwp?: number;
}

export const EnvironmentalImpactWidget: React.FC<EnvironmentalImpactWidgetProps> = ({
  co2TonnesPerYear,
  capacityKwp,
}) => {
  const lifetime25YrTonnes = Number((co2TonnesPerYear * 25).toFixed(1));
  const treesPlantedAnnual = Math.round(co2TonnesPerYear * 16.5);
  const treesPlanted25Yr = Math.round(lifetime25YrTonnes * 16.5);
  const carKmAbatedAnnual = Math.round(co2TonnesPerYear * 4100);
  const barrelsOilAvoided25Yr = Math.round(lifetime25YrTonnes * 2.3);

  return (
    <div
      className="card"
      style={{
        padding: '18px 20px',
        background: 'linear-gradient(135deg, #f0fdf4 0%, #ffffff 60%)',
        borderColor: '#bbf7d0',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 14 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 14, color: '#166534' }}>
            <Leaf size={16} color="#15803d" />
            <span>Environmental Impact &amp; Decarbonization</span>
          </div>
          <p style={{ margin: '2px 0 0', fontSize: 12, color: '#15803d' }}>
            Tangible greenhouse gas abatement verified for{' '}
            {capacityKwp ? `this ${capacityKwp} kWp rooftop installation` : 'this rooftop installation'}
          </p>
        </div>
        <div className="badge badge-success" style={{ fontSize: 11.5, fontWeight: 700 }}>
          <Sparkles size={11} />
          {co2TonnesPerYear} t CO₂ / Year
        </div>
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
          gap: 12,
        }}
        className="tabular-nums"
      >
        <div
          style={{
            background: 'rgba(255, 255, 255, 0.8)',
            padding: '10px 12px',
            borderRadius: 10,
            border: '1px solid rgba(22, 101, 52, 0.12)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 5, color: '#166534', fontSize: 11, fontWeight: 600 }}>
            <Trees size={13} color="#15803d" />
            TREES PLANTED EQUIV.
          </div>
          <div style={{ fontSize: 18, fontWeight: 800, color: '#14532d', marginTop: 2 }}>
            {treesPlantedAnnual.toLocaleString()}
          </div>
          <div style={{ fontSize: 11, color: '#166534' }}>
            {treesPlanted25Yr.toLocaleString()} over 25 yrs
          </div>
        </div>

        <div
          style={{
            background: 'rgba(255, 255, 255, 0.8)',
            padding: '10px 12px',
            borderRadius: 10,
            border: '1px solid rgba(22, 101, 52, 0.12)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 5, color: '#166534', fontSize: 11, fontWeight: 600 }}>
            <Car size={13} color="#15803d" />
            KM DRIVING AVOIDED
          </div>
          <div style={{ fontSize: 18, fontWeight: 800, color: '#14532d', marginTop: 2 }}>
            {carKmAbatedAnnual.toLocaleString()} km
          </div>
          <div style={{ fontSize: 11, color: '#166534' }}>
            passenger car equiv./yr
          </div>
        </div>

        <div
          style={{
            background: 'rgba(255, 255, 255, 0.8)',
            padding: '10px 12px',
            borderRadius: 10,
            border: '1px solid rgba(22, 101, 52, 0.12)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 5, color: '#166534', fontSize: 11, fontWeight: 600 }}>
            <Flame size={13} color="#15803d" />
            BARRELS OIL AVOIDED
          </div>
          <div style={{ fontSize: 18, fontWeight: 800, color: '#14532d', marginTop: 2 }}>
            {barrelsOilAvoided25Yr.toLocaleString()}
          </div>
          <div style={{ fontSize: 11, color: '#166534' }}>
            barrels oil over 25 yrs
          </div>
        </div>

        <div
          style={{
            background: 'rgba(255, 255, 255, 0.8)',
            padding: '10px 12px',
            borderRadius: 10,
            border: '1px solid rgba(22, 101, 52, 0.12)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 5, color: '#166534', fontSize: 11, fontWeight: 600 }}>
            <Leaf size={13} color="#15803d" />
            LIFETIME CARBON OFFSET
          </div>
          <div style={{ fontSize: 18, fontWeight: 800, color: '#14532d', marginTop: 2 }}>
            {lifetime25YrTonnes} t
          </div>
          <div style={{ fontSize: 11, color: '#166534' }}>
            CO₂ offset over 25 years
          </div>
        </div>
      </div>
    </div>
  );
};
