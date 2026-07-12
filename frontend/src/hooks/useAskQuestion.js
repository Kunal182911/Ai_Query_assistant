import { useState, useCallback, useRef } from 'react';
import { askQuestion } from '../api/client';

export default function useAskQuestion() {
  const [state, setState] = useState('idle'); // idle | loading | success | partial | error
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const requestIdRef = useRef(0);

  const ask = useCallback(
    async (question, datasetId) => {
      const requestId = ++requestIdRef.current;
      setState('loading');
      setError('');
      setResult(null);

      try {
        const data = await askQuestion(question, datasetId);
        // Guard against out-of-order responses
        if (requestId !== requestIdRef.current) return;
        setResult(data);
        setState(data.status || 'success');
        if (data.error) setError(data.error);
      } catch (err) {
        if (requestId !== requestIdRef.current) return;
        setError(err.message);
        setState('error');
      }
    },
    []
  );

  const reset = useCallback(() => {
    setState('idle');
    setResult(null);
    setError('');
  }, []);

  return { ask, reset, state, result, error };
}