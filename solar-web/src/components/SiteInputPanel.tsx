import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Country, State, City } from 'country-state-city';
import { MapPin, SlidersHorizontal, Play, Search } from 'lucide-react';
import type { AddressSuggestion, GridPhase, QuoteRequest, RoofMaterial } from '../types/solar';
import { fetchAddressSuggestions } from '../api/solarClient';
import { CurrencySelect } from './CurrencySelect';
import { AuTariffControl, type AppliedTariffSelection } from './AuTariffControl';
import { DsmUploadCard } from './DsmUploadCard';
import { inputStyle, labelStyle } from '../styles/formStyles';

interface SiteInputPanelProps {
  loading: boolean;
  onSubmit: (req: QuoteRequest) => void;
}

export const SiteInputPanel: React.FC<SiteInputPanelProps> = ({ loading, onSubmit }) => {
  const [mode, setMode] = useState<'address' | 'coords'>('address');

  // Cascading Country -> State -> City dropdowns (defaults to Global Search across all countries)
  const countries = useMemo(() => Country.getAllCountries(), []);
  const [countryCode, setCountryCode] = useState('');
  const [stateCode, setStateCode] = useState('');
  const [cityName, setCityName] = useState('');

  const states = useMemo(
    () => (countryCode ? State.getStatesOfCountry(countryCode) : []),
    [countryCode],
  );
  const cities = useMemo(
    () => (countryCode && stateCode ? City.getCitiesOfState(countryCode, stateCode) : []),
    [countryCode, stateCode],
  );

  const selectedCountry = useMemo(
    () => countries.find((c) => c.isoCode === countryCode),
    [countries, countryCode],
  );
  const selectedState = useMemo(
    () => states.find((s) => s.isoCode === stateCode),
    [states, stateCode],
  );

  // Full address + autocomplete suggestions
  const [address, setAddress] = useState('');
  const [selectedCoords, setSelectedCoords] = useState<{
    lat: number;
    lon: number;
    postcode?: string | null;
    state?: string | null;
  } | null>(null);
  const [suggestions, setSuggestions] = useState<AddressSuggestion[]>([]);
  const [searchingAddr, setSearchingAddr] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const suppressNextFetchRef = useRef(false);

  // Direct lat/lon inputs
  const [lat, setLat] = useState('-34.92878');
  const [lon, setLon] = useState('138.59113');

  // Optional DSM upload
  const [dsmId, setDsmId] = useState<string | undefined>(undefined);
  const [uploadingDsm, setUploadingDsm] = useState(false);

  // Quotation & engineering parameters
  const [showAdvanced, setShowAdvanced] = useState(true);
  const [monthlyKwh, setMonthlyKwh] = useState('550');
  const [electricityRate, setElectricityRate] = useState('0.28');
  const [feedInTariff, setFeedInTariff] = useState('0.07');
  const [tariffMeta, setTariffMeta] = useState<{
    planId: string;
    sourceLabel: string;
    dailySupplyCharge?: number;
  } | null>(null);
  const [currency, setCurrency] = useState('AUD');
  const [roofMaterial, setRoofMaterial] = useState<RoofMaterial>('tile');
  const [gridPhase, setGridPhase] = useState<GridPhase>('single');
  const [includeBattery, setIncludeBattery] = useState(false);
  const [batteryKwh, setBatteryKwh] = useState('10');
  const [incentiveAmount, setIncentiveAmount] = useState('0');
  const [minSolarAccess, setMinSolarAccess] = useState('0.55');
  const [panelWatts, setPanelWatts] = useState('430');

  useEffect(() => {
    if (mode !== 'address') return;
    if (suppressNextFetchRef.current) {
      suppressNextFetchRef.current = false;
      return;
    }
    const trimmed = address.trim();
    if (trimmed.length < 3) {
      setSuggestions([]);
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setSearchingAddr(true);
      try {
        const res = await fetchAddressSuggestions(
          trimmed,
          {
            countryCode: countryCode || undefined,
            state: selectedState?.name,
            city: cityName || undefined,
          },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setSuggestions(res);
          setShowSuggestions(true);
        }
      } catch {
        if (!controller.signal.aborted) setSuggestions([]);
      } finally {
        if (!controller.signal.aborted) setSearchingAddr(false);
      }
    }, 300);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [address, mode, countryCode, selectedState?.name, cityName]);

  function handleCountryChange(code: string) {
    setCountryCode(code);
    setStateCode('');
    setCityName('');
    setSelectedCoords(null);
  }

  function handleStateChange(code: string) {
    setStateCode(code);
    setCityName('');
    setSelectedCoords(null);
  }

  function handlePickSuggestion(s: AddressSuggestion) {
    suppressNextFetchRef.current = true;
    setAddress(s.display_name);
    setSelectedCoords({ lat: s.lat, lon: s.lon, postcode: s.postcode, state: s.state });
    setLat(String(s.lat));
    setLon(String(s.lon));
    setSuggestions([]);
    setShowSuggestions(false);

    // Auto-detect & sync Country
    let matchedCountryCode = countryCode;
    if (s.country_code) {
      const match = countries.find(
        (c) => c.isoCode.toUpperCase() === s.country_code?.toUpperCase(),
      );
      if (match) {
        matchedCountryCode = match.isoCode;
        setCountryCode(match.isoCode);
      }
    } else if (s.country) {
      const match = countries.find(
        (c) => c.name.toLowerCase() === s.country?.toLowerCase(),
      );
      if (match) {
        matchedCountryCode = match.isoCode;
        setCountryCode(match.isoCode);
      }
    }

    // Auto-detect & sync State & City
    if (matchedCountryCode && (s.state || s.display_name)) {
      const countryStates = State.getStatesOfCountry(matchedCountryCode);
      const matchState = countryStates.find(
        (st) =>
          (s.state && st.name.toLowerCase() === s.state.toLowerCase()) ||
          (s.state && st.isoCode.toLowerCase() === s.state.toLowerCase()) ||
          s.display_name.toLowerCase().includes(st.name.toLowerCase()),
      );
      if (matchState) {
        setStateCode(matchState.isoCode);
        if (s.city || s.display_name) {
          const stateCities = City.getCitiesOfState(matchedCountryCode, matchState.isoCode);
          const matchCity = stateCities.find(
            (ct) =>
              (s.city && ct.name.toLowerCase() === s.city.toLowerCase()) ||
              s.display_name.toLowerCase().includes(ct.name.toLowerCase()),
          );
          if (matchCity) {
            setCityName(matchCity.name);
          } else if (s.city) {
            setCityName(s.city);
          }
        }
      } else if (s.city) {
        setCityName(s.city);
      }
    } else if (s.city) {
      setCityName(s.city);
    }
  }

  function handleApplyTariff(sel: AppliedTariffSelection) {
    setElectricityRate(sel.electricityRate);
    setFeedInTariff(sel.feedInTariff);
    setTariffMeta({
      planId: sel.planId,
      sourceLabel: sel.sourceLabel,
      dailySupplyCharge: sel.dailySupplyCharge,
    });
  }

  function buildFullAddress(): string {
    const parts = [address.trim()];
    const lower = address.toLowerCase();
    if (cityName && !lower.includes(cityName.toLowerCase())) parts.push(cityName);
    if (selectedState?.name && !lower.includes(selectedState.name.toLowerCase())) {
      parts.push(selectedState.name);
    }
    if (selectedCountry?.name && !lower.includes(selectedCountry.name.toLowerCase())) {
      parts.push(selectedCountry.name);
    }
    return parts.filter(Boolean).join(', ');
  }

  function handleFormSubmit(e: React.FormEvent) {
    e.preventDefault();
    setShowSuggestions(false);

    const locationPayload =
      mode === 'coords'
        ? { lat: Number(lat), lon: Number(lon) }
        : selectedCoords
          ? { address: address.trim(), lat: selectedCoords.lat, lon: selectedCoords.lon }
          : { address: buildFullAddress() };

    const req: QuoteRequest = {
      ...locationPayload,
      dsm_id: dsmId,
      radius_m: 55,
      panel_width_m: 1.134,
      panel_height_m: 1.722,
      panel_watts: Number(panelWatts) || 430,
      setback_m: 0.5,
      min_solar_access: Number(minSolarAccess) || 0.7,
      system_losses: 0.14,
      monthly_consumption_kwh: monthlyKwh ? Number(monthlyKwh) : undefined,
      electricity_rate: Number(electricityRate) || 0.22,
      feed_in_tariff: Number(feedInTariff) || 0.08,
      daily_supply_charge: tariffMeta?.dailySupplyCharge,
      tariff_plan_id: tariffMeta?.planId,
      tariff_source: tariffMeta?.sourceLabel,
      currency: currency.trim() || 'USD',
      roof_material: roofMaterial,
      grid_phase: gridPhase,
      include_battery: includeBattery,
      battery_kwh: includeBattery ? Number(batteryKwh) || 10 : 0,
      incentive_amount: Number(incentiveAmount) || 0,
    };
    onSubmit(req);
  }

  return (
    <form
      onSubmit={handleFormSubmit}
      className="card"
      style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 18, alignSelf: 'start' }}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <h2 style={{ margin: 0, fontSize: 16, fontWeight: 500, display: 'flex', alignItems: 'center', gap: 8, color: 'var(--text-primary)' }}>
          <MapPin size={17} color="var(--color-olive)" style={{ flexShrink: 0 }} />
          <span>Site Details — Panpro Solar API</span>
        </h2>
        <div className="segmented-control" style={{ width: '100%', display: 'flex', padding: 3, boxSizing: 'border-box' }}>
          <button
            type="button"
            className={`segmented-item ${mode === 'address' ? 'segmented-item-active' : ''}`}
            onClick={() => setMode('address')}
            style={{ flex: 1, padding: '7px 14px', fontSize: 13 }}
          >
            Address
          </button>
          <button
            type="button"
            className={`segmented-item ${mode === 'coords' ? 'segmented-item-active' : ''}`}
            onClick={() => setMode('coords')}
            style={{ flex: 1, padding: '7px 14px', fontSize: 13 }}
          >
            Coordinates (Lat / Lon)
          </button>
        </div>
      </div>

      {mode === 'address' ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {/* Country / State / City cascading dropdowns */}
          <div>
            <label htmlFor="site-country" style={labelStyle}>
              Country
            </label>
            <select
              id="site-country"
              value={countryCode}
              onChange={(e) => handleCountryChange(e.target.value)}
              style={inputStyle}
            >
              <option value="">All Countries (Global Search)</option>
              {countries.map((c) => (
                <option key={c.isoCode} value={c.isoCode}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <div>
              <label htmlFor="site-state" style={labelStyle}>
                State / Province
              </label>
              <select
                id="site-state"
                value={stateCode}
                onChange={(e) => handleStateChange(e.target.value)}
                disabled={states.length === 0}
                style={inputStyle}
              >
                <option value="">{states.length ? 'Select State...' : 'N/A'}</option>
                {states.map((s) => (
                  <option key={s.isoCode} value={s.isoCode}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="site-city" style={labelStyle}>
                City
              </label>
              <select
                id="site-city"
                value={cityName}
                onChange={(e) => {
                  setCityName(e.target.value);
                  setSelectedCoords(null);
                }}
                disabled={cities.length === 0}
                style={inputStyle}
              >
                <option value="">{cities.length ? 'Select City...' : 'All / N/A'}</option>
                {cities.map((ct) => (
                  <option key={`${ct.name}-${ct.latitude}-${ct.longitude}`} value={ct.name}>
                    {ct.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Full Address with Autocomplete Suggestions */}
          <div style={{ position: 'relative' }}>
            <label htmlFor="site-address" style={labelStyle}>
              Full Street Address *
            </label>
            <div style={{ position: 'relative' }}>
              <input
                id="site-address"
                type="text"
                required
                autoComplete="off"
                value={address}
                onFocus={() => {
                  if (suggestions.length > 0) setShowSuggestions(true);
                }}
                onChange={(e) => {
                  setAddress(e.target.value);
                  setSelectedCoords(null);
                }}
                placeholder="Type any address, road, landmark, or city worldwide..."
                style={{ ...inputStyle, paddingRight: 28 }}
              />
              <Search
                size={14}
                color="var(--text-muted)"
                style={{ position: 'absolute', right: 9, top: '50%', transform: 'translateY(-50%)', pointerEvents: 'none' }}
              />
            </div>

            {searchingAddr && (
              <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 3 }}>
                Searching address suggestions globally...
              </div>
            )}

            {!searchingAddr && showSuggestions && suggestions.length === 0 && address.trim().length >= 3 && (
              <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 3 }}>
                No matching addresses found
                {countryCode
                  ? ` in ${[cityName, selectedState?.name, selectedCountry?.name].filter(Boolean).join(', ')}`
                  : ' globally'}. You can still submit the full address directly.
              </div>
            )}

            {showSuggestions && suggestions.length > 0 && (
              <ul
                role="listbox"
                aria-label="Address suggestions"
                style={{
                  position: 'absolute',
                  zIndex: 30,
                  left: 0,
                  right: 0,
                  top: '100%',
                  margin: '4px 0 0',
                  padding: 4,
                  listStyle: 'none',
                  background: 'var(--bg-surface)',
                  border: '1px solid var(--border-strong)',
                  borderRadius: 'var(--radius-sm)',
                  boxShadow: 'var(--shadow-md)',
                  maxHeight: 220,
                  overflowY: 'auto',
                }}
              >
                {suggestions.map((s, idx) => (
                  <li key={`${s.lat}-${s.lon}-${idx}`}>
                    <button
                      type="button"
                      onClick={() => handlePickSuggestion(s)}
                      style={{
                        width: '100%',
                        textAlign: 'left',
                        background: 'none',
                        border: 'none',
                        padding: '7px 8px',
                        borderRadius: 4,
                        fontSize: 12,
                        cursor: 'pointer',
                        color: 'var(--text-primary)',
                      }}
                      onMouseEnter={(e) => {
                        e.currentTarget.style.background = 'var(--bg-subtle)';
                      }}
                      onMouseLeave={(e) => {
                        e.currentTarget.style.background = 'transparent';
                      }}
                    >
                      {s.display_name}
                    </button>
                  </li>
                ))}
              </ul>
            )}


          </div>
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
          <div>
            <label htmlFor="site-lat" style={labelStyle}>
              Latitude *
            </label>
            <input
              id="site-lat"
              type="number"
              step="any"
              required
              min={-90}
              max={90}
              value={lat}
              onChange={(e) => setLat(e.target.value)}
              style={inputStyle}
            />
          </div>
          <div>
            <label htmlFor="site-lon" style={labelStyle}>
              Longitude *
            </label>
            <input
              id="site-lon"
              type="number"
              step="any"
              required
              min={-180}
              max={180}
              value={lon}
              onChange={(e) => setLon(e.target.value)}
              style={inputStyle}
            />
          </div>
        </div>
      )}

      {/* Optional DSM GeoTIFF Upload */}
      <DsmUploadCard onDsmReady={setDsmId} onUploadingChange={setUploadingDsm} />

      {/* Collapsible Quotation & Engineering Parameters */}
      <div>
        <button
          type="button"
          onClick={() => setShowAdvanced((v) => !v)}
          style={{
            width: '100%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            background: 'none',
            border: 'none',
            padding: '4px 0',
            cursor: 'pointer',
            color: 'var(--text-primary)',
            fontWeight: 600,
            fontSize: 13,
          }}
        >
          <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <SlidersHorizontal size={14} color="var(--text-secondary)" />
            Quotation &amp; System Parameters
          </span>
          <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
            {showAdvanced ? 'Hide' : 'Show'}
          </span>
        </button>

        {showAdvanced && (
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginTop: 8 }}>
            <div>
              <label htmlFor="q-kwh" style={labelStyle}>Monthly Usage (kWh)</label>
              <input id="q-kwh" type="number" min={1} value={monthlyKwh} onChange={(e) => setMonthlyKwh(e.target.value)} style={inputStyle} />
            </div>
            <div>
              <label htmlFor="q-cur" style={labelStyle}>Currency</label>
              <CurrencySelect id="q-cur" value={currency} onChange={setCurrency} />
            </div>
            <AuTariffControl
              active={
                mode === 'address'
                  ? countryCode === 'AU'
                  : Number(lat) >= -45 && Number(lat) <= -8 && Number(lon) >= 110 && Number(lon) <= 156
              }
              state={
                mode === 'address'
                  ? selectedState?.isoCode || selectedState?.name || selectedCoords?.state || undefined
                  : undefined
              }
              city={mode === 'address' ? cityName || undefined : undefined}
              postcode={mode === 'address' ? selectedCoords?.postcode : undefined}
              lat={mode === 'coords' ? Number(lat) : selectedCoords?.lat}
              lon={mode === 'coords' ? Number(lon) : selectedCoords?.lon}
              onApplyTariff={handleApplyTariff}
              inputStyle={inputStyle}
              labelStyle={labelStyle}
            />
            <div>
              <label htmlFor="q-rate" style={labelStyle}>Import Rate (/kWh)</label>
              <input
                id="q-rate"
                type="number"
                step="0.0001"
                min={0.01}
                value={electricityRate}
                onChange={(e) => {
                  setElectricityRate(e.target.value);
                  setTariffMeta(null);
                }}
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="q-fit" style={labelStyle}>Feed-in Rate (/kWh)</label>
              <input
                id="q-fit"
                type="number"
                step="0.0001"
                min={0}
                value={feedInTariff}
                onChange={(e) => {
                  setFeedInTariff(e.target.value);
                  setTariffMeta(null);
                }}
                style={inputStyle}
              />
            </div>
            <div>
              <label htmlFor="q-roof" style={labelStyle}>Roof Material</label>
              <select id="q-roof" value={roofMaterial} onChange={(e) => setRoofMaterial(e.target.value as RoofMaterial)} style={inputStyle}>
                <option value="tile">Tile</option>
                <option value="metal">Metal</option>
                <option value="shingle">Shingle</option>
                <option value="flat_concrete">Flat Concrete</option>
              </select>
            </div>
            <div>
              <label htmlFor="q-phase" style={labelStyle}>Grid Phase</label>
              <select id="q-phase" value={gridPhase} onChange={(e) => setGridPhase(e.target.value as GridPhase)} style={inputStyle}>
                <option value="single">Single Phase</option>
                <option value="three">Three Phase</option>
              </select>
            </div>
            <div>
              <label htmlFor="q-watts" style={labelStyle}>Panel Watts (W)</label>
              <input id="q-watts" type="number" min={100} max={1000} value={panelWatts} onChange={(e) => setPanelWatts(e.target.value)} style={inputStyle} />
            </div>
            <div>
              <label htmlFor="q-shade" style={labelStyle}>Min Solar Access</label>
              <input id="q-shade" type="number" step="0.05" min={0.1} max={1} value={minSolarAccess} onChange={(e) => setMinSolarAccess(e.target.value)} style={inputStyle} />
            </div>
            <div>
              <label htmlFor="q-inc" style={labelStyle}>Incentive / Rebate</label>
              <input id="q-inc" type="number" min={0} value={incentiveAmount} onChange={(e) => setIncentiveAmount(e.target.value)} style={inputStyle} />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'flex-end' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 600, cursor: 'pointer', paddingBottom: 6 }}>
                <input
                  type="checkbox"
                  checked={includeBattery}
                  onChange={(e) => setIncludeBattery(e.target.checked)}
                />
                Include Battery ({batteryKwh} kWh)
              </label>
              {includeBattery && (
                <input
                  aria-label="Battery kWh"
                  type="number"
                  min={2}
                  max={100}
                  value={batteryKwh}
                  onChange={(e) => setBatteryKwh(e.target.value)}
                  style={inputStyle}
                />
              )}
            </div>
          </div>
        )}
      </div>

      <button
        type="submit"
        className="btn btn-primary"
        disabled={loading || uploadingDsm}
        style={{ width: '100%', padding: '13px 24px', fontSize: 14, fontWeight: 400 }}
      >
        <Play size={15} />
        {loading ? 'analyzing site & generating quote...' : 'Analyze Site & Generate Quote'}
      </button>
    </form>
  );
};
