import React, { useState, useEffect } from 'react';
import './App.css';

import { getDatasetInfo } from './api/client';
import FileUpload from './components/FileUpload';
import QuestionInput from './components/QuestionInput';
import ExampleChips from './components/ExampleChips';
import AnswerCard from './components/AnswerCard';
import ChartCard from './components/ChartCard';
import RecommendationsCard from './components/RecommendationsCard';
import DataTable from './components/DataTable';
import ErrorBanner from './components/ErrorBanner';
import LoadingSkeleton from './components/LoadingSkeleton';
import useAskQuestion from './hooks/useAskQuestion';

const API_BASE = "http://localhost:8000";

function App() {
  const [datasetId, setDatasetId] = useState(null);
  const [datasetInfo, setDatasetInfo] = useState(null);
  const [question, setQuestion] = useState('');
  const [error, setError] = useState('');
  const [downloadUrl, setDownloadUrl] = useState('');
  const { ask, state, result, error: askError } = useAskQuestion();

  useEffect(() => {
    loadDatasetInfo();
  }, []);

  useEffect(() => {
    if (askError) setError(askError);
  }, [askError]);

  const loadDatasetInfo = async () => {
    try {
      const info = await getDatasetInfo();
      setDatasetInfo(info);
      setDatasetId(info.dataset_id);
    } catch (err) {
      // no dataset yet
    }
  };

  const handleUpload = async (data) => {
    setError('');
    setDatasetId(data.dataset_id);
    await loadDatasetInfo();
  };

  const handleAsk = async (q) => {
    setError('');
    setQuestion(q);
    await ask(q, datasetId);
  };

  const handleDownloadPdf = async () => {
    if (!result?.id) return;
    try {
      const res = await fetch(`${API_BASE}/api/report/${result.id}/`, { method: 'POST' });
      if (!res.ok) throw new Error('PDF generation failed');
      const data = await res.json();
      const url = `${API_BASE}/media/reports/${data.filename}`;
      window.open(url, '_blank');
      setDownloadUrl(data.filename);
    } catch (err) {
      setError(err.message);
    }
  };

  const isIdle = state === 'idle';
  const isLoading = state === 'loading';
  const isSuccess = state === 'completed' || state === 'success';
  const isPartial = state === 'partial';

  const renderResult = () => {
    if (!result) return null;
    const execResult = result.execution_result || {};
    const rows = execResult.rows || [];
    const columns = execResult.columns || [];
    const rowCount = execResult.row_count ?? rows.length;

    return (
      <div className="results-area">
        <AnswerCard
          sql={result.sql}
          insights={result.insights}
          recommendations={result.recommendations}
          executionResult={result.execution_result}
        />
        <ChartCard chartHtml={result.chart_html} chartJson={result.chart_json} chartType={result.chart_type} forecastData={result.forecast_data} />
        <RecommendationsCard recommendations={result.recommendations} />
        <DataTable columns={columns} rows={rows} rowCount={rowCount} />
        {isSuccess && (
          <div className="download-section">
            <button className="btn-secondary" onClick={handleDownloadPdf}>Download PDF Report</button>
            {datasetInfo?.file_url && (
              <a href={`${API_BASE}${datasetInfo.file_url}`} download className="btn-secondary" style={{ marginLeft: '10px' }}>
                Download Clean Dataset
              </a>
            )}
            {downloadUrl && <span className="muted" style={{ marginLeft: '10px' }}>Saved: {downloadUrl}</span>}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="App">
      <header className="app-header">
        <div>
          <h1>AI Business Intelligence Assistant</h1>
          <div className="subtitle">Ask questions, get insights</div>
        </div>
        <div className="header-meta">
          {datasetInfo && (
            <span className="dataset-badge">
              Dataset: {datasetInfo.name} ({datasetInfo.row_count} rows)
              <button className="btn-secondary" onClick={() => setDatasetId(null)} style={{ marginLeft: '10px', fontSize: '0.8em', padding: '2px 6px' }}>Change</button>
            </span>
          )}
        </div>
      </header>

      <nav className="tabs">
        <button>Query</button>
        <button>Data</button>
      </nav>

      <main className="app-main">
        <ErrorBanner message={error} onDismiss={() => setError('')} />

        {!datasetId ? (
          <FileUpload onUploaded={handleUpload} />
        ) : (
          <div className="query-layout">
            <div className="query-main">
              <QuestionInput value={question} onChange={setQuestion} onSubmit={handleAsk} loading={isLoading} />
              <ExampleChips onSelect={(text) => handleAsk(text)} />
              {isLoading && <LoadingSkeleton lines={4} />}
              {isIdle && !isLoading && (
                <div className="neutral-state">Run a question to see results.</div>
              )}
              {isPartial && <div className="partial-state">Partial result: {error}</div>}
              {isSuccess && renderResult()}
            </div>
            <aside className="query-side">
              <div className="card">
                <h3>Dataset Info</h3>
                {datasetInfo && (
                  <>
                    <ul>
                      <li>Name: {datasetInfo.name}</li>
                      <li>Table: {datasetInfo.table_name}</li>
                      <li>Rows: {datasetInfo.row_count}</li>
                      <li>Columns: {datasetInfo.column_count}</li>
                    </ul>
                    {datasetInfo.file_url && (
                      <div style={{ marginTop: '15px' }}>
                        <a href={`${API_BASE}${datasetInfo.file_url}`} download className="btn-secondary" style={{ width: '100%', textAlign: 'center', display: 'block', boxSizing: 'border-box' }}>
                          Download Clean Dataset
                        </a>
                      </div>
                    )}
                  </>
                )}
              </div>
            </aside>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;