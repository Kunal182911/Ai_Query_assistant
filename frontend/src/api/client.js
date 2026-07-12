const API_BASE_URL = "http://localhost:8000";

async function request(path, options = {}) {
  const url = `${API_BASE_URL}${path}`;
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
    ...options,
  });
  if (!response.ok) {
    const text = await response.text();
    let message = `Request failed: ${response.status}`;
    try {
      const data = JSON.parse(text);
      if (data.error) message = data.error;
    } catch {
      // ignore
    }
    throw new Error(message);
  }
  return response.json();
}

export async function uploadDataset(file) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`${API_BASE_URL}/api/upload-dataset/`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) {
    const text = await response.text();
    let message = `Upload failed: ${response.status}`;
    try {
      const data = JSON.parse(text);
      if (data.error) message = data.error;
    } catch {
      // ignore
    }
    throw new Error(message);
  }
  return response.json();
}

export async function getDatasetInfo() {
  return request(`/api/dataset-info/`, { method: "GET" });
}

export async function askQuestion(question, datasetId) {
  return request(`/api/ask/`, {
    method: "POST",
    body: JSON.stringify({
      question,
      dataset_id: datasetId,
      execute: true,
    }),
  });
}

export async function generateReport(queryLogId) {
  return request(`/api/report/${queryLogId}/`, {
    method: "POST",
  });
}

export async function fetchDatasets() {
  return request(`/api/datasets/`, { method: "GET" });
}

export async function fetchQueryLogs() {
  return request(`/api/queries/`, { method: "GET" });
}

export async function fetchReports() {
  return request(`/api/reports/`, { method: "GET" });
}

export async function fetchHealth() {
  return request(`/api/health/`, { method: "GET" });
}