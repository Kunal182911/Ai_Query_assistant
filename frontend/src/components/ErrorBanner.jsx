import React from 'react';

export default function ErrorBanner({ message, onDismiss }) {
  if (!message) return null;
  return (
    <div className="error-banner" onClick={onDismiss}>
      <span>{message}</span>
      <span className="error-dismiss">✕</span>
    </div>
  );
}