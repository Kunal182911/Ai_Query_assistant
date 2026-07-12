import React from 'react';

export default function RecommendationsCard({ recommendations }) {
  if (!recommendations) return null;
  return (
    <div className="card recommendations-card">
      <h3>Recommendations</h3>
      <p>{recommendations}</p>
    </div>
  );
}