const http = require('node:http');
const crypto = require('node:crypto');
const path = require('node:path');
function createAiGateway({
  token, ollamaUrl = 'http://127.0.0.1:11434', maxConcurrent = 2, timeoutMs = 120000, fetchImpl = fetch,
  cpuRecognize = (image, options) => require('../src/services/cpu-vision').recognizeLocalCpu(image, options),
  pttSearch = keyword => require('../src/services/used-search').searchPttDirect(keyword),
  carousellSearch = keyword => require('../src/services/used-search').searchCarousellDirect(keyword),
  mobile01Search = keyword => require('../src/services/used-search').searchMobile01Direct(keyword)
} = {}) {
  if (!token || token.length < 32) throw new Error('AI_GATEWAY_TOKEN 必須至少 32 字元；請先執行 npm run ai:setup。');
  const upstream = new URL(ollamaUrl);
  if (!['http:', 'https:'].includes(upstream.protocol) || !['localhost', '127.0.0.1', '[::1]'].includes(upstream.hostname) || upstream.username || upstream.password || upstream.search || upstream.hash) throw new Error('轉接服務只能連線到本機 Ollama。');
  if (!Number.isInteger(maxConcurrent) || maxConcurrent < 1 || !Number.isFinite(timeoutMs) || timeoutMs < 1) throw new Error('轉接服務的並行數或逾時設定不正確。');
  const expected = crypto.createHash('sha256').update('Bearer ' + token).digest();
  let active = 0;
  let marketActive = 0;
  let cpuActive = 0;
  const marketCache = new Map();
  const marketPending = new Map();
  const marketRoutes = {
    '/api/ptt/search': { search: pttSearch, label: 'PTT' },
    '/api/carousell/search': { search: carousellSearch, label: '旋轉拍賣' },
    '/api/mobile01/search': { search: mobile01Search, label: 'Mobile01 小惡魔市集' }
  };
  const send = (res, status, message) => { res.writeHead(status, {'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'}); res.end(JSON.stringify({error:message})); };
  return http.createServer(async (req, res) => {
    const received = crypto.createHash('sha256').update(String(req.headers.authorization || '')).digest();
    if (!crypto.timingSafeEqual(expected, received)) return send(res,401,'驗證失敗。');
    if (req.method === 'POST' && req.url === '/api/cpu/recognize') {
      if (cpuActive >= 2) return send(res,503,'CPU 圖片辨識忙碌中。');
      cpuActive++;
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 30000);
      const onClose = () => { if (!res.writableEnded) controller.abort(); };
      res.on('close', onClose);
      try {
        const chunks = []; let length = 0;
        for await (const chunk of req) {
          length += chunk.length;
          if (length > 2508100) return send(res,413,'圖片過大。');
          chunks.push(chunk);
        }
        let data;
        try { data = JSON.parse(Buffer.concat(chunks).toString('utf8')); }
        catch { return send(res,400,'請提供 JSON 圖片。'); }
        if (typeof data?.image === 'string' && data.image.length > 2500000) return send(res,413,'圖片過大。');
        if (typeof data?.image !== 'string' || !data.image || !/^[A-Za-z0-9+/]+={0,2}$/.test(data.image) || Object.keys(data).some(key => !['image', 'gemmaObservation'].includes(key)) ||
            (data.gemmaObservation !== undefined && (typeof data.gemmaObservation !== 'string' || data.gemmaObservation.length > 2000))) return send(res,400,'圖片格式不正確。');
        const result = await cpuRecognize(data.image, { signal: controller.signal, gemmaObservation: data.gemmaObservation || '' });
        if (!result) return send(res,503,'CPU 圖片模型尚未安裝。');
        res.writeHead(200, {'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});
        res.end(JSON.stringify(result));
      } catch { if (!res.destroyed) send(res,502,'CPU 圖片模型暫時無法回應。'); }
      finally { clearTimeout(timer); res.off('close', onClose); cpuActive--; }
      return;
    }
    const marketRoute = Object.hasOwn(marketRoutes, req.url) ? marketRoutes[req.url] : null;
    if (req.method === 'POST' && marketRoute) {
      if (marketActive >= 2) return send(res,503,'商品查詢忙碌中，請稍後重試。');
      marketActive++;
      try {
        const chunks = []; let length = 0;
        for await (const chunk of req) {
          length += chunk.length;
          if (length > 2048) return send(res,413,'查詢內容過大。');
          chunks.push(chunk);
        }
        let data;
        try { data = JSON.parse(Buffer.concat(chunks).toString('utf8')); }
        catch { return send(res,400,'請提供 JSON 查詢。'); }
        if (typeof data?.keyword !== 'string' || !data.keyword.trim() || data.keyword.trim().length > 80 || Object.keys(data).some(key => key !== 'keyword')) return send(res,400,'請提供 1 至 80 字的關鍵字。');
        const keyword = data.keyword.normalize('NFKC').trim();
        const cacheKey = JSON.stringify([req.url, keyword]);
        const cached = marketCache.get(cacheKey);
        let result;
        if (cached && Date.now() - cached.time < 60000) result = cached.result;
        else {
          let pending = marketPending.get(cacheKey);
          if (!pending) {
            pending = Promise.resolve().then(() => marketRoute.search(keyword));
            marketPending.set(cacheKey, pending);
          }
          try { result = await pending; }
          finally { if (marketPending.get(cacheKey) === pending) marketPending.delete(cacheKey); }
        }
        if (!cached || result !== cached.result) {
          if (marketCache.size >= 50) marketCache.delete(marketCache.keys().next().value);
          marketCache.set(cacheKey, { time: Date.now(), result });
        }
        res.writeHead(200, {'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});
        res.end(JSON.stringify(result));
      } catch { if (!res.destroyed) send(res,502,`本機無法讀取${marketRoute.label}，請稍後再試。`); }
      finally { marketActive--; }
      return;
    }
    const isChat = req.method === 'POST' && req.url === '/api/chat';
    if (!(req.method === 'GET' && req.url === '/api/tags') && !isChat) return send(res,404,'不支援此操作。');
    if (active >= maxConcurrent) return send(res,503,'AI 忙碌中，請稍後重試。');
    active++;
    const controller = new AbortController();
    let timer = setTimeout(() => controller.abort(), timeoutMs);
    const onClose = () => { if (!res.writableEnded) controller.abort(); };
    res.on('close',onClose);
    try {
      let body;
      let cpuImage = '';
      if (isChat) {
        const chunks=[];let length=0;
        for await (const chunk of req) {
          length += chunk.length;
          if (length > 3000000) return send(res,413,'訊息或圖片過大。');
          chunks.push(chunk);
        }
        let data;
        try { data=JSON.parse(Buffer.concat(chunks).toString('utf8')); }
        catch { return send(res,400,'請提供 JSON 訊息。'); }
        if (!data || !['llama3.1:8b','gemma3:4b'].includes(data.model) || !Array.isArray(data.messages)) return send(res,400,'模型或訊息格式不正確。');
        if (data.stream === true) return send(res,400,'此服務使用完整回覆模式。');
        if (data.model === 'gemma3:4b') {
          clearTimeout(timer);
          timer = setTimeout(() => controller.abort(), Math.min(timeoutMs, 45000));
        }
        const photo = [...data.messages].reverse().find(message => message.role === 'user');
        if (data.model === 'gemma3:4b' && Array.isArray(photo?.images) && photo.images.length === 1 &&
            typeof photo.images[0] === 'string' && !/invoice|receipt|發票|收據/i.test(String(photo.content || ''))) {
          cpuImage = photo.images[0];
        }
        body=JSON.stringify({...data,stream:false});
      }
      const response=await fetchImpl(ollamaUrl.replace(/\/+$/, '') + req.url, {
        method:req.method, headers:isChat?{'Content-Type':'application/json'}:undefined,
        body, signal:controller.signal, redirect:'error'
      });
      const data=await response.json();
      if (!response.ok) return send(res,response.status,'本機模型未能完成請求。');
      // The upstream deadline only covers reading the model response. OCR
      // below owns a fresh bounded deadline, while disconnect still cancels it.
      clearTimeout(timer);
      if (req.url === '/api/tags') data.cpuVision = require('../src/services/image-diagnostics').cpuVersion();
      if (cpuImage) {
        const { isCpuAnalysis, collaborateCpuAnalysis, buildCpuRecognition, withCpuBudget } = require('../src/services/cpu-vision');
        if (isCpuAnalysis(data.message?.content || '')) {
          const cpuStartedAt = Date.now();
          data.cpuRecognition = buildCpuRecognition(data.message.content);
          // An attempted optional check is terminal, including failure: the web
          // server must not repeat the same timeout through another CPU request.
          data.cpuVisionChecked = true;
          try {
            const result = await withCpuBudget(
              signal => cpuRecognize(cpuImage, { signal, gemmaObservation: String(data.message.content).slice(0, 2000) }), controller.signal);
            data.cpuCheckDiagnostics = { status: result ? 'completed' : 'unavailable', version: result?.version, elapsedMs: Date.now() - cpuStartedAt };
            if (result) {
              data.message.content = await collaborateCpuAnalysis(data.message.content, result,
                (route, options) => fetchImpl(ollamaUrl.replace(/\/+$/, '') + route, { ...options, redirect: 'error' }),
                { signal: controller.signal, image: cpuImage,
                  onRecognition: recognition => { data.cpuRecognition = recognition; },
                  recheckCpu: observation => cpuRecognize(cpuImage, { signal: controller.signal, gemmaObservation: observation }) });
              data.cpuVisionChecked = true;
              data.cpuVisionVersion = result.version;
            }
          } catch (error) {
            data.cpuCheckDiagnostics = { status: controller.signal.aborted || /timeout|abort|逾時/i.test(error.message) ? 'timeout' : 'failed', elapsedMs: Date.now() - cpuStartedAt };
            if (data.cpuCheckDiagnostics.status === 'timeout') data.cpuRecognition.degradedReason = 'cpu_timeout';
          }
          data.cpuRecognition.timingMs = { cpu: Date.now() - cpuStartedAt };
        }
      }
      res.writeHead(200,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});
      res.end(JSON.stringify(data));
    } catch { if (!res.destroyed) send(res, controller.signal.aborted ? 504 : 502,'AI 服務暫時無法回應。'); }
    finally {clearTimeout(timer);res.off('close',onClose);active--;}
  });
}
if (require.main === module) {
  require('dotenv').config({path:path.resolve(__dirname,'../.env.ai-gateway'),quiet:true});
  try {
    const server=createAiGateway({token:process.env.AI_GATEWAY_TOKEN,ollamaUrl:process.env.AI_GATEWAY_OLLAMA_URL,maxConcurrent:Number(process.env.AI_GATEWAY_MAX_CONCURRENT || 2),timeoutMs:Number(process.env.AI_GATEWAY_TIMEOUT_MS || 120000)});
    server.listen(Number(process.env.AI_GATEWAY_PORT || 11435),'127.0.0.1',()=>console.log('AI 轉接服務已啟動：http://127.0.0.1:'+(process.env.AI_GATEWAY_PORT || 11435)));
  } catch (error) {console.error(error.message);process.exitCode=1;}
}
module.exports={createAiGateway};
