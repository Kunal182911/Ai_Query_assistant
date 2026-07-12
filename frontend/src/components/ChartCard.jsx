import React, { useEffect, useRef } from 'react';

export default function ChartCard({ chartHtml, chartJson, chartType, forecastData }) {
  const chartRef = useRef(null);
  const forecastRef = useRef(null);

  useEffect(() => {
    if (chartJson && chartRef.current && window.Plotly) {
      window.Plotly.newPlot(chartRef.current, chartJson.data, chartJson.layout);
    }
  }, [chartJson]);

  useEffect(() => {
    if (forecastData?.chart_json && forecastRef.current && window.Plotly) {
      window.Plotly.newPlot(forecastRef.current, forecastData.chart_json.data, forecastData.chart_json.layout);
    }
  }, [forecastData]);
  if (!chartHtml && !forecastData) return null;

  return (
    <div className="card chart-card">
      <h3>Chart</h3>
      {chartJson ? (
        <div ref={chartRef} className="chart-container" style={{ width: '100%', height: '550px' }} />
      ) : chartHtml ? (
        <div className="chart-container" dangerouslySetInnerHTML={{ __html: chartHtml }} />
      ) : null}
      {forecastData && (
        <div className="forecast-section">
          <h4>Forecast</h4>
          <div className="forecast-box">
            <div className="forecast-total">Next month total: {forecastData.next_month_total?.toFixed(2)}</div>
            <div className="forecast-detail">Method: {forecastData.method} | Confidence: {forecastData.confidence}</div>
            <div className="forecast-detail">Range: {forecastData.next_month_lower?.toFixed(2)} – {forecastData.next_month_upper?.toFixed(2)}</div>
          </div>
          {forecastData.chart_json ? (
            <div ref={forecastRef} className="chart-container" style={{ width: '100%', height: '550px' }} />
          ) : forecastData.chart_html ? (
            <div className="chart-container" dangerouslySetInnerHTML={{ __html: forecastData.chart_html }} />
          ) : null}
        </div>
      )}
    </div>
  );
}