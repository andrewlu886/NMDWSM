const { askValuationAgent } = require('./valuation-agent-json');

async function selectAdjustment(target, proxy) {
  try {
    const { level } = await askValuationAgent(
      '依目標相對於代理型號的折舊快慢選擇檔位。較快用正值，證據不足用零。只回傳 JSON 的 level 整數，範圍 -2 至 2。',
      { target, proxy }
    );
    if (!Number.isInteger(level) || Math.abs(level) > 2) throw new Error('Invalid level');
    return { level, status: 'completed' };
  } catch {
    return { level: 0, status: 'fallback' };
  }
}

module.exports = { selectAdjustment };
