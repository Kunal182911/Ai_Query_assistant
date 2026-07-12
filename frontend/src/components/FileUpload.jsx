import React, { useState, useCallback } from 'react';
import { uploadDataset } from '../api/client';

export default function FileUpload({ onUploaded }) {
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const inputRef = React.useRef(null);

  const handleDrop = useCallback((e) => {
    e.preventDefault();
    const f = e.dataTransfer.files[0];
    if (f) setFile(f);
  }, []);

  const handleChange = (e) => {
    const f = e.target.files[0];
    if (f) setFile(f);
  };

  const handleUpload = async () => {
    if (!file) return;
    setLoading(true);
    setError('');
    setResult(null);
    try {
      const data = await uploadDataset(file);
      setResult(data);
      onUploaded?.(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const renderCleaningSummary = (cleaning) => {
    if (!cleaning) return null;
    const parts = [];
    if (cleaning.rows_dropped_footer) parts.push(`${cleaning.rows_dropped_footer} footer rows dropped`);
    if (cleaning.rows_dropped_duplicate) parts.push(`${cleaning.rows_dropped_duplicate} duplicates dropped`);
    if (cleaning.dates_unparsed_count) parts.push(`${cleaning.dates_unparsed_count} dates unparsed and dropped`);
    if (cleaning.columns_dropped_empty?.length) parts.push(`${cleaning.columns_dropped_empty.length} empty columns removed`);
    const summary = parts.join('. ') || 'No cleaning actions needed.';
    return <p className="cleaning-summary">{summary}.</p>;
  };

  return (
    <div className="card">
      <h3>Upload Dataset</h3>
      <div
        className="drop-zone"
        onDrop={handleDrop}
        onDragOver={(e) => e.preventDefault()}
        onClick={() => inputRef.current?.click()}
        style={{ cursor: 'pointer' }}
      >
        <p>Drag & drop a CSV/Excel file here, or click to browse.</p>
        <input ref={inputRef} type="file" accept=".csv,.xls,.xlsx" onChange={handleChange} style={{ display: 'none' }} />
      </div>
      {file && (
        <div className="file-name" style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <span>Selected: {file.name}</span>
          <button className="btn-secondary" onClick={() => setFile(null)} style={{ padding: '4px 8px', fontSize: '0.8em' }}>Remove</button>
        </div>
      )}
      <button className="btn-primary" onClick={handleUpload} disabled={!file || loading}>
        {loading ? 'Uploading...' : 'Upload'}
      </button>
      {error && <div className="error">{error}</div>}
      {result && (
        <div className="result-box">
          <h4>Upload Complete</h4>
          <p>Dataset: {result.name}</p>
          <p>Rows: {result.row_count} | Columns: {result.column_count}</p>
          {renderCleaningSummary(result.cleaning_report)}
        </div>
      )}
    </div>
  );
}