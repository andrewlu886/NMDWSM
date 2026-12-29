const { askValuationAgent } = require('./valuation-agent-json');

async function reviewValuation(facts, basis) {
  const checks = {
    rangeContainsPrice: facts.range.min <= facts.price && facts.price <= facts.range.max,
    declining: facts.decayRate == null ? null : facts.decayRate >= 0,
    withinMape: facts.mape == null ? null : facts.mape <= 0.20
  };
  const flagged = Object.values(checks).includes(false);
  try {
    const review = await askValuationAgent(
      '獨立檢查估價及客觀檢核，用繁體中文解釋依據或疑點。只回傳 JSON，含 verdict（approved 或 flagged）及簡短 userSummary。禁止修改金額。',
      { ...facts, checks }
    );
    if (!['approved', 'flagged'].includes(review.verdict) || typeof review.userSummary !== 'string' || !review.userSummary.trim()) {
      throw new Error('Invalid review');
    }
    return {
      status: 'completed',
      verdict: flagged ? 'flagged' : review.verdict,
      checks,
      userSummary: basis + ' ' + review.userSummary.trim().slice(0, 400)
    };
  } catch {
    return {
      status: 'fallback',
      verdict: flagged ? 'flagged' : 'unreviewed',
      checks,
      userSummary: basis + ' AI 審查暫時無法使用，以上為數學估價。'
    };
  }
}

module.exports = { reviewValuation };
