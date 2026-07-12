import React from 'react';

const EXAMPLES = [
  'Total sales by category last month',
  'Top 10 products by revenue this quarter',
  'Average order value by region',
  'Monthly sales trend over the last year',
  'Count of orders by status',
];

export default function ExampleChips({ onSelect }) {
  return (
    <div className="example-chips">
      {EXAMPLES.map((text, i) => (
        <button
          key={i}
          className="chip"
          onClick={() => onSelect?.(text)}
          title="Use this example"
        >
          {text}
        </button>
      ))}
    </div>
  );
}