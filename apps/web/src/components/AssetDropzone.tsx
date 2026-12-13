import React, { useId, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { uploadAsset } from '../api/client';
import type { AssetUploadResponse, MediaType, ProductName } from '../api/types';
import { useStudioStore } from '../store/useStudioStore';

const MAX_UPLOAD_BYTES = 128 * 1024 * 1024;

export interface AssetDropzoneProps {
  compact?: boolean;
  defaultMediaType?: MediaType;
  productTag?: ProductName;
  testIdPrefix?: string;
  onUploaded?: (record: AssetUploadResponse) => void;
}

export const AssetDropzone: React.FC<AssetDropzoneProps> = ({
  compact = false,
  defaultMediaType = 'image',
  productTag = 'spatial',
  testIdPrefix = 'cas-dropzone',
  onUploaded,
}) => {
  const inputId = useId();
  const { addAsset } = useStudioStore();
  const [dragging, setDragging] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [lastReceipt, setLastReceipt] = useState<AssetUploadResponse | null>(null);

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadAsset(file, defaultMediaType, true),
    onSuccess: (record) => {
      setValidationError(null);
      setLastReceipt(record);
      addAsset({
        id: record.asset_id,
        label: record.filename || `Uploaded ${record.media_type}`,
        product: productTag,
        mediaType: record.media_type,
        sha256: record.payload_sha256,
        storageUri: record.storage_uri,
        c2paVerified: record.c2pa_verified,
      });
      onUploaded?.(record);
    },
  });

  const handleFile = (file: File | undefined) => {
    if (!file) return;
    if (file.size === 0) {
      setValidationError('Empty file rejected: upload a non-empty binary payload.');
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setValidationError('File exceeds 128 MiB Sightline CAS upload limit.');
      return;
    }
    setValidationError(null);
    uploadMutation.mutate(file);
  };

  return (
    <div
      className={`sl-dropzone ${compact ? 'sl-dropzone--compact' : ''} ${
        dragging ? 'sl-dropzone--active' : ''
      }`}
      onDragEnter={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(e) => {
        e.preventDefault();
        setDragging(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        const dropped = e.dataTransfer?.files?.[0];
        handleFile(dropped);
      }}
      data-testid={testIdPrefix}
    >
      <div className="sl-dropzone-row">
        <div className="sl-dropzone-copy">
          <span className="sd-vision-eyebrow">
            {compact ? 'CAS Dropzone' : 'Drag-and-Drop CAS Asset Upload (POST /v1/assets/upload)'}
          </span>
          <span className="sl-claim-coords">
            {uploadMutation.isPending
              ? 'Hashing & pinning to content-addressed store...'
              : 'Drop image/video/SAR payload or select file (<= 128 MiB)'}
          </span>
        </div>
        <label htmlFor={inputId} className="sd-btn">
          {uploadMutation.isPending ? 'Uploading...' : 'Select File'}
        </label>
        <input
          id={inputId}
          type="file"
          className="sl-sr-only"
          data-testid={`${testIdPrefix}-input`}
          onChange={(e) => {
            handleFile(e.target.files?.[0]);
            e.target.value = '';
          }}
        />
      </div>

      {validationError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          {validationError}
        </div>
      )}

      {uploadMutation.isError && (
        <div className="sl-status-banner sl-status-banner--error" role="alert">
          Upload failed: {(uploadMutation.error as Error).message}
        </div>
      )}

      {lastReceipt && (
        <div className="sl-dropzone-receipt" data-testid={`${testIdPrefix}-receipt`}>
          <div className="sl-gate-top">
            <span className="sl-gate-name">{lastReceipt.filename}</span>
            <span className="sd-pill sd-pill--ok">
              {lastReceipt.c2pa_verified ? 'C2PA PINNED' : 'CAS PINNED'} · {lastReceipt.byte_size} B
            </span>
          </div>
          <code className="sl-flywheel-hash" data-testid={`${testIdPrefix}-sha`}>
            {lastReceipt.payload_sha256}
          </code>
        </div>
      )}
    </div>
  );
};
