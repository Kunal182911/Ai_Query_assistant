import React, { useState } from 'react';

export default function QuestionInput({ value, onChange, onSubmit, loading }) {
  const [local, setLocal] = useState(value || '');

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!local.trim()) return;
    onSubmit(local.trim());
  };

  return (
    <form className="question-form" onSubmit={handleSubmit}>
      <label htmlFor="question">Ask a question about your data</label>
      <textarea
        id="question"
        value={local}
        onChange={(e) => {
          setLocal(e.target.value);
          onChange?.(e.target.value);
        }}
        placeholder="e.g., What were total sales by category last month?"
        rows={3}
      />
      <div className="button-row">
        <button className="btn-primary" type="submit" disabled={loading || !local.trim()}>
          {loading ? 'Thinking...' : 'Ask'}
        </button>
      </div>
    </form>
  );
}