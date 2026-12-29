const { createOllamaClient } = require('./ollama-client');

function resolveTimeoutMs() {
  const parsed = Number(process.env.VALUATION_AI_TIMEOUT_MS);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 15000;
}

async function askValuationAgent(instruction, facts) {
  const response = await createOllamaClient().request('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    signal: AbortSignal.timeout(resolveTimeoutMs()),
    body: JSON.stringify({
      model: process.env.VALUATION_OLLAMA_MODEL || process.env.OLLAMA_MODEL || 'llama3.1:8b',
      stream: false,
      format: 'json',
      options: { temperature: 0, num_predict: 180 },
      messages: [{ role: 'system', content: instruction }, { role: 'user', content: JSON.stringify(facts) }]
    })
  });
  if (!response.ok) throw new Error('AI service unavailable');
  return JSON.parse((await response.json()).message.content);
}

module.exports = { askValuationAgent };
