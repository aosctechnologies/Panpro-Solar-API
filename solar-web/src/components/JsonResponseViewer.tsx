import React, { useMemo, useState } from 'react';
import { Copy, Check, Download, FileJson } from 'lucide-react';
import type { QuoteResponseData } from '../types/solar';

interface JsonResponseViewerProps {
  data: QuoteResponseData;
}

type SectionKey =
  | 'all'
  | 'building_heights'
  | 'roof_facets'
  | 'placement'
  | 'energy_yield'
  | 'system_bom'
  | 'financials'
  | 'geojson';

const SECTIONS: { id: SectionKey; label: string }[] = [
  { id: 'all', label: 'All (Full Payload)' },
  { id: 'building_heights', label: 'Building Heights' },
  { id: 'roof_facets', label: 'Roof Facets' },
  { id: 'placement', label: 'Placement' },
  { id: 'energy_yield', label: 'Energy Yield' },
  { id: 'system_bom', label: 'System BOM' },
  { id: 'financials', label: 'Financials' },
  { id: 'geojson', label: 'GeoJSON Vectors' },
];

export const JsonResponseViewer: React.FC<JsonResponseViewerProps> = ({ data }) => {
  const [activeSection, setActiveSection] = useState<SectionKey>('all');
  const [copied, setCopied] = useState(false);

  const selectedData = useMemo(() => {
    if (activeSection === 'all') return data;
    return {
      location: data.location,
      [activeSection]: data[activeSection],
    };
  }, [data, activeSection]);

  const jsonString = useMemo(() => {
    return JSON.stringify(selectedData, null, 2);
  }, [selectedData]);

  const stats = useMemo(() => {
    const bytes = new Blob([jsonString]).size;
    const kb = (bytes / 1024).toFixed(1);
    const lines = jsonString.split('\n').length;
    return { kb, lines };
  }, [jsonString]);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(jsonString);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback if clipboard API is restricted
      const textarea = document.createElement('textarea');
      textarea.value = jsonString;
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand('copy');
      document.body.removeChild(textarea);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  }

  function handleDownload() {
    const blob = new Blob([jsonString], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    const bldg = data.location.building_name
      ? data.location.building_name.toLowerCase().replace(/[^a-z0-9]+/g, '-')
      : 'site-analysis';
    link.href = url;
    link.download = `${bldg}-${activeSection}.json`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  // Tokenize and syntax highlight JSON lines
  const highlightedLines = useMemo(() => {
    return jsonString.split('\n').map((line, idx) => {
      // Key: "key":
      const formatted = line.replace(
        /("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*")(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?/g,
        (match) => {
          if (/^"/.test(match)) {
            if (/:$/.test(match)) {
              // Object Key
              return `<span style="color: #60a5fa; font-weight: 500;">${match}</span>`;
            }
            // String Value
            return `<span style="color: #f59e0b;">${match}</span>`;
          }
          if (/true|false/.test(match)) {
            // Boolean
            return `<span style="color: #c084fc; font-weight: 500;">${match}</span>`;
          }
          if (/null/.test(match)) {
            // Null
            return `<span style="color: #94a3b8; font-style: italic;">${match}</span>`;
          }
          // Number
          return `<span style="color: #34d399;">${match}</span>`;
        },
      );

      return (
        <div key={idx} style={{ display: 'flex', minHeight: 20 }}>
          <span
            style={{
              width: 44,
              textAlign: 'right',
              paddingRight: 14,
              userSelect: 'none',
              color: '#64748b',
              fontSize: 11,
              fontFamily: 'ui-monospace, monospace',
            }}
          >
            {idx + 1}
          </span>
          <span
            style={{ flex: 1, whiteSpace: 'pre', fontFamily: 'ui-monospace, monospace' }}
            dangerouslySetInnerHTML={{ __html: formatted }}
          />
        </div>
      );
    });
  }, [jsonString]);

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        height: 480,
        background: '#0f172a',
        color: '#f8fafc',
        borderRadius: '0 0 var(--radius-md) var(--radius-md)',
        overflow: 'hidden',
      }}
    >
      {/* Top Filter & Actions Bar */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '8px 14px',
          background: '#1e293b',
          borderBottom: '1px solid #334155',
          flexWrap: 'wrap',
          gap: 8,
        }}
      >
        {/* Section Pills */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          <span style={{ fontSize: 11.5, color: '#94a3b8', display: 'flex', alignItems: 'center', gap: 4, marginRight: 2 }}>
            <FileJson size={14} color="#38bdf8" />
            <span>Section:</span>
          </span>
          {SECTIONS.map((sec) => {
            const isActive = activeSection === sec.id;
            return (
              <button
                key={sec.id}
                type="button"
                onClick={() => setActiveSection(sec.id)}
                style={{
                  background: isActive ? '#38bdf8' : '#334155',
                  color: isActive ? '#0f172a' : '#cbd5e1',
                  border: 'none',
                  borderRadius: 12,
                  padding: '3px 10px',
                  fontSize: 11,
                  fontWeight: isActive ? 600 : 400,
                  cursor: 'pointer',
                  transition: 'background 0.15s ease',
                }}
              >
                {sec.label}
              </button>
            );
          })}
        </div>

        {/* Action Controls */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 11, color: '#94a3b8', fontFamily: 'ui-monospace, monospace' }}>
            {stats.lines} lines &middot; {stats.kb} KB
          </span>
          <button
            type="button"
            onClick={handleCopy}
            className="btn"
            style={{
              padding: '4px 10px',
              fontSize: 12,
              background: '#334155',
              color: '#f8fafc',
              border: '1px solid #475569',
              display: 'flex',
              alignItems: 'center',
              gap: 5,
              borderRadius: 6,
            }}
            title="Copy JSON to clipboard"
          >
            {copied ? <Check size={13} color="#4ade80" /> : <Copy size={13} />}
            <span>{copied ? 'Copied!' : 'Copy JSON'}</span>
          </button>
          <button
            type="button"
            onClick={handleDownload}
            className="btn"
            style={{
              padding: '4px 10px',
              fontSize: 12,
              background: '#38bdf8',
              color: '#0f172a',
              border: 'none',
              fontWeight: 500,
              display: 'flex',
              alignItems: 'center',
              gap: 5,
              borderRadius: 6,
            }}
            title="Download JSON file"
          >
            <Download size={13} />
            <span>Download .json</span>
          </button>
        </div>
      </div>

      {/* Code Editor Body */}
      <div
        role="region"
        aria-label="Formatted JSON Response"
        style={{
          flex: 1,
          overflow: 'auto',
          padding: '12px 0',
          fontSize: 12,
          lineHeight: '20px',
          background: '#090d16',
        }}
      >
        {highlightedLines}
      </div>
    </div>
  );
};
