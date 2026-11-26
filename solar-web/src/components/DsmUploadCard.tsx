import React, { useState } from 'react';
import { CheckCircle2, Upload } from 'lucide-react';
import { uploadDsmGeoTiff } from '../api/solarClient';

interface DsmUploadCardProps {
  onDsmReady: (dsmId: string | undefined) => void;
  onUploadingChange?: (uploading: boolean) => void;
}

export const DsmUploadCard: React.FC<DsmUploadCardProps> = ({ onDsmReady, onUploadingChange }) => {
  const [dsmName, setDsmName] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  async function handleDsmChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    onUploadingChange?.(true);
    setUploadError(null);
    try {
      const res = await uploadDsmGeoTiff(file);
      onDsmReady(res.raster_id);
      setDsmName(res.filename);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Failed to upload GeoTIFF');
      onDsmReady(undefined);
      setDsmName(null);
    } finally {
      setUploading(false);
      onUploadingChange?.(false);
    }
  }

  return (
    <div
      style={{
        padding: 10,
        borderRadius: 'var(--radius-sm)',
        border: '1px dashed var(--border-strong)',
        background: 'var(--bg-app)',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)' }}>
          LiDAR / DSM GeoTIFF (Optional)
        </span>
        <label htmlFor="dsm-upload" className="btn" style={{ padding: '4px 10px', fontSize: 12 }}>
          <Upload size={13} />
          {uploading ? 'Uploading...' : 'Upload .tif'}
        </label>
        <input
          id="dsm-upload"
          type="file"
          accept=".tif,.tiff"
          onChange={handleDsmChange}
          style={{ display: 'none' }}
        />
      </div>
      {dsmName && (
        <div
          style={{
            marginTop: 6,
            fontSize: 11,
            color: 'var(--accent-green)',
            display: 'flex',
            alignItems: 'center',
            gap: 4,
          }}
        >
          <CheckCircle2 size={13} />
          Using DSM: {dsmName}
        </div>
      )}
      {uploadError && (
        <div style={{ marginTop: 6, fontSize: 11, color: 'var(--accent-red)' }}>
          {uploadError}
        </div>
      )}
    </div>
  );
};
