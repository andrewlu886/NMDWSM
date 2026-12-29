const { createOllamaClient } = require('./ollama-client');

async function askValuationAgent(instruction, facts) {
  const response = await createOllamaClient().request('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    signal: AbortSignal.timeout(4000),
    body: JSON.stringify({
      model: process.env.OLLAMA_MODEL || 'llama3.1:8b', stream: false, format: 'json',
      options: { temperature: 0, num_predict: 180 },
      messages: [{ role: 'system', content: instruction }, { role: 'user', content: JSON.stringify(facts) }]
    })
  });
  if (!response.ok) throw new Error('AI service unavailable');
  return JSON.parse((await response.json()).message.content);
}

module.exports = { askValuationAgent };
