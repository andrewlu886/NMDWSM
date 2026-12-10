const MAX_JSON_BODY_BYTES = 64 * 1024;

function isBodyTooLarge(error) {
  return error && error.code === 'BODY_TOO_LARGE';
}

function bodyTooLargeError(maxBytes = MAX_JSON_BODY_BYTES) {
  const error = new Error(`JSON 請求內容不得超過 ${Math.round(maxBytes / 1024)} KiB`);
  error.code = 'BODY_TOO_LARGE';
  return error;
}

// maxBytes lets one endpoint accept a larger body (a whole search snapshot); every other caller keeps 64 KiB.
function parseJsonBody(req, { maxBytes = MAX_JSON_BODY_BYTES } = {}) {
  return new Promise((resolve, reject) => {
    const declaredLength = Number(req.headers['content-length']);
    if (Number.isFinite(declaredLength) && declaredLength > maxBytes) {
      req.resume();
      reject(bodyTooLargeError(maxBytes));
      return;
    }

    const chunks = [];
    let byteLength = 0;
    let settled = false;

    function finish(error, value) {
      if (settled) return;
      settled = true;
      req.off('data', onData);
      req.off('end', onEnd);
      req.off('error', onError);
      if (error) reject(error);
      else resolve(value);
    }

    function onData(chunk) {
      byteLength += chunk.length;
      if (byteLength > maxBytes) {
        finish(bodyTooLargeError(maxBytes));
        req.resume();
        return;
      }
      chunks.push(chunk);
    }

    function onEnd() {
      try {
        const body = Buffer.concat(chunks, byteLength).toString('utf8');
        finish(null, body ? JSON.parse(body) : {});
      } catch (error) {
        finish(error);
      }
    }

    function onError(error) {
      finish(error);
    }

    req.on('data', onData);
    req.on('end', onEnd);
    req.on('error', onError);
  });
}

module.exports = { MAX_JSON_BODY_BYTES, isBodyTooLarge, parseJsonBody };
