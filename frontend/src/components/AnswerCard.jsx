import React, { useState } from 'react';

export default function AnswerCard({ sql, insights, recommendations, executionResult }) {
  const [showSql, setShowSql] = useState(false);
  const [copied, setCopied] = useState(false);

  const copySql = () => {
    if (!sql) return;
    navigator.clipboard.writeText(sql).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };

  const rowCount = executionResult?.row_count ?? 0;

  return (
    <div className="card answer-card">
      <h3>Answer</h3>

      {insights && (
        <div className="answer-text">
          <div className="section-title">Insights</div>
          <p>{insights}</p>
        </div>
      )}

      {recommendations && (
        <div className="answer-text">
          <div className="section-title">Recommendations</div>
          <p>{recommendations}</p>
        </div>
      )}

      {sql && (
        <div className="sql-block">
          <div className="sql-header">
            <span>Generated SQL</span>
            <div className="button-row">
              <button className="btn-secondary" onClick={() => setShowSql(!showSql)}>
                {showSql ? 'Hide SQL' : 'Show SQL'}
              </button>
              <button className="btn-secondary" onClick={copySql}>
                {copied ? 'Copied!' : 'Copy SQL'}
              </button>
            </div>
          </div>
          {showSql && (
            <pre className="sql-pre">
              <code>{sql}</code>
            </pre>
          )}
        </div>
      )}

      {rowCount > 0 && (
        <p className="muted">{rowCount} row{rowCount === 1 ? '' : 's'} returned.</p>
      )}
    </div>
  );
}