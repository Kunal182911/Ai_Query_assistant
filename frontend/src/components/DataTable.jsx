import React, { useState } from 'react';

export default function DataTable({ columns, rows, rowCount }) {
  const [open, setOpen] = useState(false);
  if (!columns || !rows || rows.length === 0) return null;

  const preview = rows.slice(0, 50);

  return (
    <div className="card data-table-card">
      <div className="data-table-header">
        <h3>Query Results</h3>
        <span className="muted">{rowCount ?? rows.length} rows</span>
        <button className="btn-secondary" onClick={() => setOpen(!open)}>
          {open ? 'Hide Table' : 'Show Table'}
        </button>
      </div>
      {open && (
        <div className="table-wrapper">
          <table>
            <thead>
              <tr>{columns.map((c, i) => <th key={i}>{c}</th>)}</tr>
            </thead>
            <tbody>
              {preview.map((row, i) => (
                <tr key={i}>{row.map((cell, j) => <td key={j}>{cell != null ? String(cell) : ''}</td>)}</tr>
              ))}
            </tbody>
          </table>
          {(rowCount ?? rows.length) > 50 && (
            <p className="muted">Showing first 50 rows.</p>
          )}
        </div>
      )}
    </div>
  );
}
